"""Database adapter for the independent containerized TechStore copy."""
from pathlib import Path
from sqlalchemy import URL, create_engine

secrets = Path("/run/secrets")
config = {"JWT_SECRET": (secrets / "store_jwt").read_text().strip()}
url = URL.create("postgresql+psycopg", username="techstore_user",
                 password=(secrets / "store_pw").read_text().strip(),
                 host="postgres", port=5432, database="techstore_db")
engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
