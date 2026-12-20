from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.product import Product
from app.schemas.inventory import ProductCreate, ProductResponse, StockUpdate

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _commit_and_refresh(db: Session, product: Product, error_detail: str) -> Product:
    """Commit the current transaction, rolling back on error, and refresh the product."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database constraint violation",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error_detail,
        ) from exc

    db.refresh(product)
    return product


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
) -> Product:
    """Create a new product in inventory."""
    product = Product(
        name=payload.name,
        price=payload.price,
        stock=payload.stock,
    )
    db.add(product)
    return _commit_and_refresh(db, product, "Failed to create product")


@router.get("", response_model=list[ProductResponse], status_code=status.HTTP_200_OK)
def list_products(db: Session = Depends(get_db)) -> list[Product]:
    """Retrieve all products ordered by ID."""
    stmt = select(Product).order_by(Product.id)
    return list(db.scalars(stmt).all())


@router.get("/{product_id}", response_model=ProductResponse, status_code=status.HTTP_200_OK)
def get_product(product_id: int, db: Session = Depends(get_db)) -> Product:
    """Retrieve a single product by ID."""
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {product_id} not found",
        )
    return product


@router.patch(
    "/{product_id}/stock",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
)
def adjust_product_stock(
    product_id: int,
    payload: StockUpdate,
    db: Session = Depends(get_db),
) -> Product:
    """Increase or decrease a product's stock without allowing negative inventory."""
    stmt = select(Product).where(Product.id == product_id).with_for_update()
    product = db.scalar(stmt)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {product_id} not found",
        )

    new_stock = product.stock + payload.quantity
    if new_stock < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Insufficient stock: current stock is {product.stock}, "
                f"cannot adjust by {payload.quantity}"
            ),
        )

    product.stock = new_stock
    return _commit_and_refresh(db, product, "Failed to update product stock")

