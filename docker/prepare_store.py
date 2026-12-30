"""Prepare only the isolated TechStore database, without interactive setup."""
from backend.database import engine
from backend.setup_store import setup_catalog
from backend.setup_users import setup_users
from backend.setup_cart import setup_cart
from backend.setup_orders import setup_orders
from backend.setup_payments import setup_payments

if __name__ == "__main__":
    setup_catalog(engine)
    setup_users()
    setup_cart()
    setup_orders()
    setup_payments()
    engine.dispose()
