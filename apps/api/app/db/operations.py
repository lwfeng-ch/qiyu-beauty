"""Durable scoped business operations, versioned separately from immutable audit events."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OperationRecord(Base):
    __tablename__ = 'operation_records'
    __table_args__ = (
        Index('ix_operation_subject', 'store', 'kind', 'subject'),
        Index('ix_operation_state', 'store', 'kind', 'status', 'created_at'),
    )
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    kind: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    subject: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer, default=1)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
