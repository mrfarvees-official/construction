
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infrastructure.database.local.base import LocalBase


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AppSetting(LocalBase):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)

    key: Mapped[str] = mapped_column(
        String(150),
        unique=True,
        index=True,
        nullable=False,
    )

    value: Mapped[Any] = mapped_column(JSON, nullable=False)

    description: Mapped[str | None] = mapped_column(Text)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class OperatingConfig(LocalBase):
    __tablename__ = "operating_config"

    id: Mapped[int] = mapped_column(primary_key=True)

    mode: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="standalone",
    )

    active_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("connection_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )

    configured: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    active_profile: Mapped["ConnectionProfile | None"] = relationship(
        foreign_keys=[active_profile_id],
    )


class ConnectionProfile(LocalBase):
    __tablename__ = "connection_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    backend: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    base_url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    credential_ref: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    verify_tls: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("name", "backend", name="uq_profile_name_backend"),
    )


class HostConfig(LocalBase):
    __tablename__ = "host_config"

    id: Mapped[int] = mapped_column(primary_key=True)

    bind_host: Mapped[str] = mapped_column(
        String(255),
        default="127.0.0.1",
        nullable=False,
    )

    port: Mapped[int] = mapped_column(
        Integer,
        default=8765,
        nullable=False,
    )

    auto_start: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    discovery_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    service_name: Mapped[str] = mapped_column(
        String(100),
        default="Construction Host",
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("port", name="uq_host_config_port"),
    )


class ClientConfig(LocalBase):
    __tablename__ = "client_config"

    id: Mapped[int] = mapped_column(primary_key=True)

    auto_reconnect: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    discovery_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    connection_timeout: Mapped[int] = mapped_column(
        Integer,
        default=10,
        nullable=False,
    )

    reconnect_interval: Mapped[int] = mapped_column(
        Integer,
        default=5,
        nullable=False,
    )
