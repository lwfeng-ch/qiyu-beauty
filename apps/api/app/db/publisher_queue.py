from sqlalchemy import String,Integer,Boolean,DateTime,JSON,ForeignKey,UniqueConstraint
from sqlalchemy.orm import Mapped,mapped_column
from . import Base

class PublisherExecutor(Base):
    __tablename__='publisher_executors'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    store:Mapped[str]=mapped_column(ForeignKey('stores.id'))
    name:Mapped[str]=mapped_column(String)
    token_hash:Mapped[str]=mapped_column(String)
    version:Mapped[int]=mapped_column(Integer)
    enabled:Mapped[bool]=mapped_column(Boolean)
    expires_at:Mapped[object]=mapped_column(DateTime(timezone=True))
    last_seen:Mapped[object|None]=mapped_column(DateTime(timezone=True),nullable=True)

class PublisherAccount(Base):
    __tablename__='publisher_accounts'
    __table_args__=(UniqueConstraint('store','channel','label'),)
    id:Mapped[str]=mapped_column(String,primary_key=True)
    store:Mapped[str]=mapped_column(ForeignKey('stores.id'))
    channel:Mapped[str]=mapped_column(String)
    label:Mapped[str]=mapped_column(String)
    executor:Mapped[str]=mapped_column(ForeignKey('publisher_executors.id'))
    version:Mapped[int]=mapped_column(Integer)
    enabled:Mapped[bool]=mapped_column(Boolean)
    status:Mapped[str]=mapped_column(String)

class PublisherDelivery(Base):
    __tablename__='publisher_deliveries'
    __table_args__=(UniqueConstraint('job','channel'),)
    id:Mapped[str]=mapped_column(String,primary_key=True)
    job:Mapped[str]=mapped_column(ForeignKey('publish_jobs.id'))
    channel:Mapped[str]=mapped_column(String)
    account:Mapped[str]=mapped_column(ForeignKey('publisher_accounts.id'))
    executor:Mapped[str]=mapped_column(ForeignKey('publisher_executors.id'))
    account_version:Mapped[int]=mapped_column(Integer)
    executor_version:Mapped[int]=mapped_column(Integer)
    state:Mapped[str]=mapped_column(String)
    version:Mapped[int]=mapped_column(Integer)
    lease_id:Mapped[str|None]=mapped_column(String,nullable=True)
    lease_until:Mapped[object|None]=mapped_column(DateTime(timezone=True),nullable=True)
    attempt:Mapped[int]=mapped_column(Integer)
    result:Mapped[dict]=mapped_column(JSON)
