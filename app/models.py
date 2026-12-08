from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ItemEntity(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
