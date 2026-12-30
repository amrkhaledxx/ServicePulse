from sqlalchemy import inspect, select
from sqlalchemy.dialects.postgresql import insert

from backend.database import engine
from backend.models import Base, Service


def setup_database():

    Base.metadata.create_all(bind=engine)

    with engine.begin() as connection:

        statement = insert(Service).values(
            name="TechStore",
            url="http://127.0.0.1:8000/",
            is_active=True,
            check_interval=10
        )

        statement = statement.on_conflict_do_nothing(
            index_elements=["name"]
        )

        connection.execute(statement)

        tables = inspect(connection).get_table_names()

        print("Database tables created successfully!")

        for table in tables:
            print("-", table)

        service = connection.execute(
            select(Service.name).where(Service.name == "TechStore")
        ).scalar_one()

        print("Service registered:", service)


if __name__ == "__main__":
    setup_database()
