from sqlalchemy import (
    Column, Integer, String, Float,
    DateTime, ForeignKey, Boolean,
    CheckConstraint, Index, func
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Service(Base):
    __tablename__ = "services"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    url = Column(String(500), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    check_interval = Column(Integer, default=10, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (
        CheckConstraint("check_interval > 0"),
    )


class HealthCheck(Base):
    __tablename__ = "health_checks"

    id = Column(Integer, primary_key=True)
    service_id = Column(
        Integer, ForeignKey("services.id"), nullable=False
    )
    status = Column(String(20), nullable=False)
    status_code = Column(Integer)
    response_time_ms = Column(Float)
    checked_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('UP','DOWN','TIMEOUT','UNHEALTHY')"
        ),
        CheckConstraint("response_time_ms >= 0"),
        Index("ix_checks_service_time", "service_id", "checked_at"),
    )


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    service_id = Column(
        Integer, ForeignKey("services.id"), nullable=False
    )
    reason = Column(String(255))
    started_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    resolved_at = Column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("resolved_at >= started_at"),
    )


Index(
    "unique_open_incident",
    Incident.service_id,
    unique=True,
    postgresql_where=Incident.resolved_at.is_(None)
)
