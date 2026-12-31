"""Appointment waitlist: register, cancel, list and match hints (P2b).

Hints only: never holds slots, never sends outbound messages, never writes appointments.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Appointment, AppointmentChange, AppointmentWaitlist, Event, Person, Service, Store
from app.services import booking, role_mapping, scheduling_rules

ZONE = timezone(timedelta(hours=8))


def _key(value):
    text = (value or '').strip()
    return text or None


def derived_id(store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'WL-{digest}'
    return f'WL-{booking.uid()[:24]}'


def _bad(message):
    booking.fail('INVALID_WAITLIST', message, 422)


def _parse_date(value):
    try:
        day = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        _bad('期望日期格式应为 YYYY-MM-DD')
    if day < booking.now().astimezone(ZONE).date():
        _bad('期望日期不能早于今天')
    return day


def _parse_time(value):
    if value is None:
        return None
    try:
        datetime.strptime(str(value), '%H:%M')
    except ValueError:
        _bad('期望开始时间格式应为 HH:MM')
    return str(value)


def view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'customer': row.customer, 'customerName': data.get('customerName'),
            'serviceId': row.service_id, 'serviceName': data.get('serviceName'),
            'staffId': row.staff_id, 'wantDate': row.want_date, 'startTime': row.start_time,
            'earliest': data.get('earliest'), 'latest': data.get('latest'),
            'matchedAppointment': data.get('matchedAppointment'),
            'status': row.status, 'note': data.get('note'), 'revision': row.revision,
            'createdAt': row.created_at.isoformat() if row.created_at else None}


def create(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'waitlist.manage')
    customer = s.get(Person, body['customer'])
    if not customer or customer.store != actor.store or customer.role != 'customer' or not customer.active:
        _bad('顾客不存在或不属于本店')
    service = s.get(Service, body['serviceId'])
    if not service or service.store != actor.store or not (service.data or {}).get('active'):
        _bad('服务项目不存在或不属于本店')
    staff_id = _key(body.get('staffId'))
    if staff_id:
        staff = s.get(Person, staff_id)
        if not staff or staff.store != actor.store or staff.role != 'staff' or not staff.active:
            _bad('美容师不存在或不属于本店')
    want_date = _parse_date(body.get('wantDate')).isoformat()
    start_time = _parse_time(body.get('startTime'))
    key = _key(body.get('requestKey'))
    wid = derived_id(actor.store, key)
    existing = s.get(AppointmentWaitlist, wid)
    if existing:
        return view(existing)
    query = select(AppointmentWaitlist).where(
        AppointmentWaitlist.store == actor.store, AppointmentWaitlist.customer == customer.id,
        AppointmentWaitlist.service_id == service.id, AppointmentWaitlist.want_date == want_date,
        AppointmentWaitlist.start_time == start_time, AppointmentWaitlist.status == 'waiting')
    query = query.where(AppointmentWaitlist.staff_id == staff_id) if staff_id else query.where(AppointmentWaitlist.staff_id.is_(None))
    same = next((item for item in s.scalars(query) if not item.data.get('earliest')), None)
    if same:
        return view(same)
    row = AppointmentWaitlist(id=wid, store=actor.store, customer=customer.id, service_id=service.id,
                              staff_id=staff_id, want_date=want_date, start_time=start_time, status='waiting',
                              data={'requestKey': key, 'note': body.get('note'), 'operator': actor.id,
                                    'customerName': customer.name, 'serviceName': (service.data or {}).get('name')},
                              revision=1, created_at=booking.now())
    s.add(row); s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='waitlist.created', store=actor.store,
                data={'waitlist': row.id, 'customer': customer.id, 'serviceId': service.id,
                      'staffId': staff_id, 'wantDate': want_date, 'startTime': start_time}))
    return view(row)


def cancel(s, actor, wid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'waitlist.manage')
    row = s.get(AppointmentWaitlist, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '候补记录不存在', 404)
    return cancel_row(s, actor, row, body)


def cancel_row(s, actor, row, body):
    """Caller must hold the store lock and verify ownership or waitlist.manage."""
    if row.status == 'matched':
        booking.fail('WAITLIST_MATCHED', '此候补已转为预约，请在预约日历查看。')
    if row.status == 'cancelled':
        return view(row)
    row.status = 'cancelled'
    row.revision += 1
    row.data = {**(row.data or {}), 'cancelKey': _key(body.get('requestKey')),
                'cancelNote': body.get('note'), 'cancelledBy': actor.id}
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='waitlist.cancelled', store=actor.store,
                data={'waitlist': row.id, 'revision': row.revision}))
    return view(row)


def list_waitlist(s, actor, status=None):
    role_mapping.require_permission(s, actor, 'waitlist.view')
    if status is not None and status not in ('waiting', 'cancelled', 'matched'):
        booking.fail('INVALID_WAITLIST', '状态只能是 waiting、cancelled 或 matched', 422)
    query = select(AppointmentWaitlist).where(AppointmentWaitlist.store == actor.store)
    if status:
        query = query.where(AppointmentWaitlist.status == status)
    rows = s.scalars(query.order_by(AppointmentWaitlist.created_at.desc(), AppointmentWaitlist.id.desc()).limit(200))
    return [view(r) for r in rows]


def _released_for_date(s, store_id, day):
    released = []
    query = select(Appointment).where(Appointment.store == store_id, Appointment.status == 'cancelled')
    for row in s.scalars(query.order_by(Appointment.start.desc()).limit(500)):
        local = row.start.astimezone(ZONE)
        if local.date() != day:
            continue
        released.append({'appointment': row.id, 'kind': 'cancelled', 'staff': row.staff,
                         'start': local.isoformat(), 'end': row.end.astimezone(ZONE).isoformat()})
    changes = select(AppointmentChange).where(AppointmentChange.store == store_id,
                                              AppointmentChange.kind == 'reschedule',
                                              AppointmentChange.result.is_not(None)).order_by(AppointmentChange.id.desc()).limit(500)
    for change in s.scalars(changes):
        before = ((change.data or {}).get('before') or {})
        raw = before.get('start')
        if not raw:
            continue
        try:
            start_local = datetime.fromisoformat(raw).astimezone(ZONE)
        except ValueError:
            continue
        if start_local.date() != day:
            continue
        released.append({'appointment': change.appointment, 'kind': 'rescheduled', 'staff': before.get('staff'),
                         'start': start_local.isoformat(), 'end': before.get('end')})
    return released


def _candidate_staff(s, store_id, service, staff_id):
    if staff_id:
        row = s.get(Person, staff_id)
        return [row] if row and row.store == store_id and row.role == 'staff' and row.active else []
    rows = s.scalars(select(Person).where(Person.store == store_id, Person.role == 'staff',
                                          Person.active.is_(True)).order_by(Person.id))
    return [row for row in rows if service.id in (row.data or {}).get('services', [])]


def _overlap_query(store_id, start, end):
    return select(Appointment).where(Appointment.store == store_id, Appointment.status != 'cancelled',
                                     Appointment.start < end, Appointment.end > start)


def _offer(s, store, entry, service, released):
    reasons = []
    if not service.data.get('active'):
        return {'canOffer': False, 'offerStaffId': None, 'offerBed': None, 'reasons': ['项目已下架']}
    if entry.data.get('earliest') and entry.data.get('latest'):
        from app.services.concierge import available_times, _estimate
        person = s.get(Person, entry.customer)
        if not person or not person.active or person.store != store.id or _estimate(
                person,service,date.fromisoformat(entry.want_date),entry.data.get('allowExistingCard',True),
                entry.data.get('budgetFen'))['overBudget']:
            return {'canOffer':False,'offerStaffId':None,'offerBed':None,'reasons':['请先复核顾客状态、权益与预算']}
        options, _ = available_times(s, store, service, entry.customer, date.fromisoformat(entry.want_date),
                                     entry.data['earliest'], entry.data['latest'])
        return {'canOffer': bool(options), 'offerStaffId': options[0]['staff'] if options else None,
                'offerStart': options[0]['start'].strftime('%H:%M') if options else None,
                'offerBed': None, 'reasons': [] if options else ['意向时段内暂无可约时间']}
    candidates = _candidate_staff(s, store.id, service, entry.staff_id)
    if not candidates:
        return {'canOffer': False, 'offerStaffId': None, 'offerBed': None,
                'reasons': ['没有可服务该项目的在岗美容师']}
    if entry.start_time:
        start = datetime.fromisoformat(f'{entry.want_date}T{entry.start_time}:00').replace(tzinfo=ZONE)
        end = start + timedelta(minutes=int((service.data or {}).get('minutes') or 30))
        free_staff = None
        for staff in candidates:
            errors = scheduling_rules.assignment_errors(staff, service, start, end)
            if errors:
                reasons.append(f'{staff.name}：{errors[0]}')
                continue
            busy = s.scalar(_overlap_query(store.id, start, end).where(Appointment.staff == staff.id))
            if busy:
                reasons.append(f'{staff.name}：该时段已有预约')
                continue
            free_staff = staff
            break
        if free_staff is None:
            return {'canOffer': False, 'offerStaffId': None, 'offerBed': None, 'reasons': reasons or ['该时段仍占用']}
        overlapping = list(s.scalars(_overlap_query(store.id, start, end)))
        used = {row.bed for row in overlapping}
        bed = next((b for b in ((store.data or {}).get('beds') or []) if b not in used), None)
        if not bed:
            reasons.append('床位仍占用')
            return {'canOffer': False, 'offerStaffId': free_staff.id, 'offerBed': None, 'reasons': reasons}
        return {'canOffer': True, 'offerStaffId': free_staff.id, 'offerBed': bed, 'reasons': reasons}
    if released:
        return {'canOffer': True, 'offerStaffId': entry.staff_id or candidates[0].id, 'offerBed': None,
                'reasons': [f'当日有 {len(released)} 个释放空档，可据此人工回看候补']}
    return {'canOffer': False, 'offerStaffId': None, 'offerBed': None, 'reasons': ['当日暂无释放空档']}


def matches(s, actor, date_text, service_id=None):
    role_mapping.require_permission(s, actor, 'waitlist.view')
    day = _parse_date(date_text)
    store = s.get(Store, actor.store)
    if not store:
        booking.fail('NOT_FOUND', '门店不存在', 404)
    query = select(AppointmentWaitlist).where(AppointmentWaitlist.store == actor.store,
                                              AppointmentWaitlist.want_date == day.isoformat(),
                                              AppointmentWaitlist.status == 'waiting')
    if service_id:
        query = query.where(AppointmentWaitlist.service_id == service_id)
    entries = list(s.scalars(query.order_by(AppointmentWaitlist.created_at, AppointmentWaitlist.id).limit(200)))
    released = _released_for_date(s, actor.store, day)
    out = []
    for entry in entries:
        service = s.get(Service, entry.service_id)
        if not service:
            out.append({**view(entry), 'canOffer': False, 'offerStaffId': None, 'offerBed': None,
                        'reasons': ['项目已不存在']})
            continue
        offer = _offer(s, store, entry, service, released)
        out.append({**view(entry), **offer})
    return {'date': day.isoformat(), 'entries': out, 'released': released,
            'notice': '仅提示可回看的候补与空档；不自动占位、不自动通知，需人工确认后再登记预约。'}
