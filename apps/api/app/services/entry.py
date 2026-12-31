"""Opt-in storefronts, new customer accounts and manager-approved project facts."""
import os
import secrets

from sqlalchemy import select

from app.db.models import Account, AppointmentWaitlist, Event, Person, Service, Store
from app.db.operations import OperationRecord
from app.services import accounts, booking, marketing_content, role_mapping
from app.services.schedule import ZONE

SHOP = 'entry.shop'
PROFILE = 'entry.profile'
FIELDS = ('steps', 'includes', 'extras', 'notes')


def _demo(store):
    return (os.getenv('DEV_LOGIN') == 'true' and store.id == 'DEMO_HX'
            and store.tenant == 'DEMO_TENANT' and store.data.get('sampleDataset') == 'workbench-v1')


def _active_code(s, store):
    return s.scalar(select(OperationRecord).where(
        OperationRecord.kind == SHOP, OperationRecord.store == store.id,
        OperationRecord.status == 'active').execution_options(populate_existing=True))


def shop_code(s, store):
    """Return the current public code only when a storefront is open."""
    if store.data.get('status', 'active') != 'active':
        return None
    if _demo(store):
        return 'hx'
    record = _active_code(s, store)
    return record.data['code'] if record else None


def public_store(s, shop, *, lock=False):
    """Never accept an internal identifier or disclose an inactive store."""
    code = shop.strip().lower()
    if code == 'hx':
        store_id = 'DEMO_HX'
    else:
        record = s.get(OperationRecord, f'{SHOP}.{code}')
        store_id = record.store if record and record.kind == SHOP and record.status == 'active' else None
    store = s.scalar(select(Store).where(Store.id == store_id).with_for_update()) if lock else (
        s.get(Store, store_id) if store_id else None)
    if not store or shop_code(s, store) != code:
        booking.fail('NOT_FOUND', '门店码无效或入口已关闭，请向门店核实。', 404)
    return store


def register(s, body):
    """Always create a new identity. Names and referral codes cannot claim existing data."""
    name = body.name.strip()
    if not name or not name.isprintable():
        booking.fail('INVALID_NAME', '请填写有效的虚构昵称。', 422)
    store = public_store(s, body.shop, lock=True)
    username = body.username.lower()
    if s.scalar(select(Account.id).where(Account.username == username)):
        unavailable_account()
    person = Person(id='GC-' + booking.uid(), store=store.id, name=name, role='customer',
                    role_code='customer', data={'selfRegistered': True, 'balanceFen': 0, 'cards': []})
    s.add(person)
    s.flush()
    s.add(Account(id=booking.uid(), username=username, actor=person.id, must_change_password=False,
                  password_hash=accounts.hash_password(body.password.get_secret_value()),
                  password_changed_at=booking.now()))
    s.add(Event(id=booking.uid(), actor=person.id, store=store.id, kind='entry.registered', data={}))
    return accounts.session(s, person)


def unavailable_account():
    booking.fail('ACCOUNT_UNAVAILABLE', '无法开通该账号，请换一个账号或使用原账号登录。')


def _manager(s, actor, *, lock=False):
    store = booking.lock_store(s, actor) if lock else s.get(Store, actor.store)
    person = booking.current_actor(s, actor)
    if person.role != 'manager' or role_mapping.role_code(person) != 'store_manager':
        booking.fail('FORBIDDEN', '仅本店店长可管理顾客入口与项目资料。', 403)
    role_mapping.require_permission(s, person, 'masterdata.manage')
    return store


def set_access(s, actor, body):
    """Close old URLs permanently. Reopening generates a different public code."""
    store = _manager(s, actor, lock=True)
    if _demo(store) or store.data.get('status', 'active') != 'active':
        booking.fail('ENTRY_LOCKED', '体验入口或已暂停的门店不可在此变更。')
    active = _active_code(s, store)
    if (active.data['code'] if active else None) != body.current:
        booking.fail('ENTRY_STALE', '门店码已变化，请刷新后再核对。')
    if body.enabled and not active:
        code = secrets.token_hex(6)
        s.add(OperationRecord(id=f'{SHOP}.{code}', kind=SHOP, store=store.id,
                              actor=actor.id, status='active', data={'code': code}))
    elif not body.enabled and active:
        active.status = 'closed'
        active.version += 1
    else:
        return {'shop': body.current}
    s.add(Event(id=booking.uid(), actor=actor.id, store=store.id, kind='entry.access',
                data={'enabled': body.enabled}))
    s.flush()
    return {'shop': shop_code(s, store)}


def _facts(service):
    return {key: service.data[key] for key in ('name', 'minutes', 'priceFen', 'active')}


