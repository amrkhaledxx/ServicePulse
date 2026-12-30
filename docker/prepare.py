"""Create the Compose schema before the single scheduler starts."""
from sqlalchemy.dialects.postgresql import insert

from backend.database import engine
from backend.models import Base, Service
from backend.alerts import ServiceAlert  # Register the alert table in Base.metadata
from backend.targets import TARGETS


def prepare():
    if engine.url.host != "postgres" or engine.url.database != "servicepulse_db":
        raise RuntimeError("This setup only runs inside the ServicePulse Compose stack.")
    Base.metadata.create_all(engine)
    with engine.begin() as db:
        for target in TARGETS.values():
            statement = insert(Service).values(name=target.name, url=target.url,
                                              is_active=True, check_interval=10)
            db.execute(statement.on_conflict_do_nothing(index_elements=["name"]))
    engine.dispose()


if __name__ == "__main__":
    prepare()
