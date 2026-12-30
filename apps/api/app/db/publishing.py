from sqlalchemy import String, Integer, Boolean, DateTime, JSON, ForeignKey, UniqueConstraint, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from . import Base

class PublishScope(Base):
    __tablename__ = 'publish_scopes'
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'), primary_key=True)

class PublishGrant(Base):
    __tablename__ = 'publish_grants'
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'), primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'), primary_key=True)
    allowed: Mapped[bool] = mapped_column(Boolean, default=False)

class PublishAsset(Base):
    __tablename__ = 'publish_assets'
    __table_args__ = (UniqueConstraint('store','actor','hash'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    name: Mapped[str] = mapped_column(String)
    hash: Mapped[str] = mapped_column(String)
    mime: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(BigInteger)
    path: Mapped[str] = mapped_column(String)

class PublishWork(Base):
    __tablename__ = 'publish_works'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    version: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)

class PublishReview(Base):
    __tablename__ = 'publish_reviews'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    work: Mapped[str] = mapped_column(ForeignKey('publish_works.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    version: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String)
    store_hash: Mapped[str] = mapped_column(String)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)

class PublishJob(Base):
    __tablename__ = 'publish_jobs'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    work: Mapped[str] = mapped_column(ForeignKey('publish_works.id'))
    version: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    snapshot: Mapped[dict] = mapped_column(JSON)
    rows: Mapped[dict] = mapped_column(JSON)
    created: Mapped[object] = mapped_column(DateTime(timezone=True))

class PublishRequest(Base):
    __tablename__ = 'publish_requests'
    __table_args__ = (UniqueConstraint('store','actor','key'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    key: Mapped[str] = mapped_column(String)
    fingerprint: Mapped[str] = mapped_column(String)
    job: Mapped[str] = mapped_column(ForeignKey('publish_jobs.id'))
