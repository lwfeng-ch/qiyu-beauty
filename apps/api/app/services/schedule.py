"""Read-only, role-scoped appointment calendar. Never promises availability."""
from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy import select
from app.db.models import Appointment, Person, Store
from app.services import booking

ZONE = timezone(timedelta(hours=8))


def scoped(s, actor, staff_id=None, bed_id=None):
    current = booking.current_actor(s,actor)
    if (not current or current.store != actor.store or current.role != actor.role
            or current.role not in ('manager', 'staff', 'customer')):
        booking.fail('FORBIDDEN', '当前身份无权读取这些日程', 403)
    store = s.get(Store, current.store)
    if not store:
        booking.fail('NOT_FOUND', '门店不存在', 404)
    query = select(Appointment).where(Appointment.store == current.store)
    if current.role != 'manager':
        if staff_id is not None or bed_id is not None:
            booking.fail('FORBIDDEN', '当前身份只能查看自己的日程，不支持资源筛选', 403)
        query = query.where(Appointment.staff == current.id) if current.role == 'staff' else query.where(Appointment.customer == current.id)
    else:
        if staff_id is not None:
            staff = s.get(Person, staff_id)
            if not staff or staff.store != current.store or staff.role != 'staff':
                booking.fail('NOT_FOUND', '本店没有该美容师', 404)
            query = query.where(Appointment.staff == staff_id)
        if bed_id is not None:
            if bed_id not in store.data.get('beds', []):
                booking.fail('NOT_FOUND', '本店没有该床位', 404)
            query = query.where(Appointment.bed == bed_id)
    return current, store, query


def item(a, role):
    result = {'id': a.id, 'customer': a.customer, 'customerName': a.data['customerName'],
        'staff': a.staff, 'staffName': a.data['staffName'], 'serviceName': a.data['serviceName'],
        'start': a.start.astimezone(ZONE).isoformat(), 'end': a.end.astimezone(ZONE).isoformat(),
        'minutes': a.data['minutes'], 'status': {'scheduled':'待到店','arrived':'已到店','cancelled':'已取消','in_service':'服务中','completed':'已完成'}[a.status], 'appointmentVersion': a.revision}
    if role in ('manager', 'staff'):
        result['bed'] = a.bed
    if role in ('manager', 'customer'):
        result['extraFen'] = a.data['extraFen']
    if role == 'manager':
        result.update(actor=a.actor, source=a.data.get('source'), version=a.data.get('version'))
    if a.data.get('exceptionKind') == 'absent':
        result['status'] = '未到店'
    result['serviceStartedAt'] = a.service_started_at.astimezone(ZONE).isoformat() if a.service_started_at else None
    result['serviceCompletedAt'] = a.service_completed_at.astimezone(ZONE).isoformat() if a.service_completed_at else None
    return result


def overlap_minutes(a, lower, upper):
    return max(0, int((min(a.end, upper) - max(a.start, lower)).total_seconds() // 60))


def calendar(s, actor, from_date: date | None, days: int, staff_id=None, bed_id=None, include_cancelled=False):
    current, store, query = scoped(s, actor, staff_id, bed_id)
    today = booking.now().astimezone(ZONE).date()
    start_date = from_date or today
    if not 1 <= days <= 31:
        booking.fail('INVALID_RANGE', '一次最多查看31天', 422)
    try:
        end_date = start_date + timedelta(days=days)
    except OverflowError:
        booking.fail('INVALID_RANGE', '日期范围超出支持范围', 422)
    lower = datetime.combine(start_date, time.min, ZONE)
    upper = datetime.combine(end_date, time.min, ZONE)
    display_query = query if include_cancelled else query.where(Appointment.status != 'cancelled')
    rows = list(s.scalars(display_query.where(Appointment.start < upper, Appointment.end > lower)
                          .order_by(Appointment.start, Appointment.id)))
    active_rows = [a for a in rows if a.status != 'cancelled']
    next_appt = s.scalar(query.where(Appointment.status != 'cancelled', Appointment.end > datetime.combine(today, time.min, ZONE))
                         .order_by(Appointment.start, Appointment.id).limit(1))
    staff = []
    beds = []
    if current.role == 'manager':
        staff = [{'id': p.id, 'name': p.name} for p in s.scalars(select(Person).where(
            Person.store == current.store, Person.role == 'staff').order_by(Person.name, Person.id))]
        beds = [{'id': b, 'name': b} for b in store.data.get('beds', [])]
    daily = []
    for i in range(days):
        day = start_date + timedelta(days=i)
        left = datetime.combine(day, time.min, ZONE)
        right = left + timedelta(days=1)
        active = [a for a in active_rows if a.start < right and a.end > left]
        daily.append({'date': day.isoformat(), 'appointments': len(active),
                      'serviceMinutes': sum(overlap_minutes(a, left, right) for a in active)})
    return {'fromDate': start_date.isoformat(), 'untilDate': end_date.isoformat(),
        'today': today.isoformat(), 'timezone': 'Asia/Shanghai', 'days': days,
        'role': current.role, 'canBook': current.role == 'customer' or current.role == 'manager' and current.can_book,
        'store': {'id': store.id, 'name': store.data['name'], 'opens': store.data['opens'], 'closes': store.data['closes']},
        'staff': staff, 'beds': beds, 'appointments': [item(a, current.role) for a in rows],
        'summary': {'appointments': len(active_rows), 'customers': len({a.customer for a in active_rows}),
                    'serviceMinutes': sum(overlap_minutes(a, lower, upper) for a in active_rows)},
        'cancelledAppointments': len(rows)-len(active_rows),
        'daily': daily, 'nextAppointmentDate': max(today, next_appt.start.astimezone(ZONE).date()).isoformat() if next_appt else None}


def detail(s, actor, aid):
    current, _, query = scoped(s, actor)
    appointment = s.scalar(query.where(Appointment.id == aid))
    if not appointment:
        booking.fail('NOT_FOUND', '预约不存在或无权查看', 404)
    from app.services.appointment_changes import describe
    return {**item(appointment, current.role), **describe(s, current, appointment)}
