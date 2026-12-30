from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from . import Base


class ManualPublishReceipt(Base):
    __tablename__ = 'manual_publish_receipts'
    __table_args__ = (
        UniqueConstraint('job', 'channel', 'revision'),
        UniqueConstraint('store', 'actor', 'request_key'),
    )
    id: Mapped[str] = mapped_column(String, primary_key=True)
    job: Mapped[str] = mapped_column(ForeignKey('publish_jobs.id'))
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    channel: Mapped[str] = mapped_column(String)
    revision: Mapped[int] = mapped_column(Integer)
    request_key: Mapped[str] = mapped_column(String)
    fingerprint: Mapped[str] = mapped_column(String)
    state: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    note: Mapped[str] = mapped_column(String)
    created: Mapped[object] = mapped_column(DateTime(timezone=True))
