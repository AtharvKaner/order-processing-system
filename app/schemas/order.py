from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderCreate(BaseModel):
    """Request schema for placing a new order."""

    product_id: int = Field(..., examples=[1])
    quantity: int = Field(..., gt=0, examples=[2])
    email: str = Field(..., min_length=1, max_length=255, examples=["customer@example.com"])
    phone: str = Field(..., min_length=1, max_length=20, examples=["+15551234567"])

    @field_validator("email", "phone")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank contact strings."""
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Field cannot be empty")
        return trimmed


class OrderResponse(BaseModel):
    """Response schema representing a stored order."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    status: str
    email: str
    phone: str
    created_at: datetime

