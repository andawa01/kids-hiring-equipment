from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# Money is sent to the website as a plain JSON number with 2 decimals (not a string). See docs/API_CONTRACT.md.
Money = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    """Every list endpoint returns this envelope (API-1)."""

    items: list[T]
    total: int = Field(description="how many rows match in total, ignoring limit/offset")
    limit: int
    offset: int


class ErrorOut(BaseModel):
    detail: str
    code: str
    request_id: str | None = None
