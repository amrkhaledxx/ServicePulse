import os
from pathlib import Path
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

in_compose = os.getenv("SERVICEPULSE_DOCKER") == "1"
if in_compose:
    db_password = Path("/run/secrets/pulse_pw").read_text().strip()
else:
    config = dotenv_values(Path(__file__).with_name(".env"), interpolate=False)
    db_password = config["DB_PASSWORD"]

database_url = URL.create(
    drivername="postgresql+psycopg",
    username="servicepulse_user",
    password=db_password,
    host="postgres" if in_compose else "127.0.0.1",
    port=5432,
    database="servicepulse_db"
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 5}
)

SessionLocal = sessionmaker(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


if __name__ == "__main__":
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT current_database(), current_user")
        ).one()

        print("Database connected successfully!")
        print("Database:", result[0])
        print("User:", result[1])