def _profiles(s, store_id):
    rows = s.scalars(select(OperationRecord).where(
        OperationRecord.kind == PROFILE, OperationRecord.store == store_id))
    return {row.subject: row for row in rows}


def _public_profile(row, service):
    if not row or not service.data.get('active') or row.data.get('facts') != _facts(service):
        return None
    approved = row.data.get('approved')
    return {key: approved[key] for key in FIELDS} if approved else None


def published(s, store_id, services):
    """Approved display fields only. A change in offering facts invalidates prior approval."""
    rows = _profiles(s, store_id)
    return {item.id: _public_profile(rows.get(item.id), item) for item in services}


def _view(service, row):
    data = row.data if row else {}
    return {'id': service.id, **_facts(service), 'version': row.version if row else 0,
            'draft': data.get('draft'), 'approved': _public_profile(row, service),
            'stale': bool(data.get('approved') and data['facts'] != _facts(service))}


def editor(s, actor):
    store = _manager(s, actor)
    rows = _profiles(s, store.id)
    services = s.scalars(select(Service).where(Service.store == store.id).order_by(Service.id))
    return {'name': store.data['name'], 'shop': shop_code(s, store),
            'editable': not _demo(store) and store.data.get('status', 'active') == 'active',
            'services': [_view(service, rows.get(service.id)) for service in services]}


def edit(s, actor, service_id, body):
    """Keep drafts separate from public facts and require approval of the saved version."""
    store = _manager(s, actor, lock=True)
    service = s.scalar(select(Service).where(Service.store == store.id, Service.id == service_id))
    if not service:
        booking.fail('NOT_FOUND', '本店没有此项目。', 404)
    row = s.get(OperationRecord, f'{PROFILE}.{service.id}')
    if body.version != (row.version if row else 0):
        booking.fail('PROFILE_STALE', '资料已变化，请刷新后重新核对。')
    if body.action == 'save':
        if not body.profile:
            booking.fail('PROFILE_EMPTY', '请填写项目资料。', 422)
        if not row:
            row = OperationRecord(id=f'{PROFILE}.{service.id}', kind=PROFILE, store=store.id,
                                  actor=actor.id, subject=service.id, status='draft', data={}, version=0)
            s.add(row)
        row.data = {**row.data, 'draft': body.profile.model_dump(), 'draftFacts': _facts(service)}
        row.status = 'draft'
    else:
        if body.confirmed is not True or body.profile or not row:
            booking.fail('REVIEW_REQUIRED', '请先保存草稿并核对资料。', 422)
        if body.action == 'approve':
            if not service.data['active'] or row.data['draftFacts'] != _facts(service):
                booking.fail('PROFILE_STALE', '项目已下架或价格、时长等有变化，请刷新并重新保存草稿。')
            draft = row.data['draft']
            check = marketing_content.precheck(service.data['name'], ' '.join(draft.values()))
            if not check['ok']:
                booking.fail('PROFILE_INVALID', marketing_content.error_text(check['errors']), 422)
            row.data = {**row.data, 'approved': draft, 'facts': _facts(service)}
            row.status = 'approved'
        else:
            row.data = {key: val for key, val in row.data.items() if key not in ('approved', 'facts')}
            row.status = 'withdrawn'
    row.version += 1
    s.add(Event(id=booking.uid(), actor=actor.id, store=store.id, kind=f'entry.profile.{body.action}',
                data={'service': service.id, 'version': row.version}))
    s.flush()
    return _view(service, row)


def resolve_waitlist(s, appointment):
    """Called only on a new confirmation while the caller holds the store lock."""
    day = appointment.start.astimezone(ZONE).date().isoformat()
    rows = s.scalars(select(AppointmentWaitlist).where(
        AppointmentWaitlist.store == appointment.store, AppointmentWaitlist.customer == appointment.customer,
        AppointmentWaitlist.service_id == appointment.data['service'], AppointmentWaitlist.want_date == day,
        AppointmentWaitlist.status == 'waiting').with_for_update())
    start = appointment.start.astimezone(ZONE).strftime('%H:%M')
    end = appointment.end.astimezone(ZONE).strftime('%H:%M')
    for row in rows:
        if ((row.staff_id and row.staff_id != appointment.staff)
                or (row.start_time and row.start_time != start)
                or (row.data.get('earliest') and row.data['earliest'] > start)
                or (row.data.get('latest') and row.data['latest'] < end)
                or (row.data.get('budgetFen') is not None and appointment.data['extraFen'] > row.data['budgetFen'])):
            continue
        row.status = 'matched'
        row.revision += 1
        row.data = {**row.data, 'matchedAppointment': appointment.id}
        s.add(Event(id=booking.uid(), actor=appointment.actor, store=appointment.store, kind='waitlist.matched',
                    data={'waitlist': row.id, 'appointment': appointment.id, 'revision': row.revision}))
