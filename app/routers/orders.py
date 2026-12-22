import logging

from fastapi import APIRouter, Depends, HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.redis_client import publish_order_event
from app.db.session import get_db
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.schemas.order import OrderCreate, OrderResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
) -> Order:
    """Place an order with atomic conditional stock deduction."""
    product_exists = db.scalar(
        select(Product.id).where(Product.id == payload.product_id)
    )
    if product_exists is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {payload.product_id} not found",
        )

    stmt = (
        update(Product)
        .where(Product.id == payload.product_id, Product.stock >= payload.quantity)
        .values(stock=Product.stock - payload.quantity)
    )
    result = db.execute(stmt)

    order_status = (
        OrderStatus.CONFIRMED.value
        if result.rowcount == 1
        else OrderStatus.FAILED.value
    )

    order = Order(
        product_id=payload.product_id,
        quantity=payload.quantity,
        status=order_status,
        email=payload.email,
        phone=payload.phone,
    )
    db.add(order)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation while placing order",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to place order",
        ) from exc

    db.refresh(order)

    try:
        publish_order_event(order)
    except RedisError:
        logger.exception("Failed to publish Redis event for order_id=%s", order.id)

    return order


@router.get("/{order_id}", response_model=OrderResponse, status_code=status.HTTP_200_OK)
def get_order(order_id: int, db: Session = Depends(get_db)) -> Order:
    """Retrieve a single order by ID."""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order {order_id} not found",
        )
    return order

