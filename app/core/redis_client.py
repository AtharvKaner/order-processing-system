from functools import lru_cache

from redis import Redis

from app.core.config import get_settings
from app.models.order import Order

ORDERS_STREAM = "orders"


@lru_cache
def get_redis_client(socket_timeout: float | None = 5.0) -> Redis:
    """Return a cached Redis client configured from environment settings."""
    settings = get_settings()
    return Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=socket_timeout,
    )


def publish_order_event(order: Order) -> str:
    """Publish a committed order outcome event to the `orders` Redis Stream."""
    client = get_redis_client()
    payload: dict[str, str] = {
        "order_id": str(order.id),
        "product_id": str(order.product_id),
        "quantity": str(order.quantity),
        "status": order.status,
        "email": order.email,
        "phone": order.phone,
        "created_at": order.created_at.isoformat(),
    }
    message_id: str = client.xadd(ORDERS_STREAM, payload)
    return message_id
