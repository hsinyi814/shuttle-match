from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int


def page_of(items: list, page: int = 1, page_size: int = 20) -> dict:
    return {"items": items, "page": page, "page_size": page_size, "total": len(items)}
