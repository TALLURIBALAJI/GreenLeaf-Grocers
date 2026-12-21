"""Database initialization and model exports."""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    """Enable foreign key enforcement on every SQLite connection."""
    module_name = type(dbapi_connection).__module__
    if "sqlite" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


from models.user import User  # noqa: E402
from models.registration_request import RegistrationRequest  # noqa: E402
from models.supplier import Supplier  # noqa: E402
from models.product import Product, PRODUCT_CATEGORIES  # noqa: E402
from models.sale import Sale, SaleItem  # noqa: E402

__all__ = [
    "db",
    "User",
    "RegistrationRequest",
    "Supplier",
    "Product",
    "PRODUCT_CATEGORIES",
    "Sale",
    "SaleItem",
]
