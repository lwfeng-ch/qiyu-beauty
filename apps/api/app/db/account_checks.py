from sqlalchemy import String,Integer,DateTime,JSON,ForeignKey
from sqlalchemy.orm import Mapped,mapped_column
from . import Base

class AccountCheck(Base):
    __tablename__='publisher_account_checks'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    account:Mapped[str]=mapped_column(ForeignKey('publisher_accounts.id'))
    store:Mapped[str]=mapped_column(ForeignKey('stores.id'))
    requester:Mapped[str]=mapped_column(ForeignKey('people.id'))
    executor:Mapped[str]=mapped_column(ForeignKey('publisher_executors.id'))
    account_version:Mapped[int]=mapped_column(Integer)
    executor_version:Mapped[int]=mapped_column(Integer)
    expected_identity:Mapped[str]=mapped_column(String)
    identity_kind:Mapped[str]=mapped_column(String)
    state:Mapped[str]=mapped_column(String)
    lease_id:Mapped[str|None]=mapped_column(String,nullable=True)
    expires:Mapped[object]=mapped_column(DateTime(timezone=True))
    valid_until:Mapped[object|None]=mapped_column(DateTime(timezone=True),nullable=True)
    observations:Mapped[dict]=mapped_column(JSON)
    evidence_path:Mapped[str|None]=mapped_column(String,nullable=True)
