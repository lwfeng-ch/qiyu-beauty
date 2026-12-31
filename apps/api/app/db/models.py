from sqlalchemy import String, Integer, Boolean, DateTime, JSON, Text, ForeignKey, UniqueConstraint, CheckConstraint, event, select, text
from sqlalchemy.orm import Mapped, mapped_column
from . import Base

class Store(Base):
    __tablename__ = 'stores'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant: Mapped[str] = mapped_column(String)
    data: Mapped[dict] = mapped_column(JSON)

class Person(Base):
    __tablename__ = 'people'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    name: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    can_book: Mapped[bool] = mapped_column(Boolean, default=False)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    can_manage_access: Mapped[bool] = mapped_column(Boolean, default=False, server_default='false')
    access_revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    auth_epoch: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    role_code: Mapped[str | None] = mapped_column(String, nullable=True)

class RoleMapping(Base):
    __tablename__ = 'role_mappings'
    __table_args__ = (CheckConstraint("target_role IN ('manager','staff','customer')", name='role_mapping_target_role'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    target_role: Mapped[str] = mapped_column(String)
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class LedgerOrder(Base):
    __tablename__ = 'ledger_orders'
    __table_args__ = (CheckConstraint('amount_fen >= 0', name='ledger_order_amount'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    customer: Mapped[str | None] = mapped_column(ForeignKey('people.id'), nullable=True)
    amount_fen: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class LedgerPayment(Base):
    __tablename__ = 'ledger_payments'
    __table_args__ = (CheckConstraint('amount_fen > 0', name='ledger_payment_amount'),
                      UniqueConstraint('store', 'voucher', name='ledger_payment_voucher'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey('ledger_orders.id'))
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    amount_fen: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str | None] = mapped_column(String, nullable=True)
    voucher: Mapped[str | None] = mapped_column(String, nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class LedgerRefund(Base):
    __tablename__ = 'ledger_refunds'
    __table_args__ = (CheckConstraint('amount_fen > 0', name='ledger_refund_amount'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey('ledger_orders.id'))
    payment_id: Mapped[str | None] = mapped_column(ForeignKey('ledger_payments.id'), nullable=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    amount_fen: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class LedgerReconciliation(Base):
    __tablename__ = 'ledger_reconciliations'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    source_name: Mapped[str] = mapped_column(String)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class AppointmentWaitlist(Base):
    __tablename__ = 'appointment_waitlist'
    __table_args__ = (CheckConstraint("status IN ('waiting','cancelled','matched')", name='waitlist_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    customer: Mapped[str] = mapped_column(ForeignKey('people.id'))
    service_id: Mapped[str] = mapped_column(String)
    staff_id: Mapped[str | None] = mapped_column(ForeignKey('people.id'), nullable=True)
    want_date: Mapped[str] = mapped_column(String(10))
    start_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    status: Mapped[str] = mapped_column(String, default='waiting', server_default='waiting')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class FollowUpTask(Base):
    __tablename__ = 'follow_up_tasks'
    __table_args__ = (CheckConstraint("status IN ('draft','confirmed','ignored','cancelled')", name='followup_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    customer: Mapped[str] = mapped_column(ForeignKey('people.id'))
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='draft', server_default='draft')
    due_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class MarketingContent(Base):
    __tablename__ = 'marketing_contents'
    __table_args__ = (CheckConstraint("status IN ('draft','approved','archived')", name='marketing_content_status'),
                      CheckConstraint("channel IN ('douyin','xiaohongshu','wechat','moment')", name='marketing_content_channel'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    channel: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(Text)
    template: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='draft', server_default='draft')
    service_id: Mapped[str | None] = mapped_column(String, nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class MarketingAsset(Base):
    __tablename__ = 'marketing_assets'
    __table_args__ = (CheckConstraint("kind IN ('image','copy','script','template')", name='marketing_asset_kind'),
                      CheckConstraint("status IN ('active','archived')", name='marketing_asset_status'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    kind: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    path: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default='active', server_default='active')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class PublishRecord(Base):
    __tablename__ = 'publish_records'
    __table_args__ = (CheckConstraint("status IN ('recorded','voided')", name='publish_record_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    content_id: Mapped[str | None] = mapped_column(ForeignKey('marketing_contents.id'), nullable=True)
    platform: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='recorded', server_default='recorded')
    published_at: Mapped[str | None] = mapped_column(String, nullable=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class AgentProfile(Base):
    __tablename__ = 'agent_profiles'
    __table_args__ = (CheckConstraint("kind IN ('reception','followup','reminder','custom')", name='agent_profile_kind'),
                      CheckConstraint("status IN ('active','disabled','archived')", name='agent_profile_status'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    name: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='active', server_default='active')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class Workflow(Base):
    __tablename__ = 'workflows'
    __table_args__ = (CheckConstraint("status IN ('draft','published','archived')", name='workflow_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    name: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='draft', server_default='draft')
    version: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    nodes: Mapped[list] = mapped_column(JSON, default=list)
    edges: Mapped[list] = mapped_column(JSON, default=list)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class WorkflowRun(Base):
    __tablename__ = 'workflow_runs'
    __table_args__ = (CheckConstraint("status IN ('completed','rejected')", name='workflow_run_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    workflow_id: Mapped[str] = mapped_column(ForeignKey('workflows.id'))
    workflow_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String, default='completed', server_default='completed')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class Dashboard(Base):
    __tablename__ = 'dashboards'
    __table_args__ = (CheckConstraint("status IN ('draft','published')", name='dashboard_status'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    name: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default='draft', server_default='draft')
    version: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=text('now()'))

class Login(Base):
    __tablename__ = 'logins'
    token: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String, default='development', server_default='development')
    auth_epoch: Mapped[int] = mapped_column(Integer, default=1, server_default='1')

class Account(Base):
    __tablename__ = 'accounts'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    username: Mapped[str] = mapped_column(String, unique=True)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'), unique=True)
    password_hash: Mapped[str] = mapped_column(String)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    password_changed_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)

class PersonnelReview(Base):
    __tablename__ = 'personnel_reviews'
    __table_args__ = (UniqueConstraint('store','actor','request_key'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    target: Mapped[str | None] = mapped_column(ForeignKey('people.id'), nullable=True)
    kind: Mapped[str] = mapped_column(String)
    expected_epoch: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String, nullable=True)

class Service(Base):
    __tablename__ = 'services'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    data: Mapped[dict] = mapped_column(JSON)

class Task(Base):
    __tablename__ = 'tasks'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    version: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default='待补充')
    conditions: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    human: Mapped[bool] = mapped_column(Boolean, default=False)

class Quote(Base):
    __tablename__ = 'quotes'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    customer: Mapped[str] = mapped_column(ForeignKey('people.id'))
    task: Mapped[str | None] = mapped_column(ForeignKey('tasks.id'), nullable=True)
    version: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))

class Review(Base):
    __tablename__ = 'reviews'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    quote: Mapped[str] = mapped_column(ForeignKey('quotes.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    version: Mapped[int] = mapped_column(Integer)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))

class Appointment(Base):
    __tablename__ = 'appointments'
    __table_args__ = (CheckConstraint("status IN ('scheduled','arrived','cancelled','in_service','completed')", name='appointment_status'),
                      CheckConstraint('revision > 0', name='appointment_revision'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    quote: Mapped[str] = mapped_column(ForeignKey('quotes.id'), unique=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    customer: Mapped[str] = mapped_column(ForeignKey('people.id'))
    staff: Mapped[str] = mapped_column(ForeignKey('people.id'))
    bed: Mapped[str] = mapped_column(String)
    start: Mapped[object] = mapped_column(DateTime(timezone=True))
    end: Mapped[object] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String, default='scheduled', server_default='scheduled')
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    service_started_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    service_completed_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)

class AppointmentChange(Base):
    __tablename__ = 'appointment_changes'
    __table_args__ = (UniqueConstraint('store', 'actor', 'request_key'),
                      CheckConstraint("kind IN ('reschedule','cancel','arrive','start','finish')", name='appointment_change_kind'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    kind: Mapped[str] = mapped_column(String)
    expected_revision: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String, nullable=True)

class CareRecord(Base):
    __tablename__ = 'care_records'
    __table_args__ = (UniqueConstraint('appointment', 'revision'),
                      UniqueConstraint('store', 'actor', 'request_key'),
                      CheckConstraint("state IN ('draft','published')", name='care_record_state'))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'))
    revision: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    created: Mapped[object] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String)
    summary: Mapped[str] = mapped_column(String)
    aftercare: Mapped[str] = mapped_column(String)
    internal_notes: Mapped[str] = mapped_column(String)
    request_key: Mapped[str | None] = mapped_column(String, nullable=True)
    fingerprint: Mapped[str] = mapped_column(String, default='')
    correction_reason: Mapped[str] = mapped_column(String, default='', server_default='')
    supersedes: Mapped[str | None] = mapped_column(ForeignKey('care_records.id'), nullable=True)

class CareCorrectionReview(Base):
    __tablename__ = 'care_correction_reviews'
    __table_args__ = (UniqueConstraint('store', 'actor', 'request_key'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'))
    appointment_revision: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String, nullable=True)

class AccessReview(Base):
    __tablename__ = 'access_reviews'
    __table_args__ = (UniqueConstraint('store', 'actor', 'request_key'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(ForeignKey('stores.id'))
    actor: Mapped[str] = mapped_column(ForeignKey('people.id'))
    target: Mapped[str] = mapped_column(ForeignKey('people.id'))
    expected_revision: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[object] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String, nullable=True)

class Receipt(Base):
    __tablename__ = 'receipts'
    __table_args__ = (UniqueConstraint('store', 'actor', 'key'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    store: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(String)
    key: Mapped[str] = mapped_column(String)
    fingerprint: Mapped[str] = mapped_column(String)
    appointment: Mapped[str] = mapped_column(ForeignKey('appointments.id'))

class Event(Base):
    __tablename__ = 'events'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    data: Mapped[dict] = mapped_column(JSON)
    store: Mapped[str | None] = mapped_column(ForeignKey('stores.id'), nullable=True)
    created_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True,
        default=lambda: __import__('app.services.booking',fromlist=['now']).now())

@event.listens_for(Event, 'before_insert')
def assign_event_store(mapper, connection, target):
    store = connection.scalar(select(Person.store).where(Person.id == target.actor))
    if store is not None:
        target.store = store

class Message(Base):
    __tablename__ = 'messages'
    __table_args__ = (UniqueConstraint('task', 'client_id'),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    task: Mapped[str] = mapped_column(ForeignKey('tasks.id'))
    client_id: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(String)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
