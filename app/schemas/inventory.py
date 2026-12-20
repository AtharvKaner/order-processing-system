from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductCreate(BaseModel):
    """Request schema for creating a new product in inventory."""

    name: str = Field(..., min_length=1, max_length=255, examples=["Mechanical Keyboard"])
    price: Decimal = Field(..., ge=0, max_digits=10, decimal_places=2, examples=["79.99"])
    stock: int = Field(..., ge=0, examples=[25])

    @field_validator("name")
    @classmethod
    def validate_name_not_blank(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank product names."""
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Product name cannot be empty")
        return trimmed


class StockUpdate(BaseModel):
    """Request schema for adjusting a product's stock level."""

    quantity: int = Field(
        ...,
        description="Adjustment amount: positive to add stock, negative to deduct stock.",
        examples=[-3],
    )


class ProductResponse(BaseModel):
    """Response schema representing a stored product."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    stock: int
    created_at: datetime

