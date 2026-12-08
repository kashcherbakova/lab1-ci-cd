"""DatabaseBackup controller.

Keeps one CronJob per DatabaseBackup (same name, same namespace). The CronJob runs
pg_dump into the PVC named in the custom resource.
"""
import logging
import os
import threading
import time

from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException

GROUP, VERSION, PLURAL, KIND = "backup.example.com", "v1alpha1", "databasebackups", "DatabaseBackup"
NAMESPACE = os.getenv("WATCH_NAMESPACE", "demo")
PG_IMAGE = os.getenv("BACKUP_IMAGE", "postgres:16-alpine")
RESYNC_SECONDS = int(os.getenv("RESYNC_SECONDS", "60"))
MANAGED_BY = "databasebackup-controller"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("controller")

# pg_dump into a temporary file, rename only after success, non-zero exit code on failure.
BACKUP_SCRIPT = """set -eu
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
tmp="/backups/.${PGDATABASE}-${stamp}.dump.tmp"
out="/backups/${PGDATABASE}-${stamp}-${HOSTNAME}.dump"
if pg_dump -Fc -f "$tmp"; then
  mv "$tmp" "$out"
  echo "Backup completed: $out ($(wc -c < "$out") bytes)"
else
  rm -f "$tmp"
  echo "Backup FAILED for database ${PGDATABASE}" >&2
  exit 1
fi
"""

# Reconciles are serialized: duplicate events for one object never run concurrently.
reconcile_lock = threading.Lock()


def desired_cronjob(backup):
    meta, spec = backup["metadata"], backup["spec"]
    return {
        "apiVersion": "batch/v1",
        "kind": "CronJob",
        "metadata": {
            "name": meta["name"],
            "namespace": meta["namespace"],
            "labels": {"app.kubernetes.io/managed-by": MANAGED_BY},
            "ownerReferences": [{
                "apiVersion": f"{GROUP}/{VERSION}",
                "kind": KIND,
                "name": meta["name"],
                "uid": meta["uid"],
                "controller": True,
                "blockOwnerDeletion": True,
            }],
        },
        "spec": managed_spec(spec),
    }


def managed_spec(spec):
    """Fields of CronJob.spec owned by this controller."""
    return {
        "schedule": spec["schedule"],
        "timeZone": spec.get("timeZone", "Etc/UTC"),
        "concurrencyPolicy": "Forbid",
        "successfulJobsHistoryLimit": 3,
        "failedJobsHistoryLimit": 3,
        "jobTemplate": {"spec": {
            "backoffLimit": 1,
            "template": {"spec": {
                "restartPolicy": "Never",
                "containers": [{
                    "name": "pg-dump",
                    "image": PG_IMAGE,
                    "command": ["/bin/sh", "-c", BACKUP_SCRIPT],
                    "envFrom": [{"secretRef": {"name": spec["connectionSecretName"]}}],
                    "volumeMounts": [{"name": "backups", "mountPath": "/backups"}],
                }],
                "volumes": [{
                    "name": "backups",
                    "persistentVolumeClaim": {"claimName": spec["backupPVCName"]},
                }],
            }},
        }},
    }


def actual_managed_spec(cronjob):
    """Read the same fields back from the live CronJob for comparison."""
    s = client.ApiClient().sanitize_for_serialization(cronjob)["spec"]
    pod = s["jobTemplate"]["spec"]["template"]["spec"]
    c = pod["containers"][0]
    return {
        "schedule": s.get("schedule"),
        "timeZone": s.get("timeZone"),
        "concurrencyPolicy": s.get("concurrencyPolicy"),
        "successfulJobsHistoryLimit": s.get("successfulJobsHistoryLimit"),
        "failedJobsHistoryLimit": s.get("failedJobsHistoryLimit"),
        "jobTemplate": {"spec": {
            "backoffLimit": s["jobTemplate"]["spec"].get("backoffLimit"),
            "template": {"spec": {
                "restartPolicy": pod.get("restartPolicy"),
                "containers": [{
                    "name": c.get("name"),
                    "image": c.get("image"),
                    "command": c.get("command"),
                    "envFrom": c.get("envFrom"),
                    "volumeMounts": [{"name": m["name"], "mountPath": m["mountPath"]}
                                     for m in c.get("volumeMounts", [])],
                }],
                "volumes": [{"name": v["name"], "persistentVolumeClaim": {
                    "claimName": v.get("persistentVolumeClaim", {}).get("claimName")}}
                    for v in pod.get("volumes", [])],
            }},
        }},
    }


