import json

from kubernetes import client

import controller

BACKUP = {
    "metadata": {"name": "users-db-backup", "namespace": "demo", "uid": "u-1"},
    "spec": {"schedule": "0 2 * * *", "timeZone": "Etc/UTC",
             "connectionSecretName": "users-db-connection", "backupPVCName": "postgres-backups"},
}


def as_cronjob(body):
    return client.ApiClient().deserialize(json.dumps(body), "V1CronJob", "application/json")


def test_desired_cronjob_is_owned_and_forbids_concurrency():
    cj = controller.desired_cronjob(BACKUP)
    assert cj["metadata"]["ownerReferences"][0]["uid"] == "u-1"
    assert cj["spec"]["concurrencyPolicy"] == "Forbid"
    assert cj["spec"]["timeZone"] == "Etc/UTC"


def test_live_cronjob_in_sync_then_schedule_change_detected():
    live = as_cronjob(controller.desired_cronjob(BACKUP))
    assert controller.actual_managed_spec(live) == controller.managed_spec(BACKUP["spec"])
    changed = {**BACKUP["spec"], "schedule": "*/5 * * * *"}
    assert controller.actual_managed_spec(live) != controller.managed_spec(changed)
