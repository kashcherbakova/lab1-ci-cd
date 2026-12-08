"""Console application that applies database migrations (alembic upgrade head)."""
from alembic import command
from alembic.config import Config

from app.db import engine


def main():
    print(f"Applying migrations to {engine.url.render_as_string(hide_password=True)}", flush=True)
    command.upgrade(Config("alembic.ini"), "head")
    print("Migrations applied successfully", flush=True)


if __name__ == "__main__":
    main()
