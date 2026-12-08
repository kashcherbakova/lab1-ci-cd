from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ItemEntity


app = FastAPI(
    title="Lab REST API",
    description="CRUD REST API with PostgreSQL storage",
    version="2.0.0"
)


class ItemCreate(BaseModel):
    name: str
    description: str


class Item(ItemCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


def find_item(db: Session, item_id: int) -> ItemEntity:
    item = db.get(ItemEntity, item_id)

    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found"
        )

    return item


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/items", response_model=list[Item])
def get_items(db: Session = Depends(get_db)):
    return db.scalars(select(ItemEntity).order_by(ItemEntity.id)).all()


@app.get("/api/items/{item_id}", response_model=Item)
def get_item(item_id: int, db: Session = Depends(get_db)):
    return find_item(db, item_id)


@app.post(
    "/api/items",
    response_model=Item,
    status_code=status.HTTP_201_CREATED
)
def create_item(item_data: ItemCreate, db: Session = Depends(get_db)):
    new_item = ItemEntity(
        name=item_data.name,
        description=item_data.description
    )

    db.add(new_item)
    db.commit()
    db.refresh(new_item)

    return new_item


@app.put("/api/items/{item_id}", response_model=Item)
def update_item(
    item_id: int,
    item_data: ItemCreate,
    db: Session = Depends(get_db)
):
    item = find_item(db, item_id)
    item.name = item_data.name
    item.description = item_data.description

    db.commit()
    db.refresh(item)

    return item


@app.delete(
    "/api/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    db.delete(find_item(db, item_id))
    db.commit()
