import os
import signal
import time
from types import FrameType

from redis import Redis
from redis.exceptions import RedisError, ResponseError

from app.core.config import get_settings
from app.core.redis_client import ORDERS_STREAM, get_redis_client

VALID_CHANNELS = {"sms", "email", "app"}
READ_BLOCK_MS = 5000

_running = True


def _handle_shutdown(signum: int, _frame: FrameType | None) -> None:
    """Stop the worker loop gracefully on SIGINT/SIGTERM."""
    global _running
    print(f"Received signal {signum}, shutting down worker...", flush=True)
    _running = False


def _require_env(name: str) -> str:
    """Read a required non-empty environment variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def ensure_consumer_group(client: Redis, stream: str, group: str) -> None:
    """Create the Redis Stream consumer group if it does not already exist."""
    try:
        client.xgroup_create(name=stream, groupname=group, id="0", mkstream=True)
        print(f"Created consumer group '{group}' on stream '{stream}'.", flush=True)
    except ResponseError as exc:
        if "BUSYGROUP" in str(exc):
            print(f"Consumer group '{group}' already exists on stream '{stream}'.", flush=True)
            return
        raise


def format_notification(channel: str, fields: dict[str, str]) -> str:
    """Format an order event into a human-readable notification message."""
    order_id = fields.get("order_id", "?")
    product_id = fields.get("product_id", "?")
    quantity = fields.get("quantity", "?")
    status = fields.get("status", "UNKNOWN")
    email = fields.get("email", "")
    phone = fields.get("phone", "")

    if status == "CONFIRMED":
        summary = f"Order #{order_id} confirmed for {quantity} unit(s) of product #{product_id}."
    else:
        summary = (
            f"Order #{order_id} failed for {quantity} unit(s) of product #{product_id} "
            "due to insufficient stock."
        )

    if channel == "sms":
        return f"[SMS] To: {phone} | Order #{order_id} | Status: {status} | {summary}"
    if channel == "email":
        return f"[EMAIL] To: {email} | Order #{order_id} | Status: {status} | {summary}"
    return f"[APP] Order #{order_id} | Product #{product_id} | Status: {status} | {summary}"


def run_worker() -> None:
    """Run the Redis Streams notification consumer loop."""
    channel = _require_env("WORKER_CHANNEL").lower()
    if channel not in VALID_CHANNELS:
        raise ValueError(
            f"Invalid WORKER_CHANNEL '{channel}'. Expected one of: {sorted(VALID_CHANNELS)}"
        )

    consumer_group = _require_env("CONSUMER_GROUP")
    consumer_name = _require_env("CONSUMER_NAME")

    settings = get_settings()
    client = get_redis_client(socket_timeout=10.0)

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    print(
        f"Starting {channel.upper()} worker "
        f"(group={consumer_group}, consumer={consumer_name}, "
        f"redis={settings.REDIS_HOST}:{settings.REDIS_PORT})",
        flush=True,
    )

    ensure_consumer_group(client, ORDERS_STREAM, consumer_group)

    while _running:
        try:
            response = client.xreadgroup(
                groupname=consumer_group,
                consumername=consumer_name,
                streams={ORDERS_STREAM: ">"},
                count=10,
                block=READ_BLOCK_MS,
            )
            if not response:
                continue

            for _stream_name, messages in response:
                for message_id, fields in messages:
                    notification = format_notification(channel, fields)
                    print(notification, flush=True)
                    client.xack(ORDERS_STREAM, consumer_group, message_id)
        except RedisError as exc:
            print(f"[{channel.upper()}] Redis error: {exc}. Retrying in 2s...", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    run_worker()