def reconcile(namespace, name):
    with reconcile_lock:
        custom, batch = client.CustomObjectsApi(), client.BatchV1Api()
        try:
            backup = custom.get_namespaced_custom_object(GROUP, VERSION, namespace, PLURAL, name)
        except ApiException as e:
            if e.status == 404:
                log.info("%s/%s deleted, CronJob is removed by garbage collector", namespace, name)
                return
            raise

        desired = desired_cronjob(backup)
        try:
            current = batch.read_namespaced_cron_job(name, namespace)
        except ApiException as e:
            if e.status != 404:
                raise
            try:
                batch.create_namespaced_cron_job(namespace, desired)
                log.info("CREATED CronJob %s/%s schedule=%r", namespace, name, desired["spec"]["schedule"])
            except ApiException as ce:
                if ce.status != 409:  # 409: already created by a duplicate event
                    raise
            return

        owners = current.metadata.owner_references or []
        if not any(o.uid == backup["metadata"]["uid"] for o in owners):
            log.warning("CONFLICT CronJob %s/%s exists and is not owned by DatabaseBackup %s, skipping",
                        namespace, name, name)
            return

        if actual_managed_spec(current) != desired["spec"]:
            batch.patch_namespaced_cron_job(name, namespace, {"spec": desired["spec"]})
            log.info("UPDATED CronJob %s/%s schedule=%r", namespace, name, desired["spec"]["schedule"])
        else:
            log.info("IN SYNC CronJob %s/%s", namespace, name)


def safe_reconcile(namespace, name):
    try:
        reconcile(namespace, name)
    except Exception:  # one broken object must not stop the controller
        log.exception("reconcile of %s/%s failed", namespace, name)


def watch_backups():
    """LIST, reconcile everything, then WATCH from the list resourceVersion; repeat."""
    custom = client.CustomObjectsApi()
    query = dict(group=GROUP, version=VERSION, namespace=NAMESPACE, plural=PLURAL)
    while True:
        snapshot = custom.list_namespaced_custom_object(**query)
        for item in snapshot["items"]:
            log.info("INITIAL %s/%s", NAMESPACE, item["metadata"]["name"])
            safe_reconcile(NAMESPACE, item["metadata"]["name"])
        rv = snapshot["metadata"]["resourceVersion"]

        stream = watch.Watch()
        try:
            for event in stream.stream(custom.list_namespaced_custom_object, **query,
                                       resource_version=rv, timeout_seconds=RESYNC_SECONDS):
                meta = event["object"]["metadata"]
                log.info("%s %s/%s", event["type"], meta["namespace"], meta["name"])
                if event["type"] in ("ADDED", "MODIFIED"):
                    safe_reconcile(meta["namespace"], meta["name"])
        except ApiException as e:
            if e.status != 410:
                log.warning("watch of DatabaseBackup failed: %s", e)
                time.sleep(2)
            else:
                log.info("watch expired (410 Gone), relisting")
        finally:
            stream.stop()
        # stream ended: the loop relists (full resync) and watches again


def watch_cronjobs():
    """Re-create a managed CronJob as soon as somebody deletes it."""
    batch = client.BatchV1Api()
    selector = f"app.kubernetes.io/managed-by={MANAGED_BY}"
    while True:
        try:
            rv = batch.list_namespaced_cron_job(NAMESPACE, label_selector=selector).metadata.resource_version
            stream = watch.Watch()
            for event in stream.stream(batch.list_namespaced_cron_job, NAMESPACE, label_selector=selector,
                                       resource_version=rv, timeout_seconds=RESYNC_SECONDS):
                if event["type"] == "DELETED":
                    cj = event["object"].metadata
                    log.info("DELETED CronJob %s/%s, reconciling owner", cj.namespace, cj.name)
                    for owner in cj.owner_references or []:
                        if owner.kind == KIND:
                            safe_reconcile(cj.namespace, owner.name)
        except ApiException as e:
            if e.status != 410:
                log.warning("watch of CronJob failed: %s", e)
                time.sleep(2)


def main():
    if os.getenv("KUBERNETES_SERVICE_HOST"):
        config.load_incluster_config()
    else:
        config.load_kube_config()
    log.info("DatabaseBackup controller started, namespace=%s", NAMESPACE)
    threading.Thread(target=watch_cronjobs, daemon=True).start()
    watch_backups()


if __name__ == "__main__":
    main()
