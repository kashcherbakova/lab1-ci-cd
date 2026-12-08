import os

# Tests run against in-memory SQLite instead of PostgreSQL.
os.environ["DATABASE_URL"] = "sqlite://"

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import ItemEntity  # noqa: E402

Base.metadata.create_all(engine)

with SessionLocal() as session:
    session.add_all([
        ItemEntity(name="First item", description="First test item"),
        ItemEntity(name="Second item", description="Second test item"),
    ])
    session.commit()
