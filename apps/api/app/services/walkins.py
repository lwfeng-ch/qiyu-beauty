"""Store-scoped walk-ins. Only the existing booking confirmation can reserve resources."""
from datetime import timedelta

from sqlalchemy import select

from app.db.models import Appointment, Person, Service
from app.db.operations import OperationRecord
from app.services import booking, customer_profile, schedule, visit_desk
from app.services.journey import audit, same_store

QUEUE = 'walkin.queue'
REMINDER = 'walkin.reminder'
WINDOW = timedelta(hours=24)


def _today(store, now):
    midnight = now.astimezone(schedule.ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    return select(OperationRecord).where(
        OperationRecord.store == store, OperationRecord.kind == QUEUE,
        OperationRecord.status == 'waiting', OperationRecord.created_at >= midnight,
        OperationRecord.created_at < midnight + timedelta(days=1))


def _item(row):
    return {'id': row.id, 'status': row.status, 'version': row.version,
            'customer': row.subject, 'customerName': row.data['customerName'],
            'service': row.data['service'], 'serviceName': row.data['serviceName'],
            'note': row.data['note'], 'at': row.created_at.astimezone(schedule.ZONE).isoformat()}


def _reminders(s, store, now):
    upcoming = s.execute(select(Appointment, Person)
        .join(Person, Person.id == Appointment.customer)
        .where(Appointment.store == store, Person.store == store, Person.role == 'customer',
               Person.active.is_(True), Appointment.status == 'scheduled',
               Appointment.start > now, Appointment.start <= now + WINDOW)
        .order_by(Appointment.start, Appointment.id)).all()
    if not upcoming:
        return []
    # A reschedule keeps the appointment ID but supersedes the previous reminder.
    receipts = {(r.subject, r.data['appointmentVersion']): r.created_at.astimezone(schedule.ZONE).isoformat()
                for r in s.scalars(select(OperationRecord).where(
                    OperationRecord.store == store, OperationRecord.kind == REMINDER,
                    OperationRecord.subject.in_([a.id for a, _ in upcoming])))}
    return [{'id': a.id, 'version': a.revision, 'customerName': customer.name,
             'serviceName': a.data['serviceName'], 'staffName': a.data['staffName'],
             'start': a.start.astimezone(schedule.ZONE).isoformat(),
             'denied': customer_profile.prefs_view(customer)['denied'],
             'remindedAt': receipts.get((a.id, a.revision))} for a, customer in upcoming]


def overview(s, actor):
    booking.current_actor(s, actor)
    visit_desk.manager(s, actor)
    now = booking.now()
    customers = [{'id': pid, 'name': name} for pid, name in s.execute(
        select(Person.id, Person.name).where(Person.store == actor.store, Person.role == 'customer',
                                              Person.active.is_(True)).order_by(Person.name, Person.id))]
    services = [{'id': svc.id, 'name': svc.data['name']} for svc in s.scalars(
        select(Service).where(Service.store == actor.store).order_by(Service.id)) if svc.data.get('active')]
    rows = s.scalars(_today(actor.store, now).order_by(OperationRecord.created_at, OperationRecord.id))
    return {'day': now.astimezone(schedule.ZONE).date().isoformat(),
            'customers': customers, 'services': services, 'queue': [_item(row) for row in rows],
            'reminders': _reminders(s, actor.store, now)}


def register(s, actor, body):
    booking.lock_store(s, actor)
    visit_desk.manager(s, actor)
    now = booking.now()
    if body.day != now.astimezone(schedule.ZONE).date():
        booking.fail('NOT_TODAY', '门店日期已变更，请刷新后重新登记')
    previous = s.scalar(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == QUEUE,
        OperationRecord.actor == actor.id, OperationRecord.data['key'].as_string() == body.key))
    if previous:
        if (previous.subject != body.customer or previous.data['service'] != body.service
                or previous.data['note'] != body.note
                or previous.created_at.astimezone(schedule.ZONE).date() != body.day):
            booking.fail('KEY_REUSED', '登记内容已变化，请重新核对')
        return _item(previous)
    customer = booking.person(s, actor, body.customer, booking=True)
    service = same_store(s, actor, Service, body.service)
    if not customer.active or not service.data.get('active'):
        booking.fail('UNAVAILABLE', '请选择有效顾客及本店在售项目')
    if s.scalar(_today(actor.store, now).where(OperationRecord.subject == customer.id)):
        booking.fail('ALREADY_WAITING', '顾客已在今日队列中，请直接查档或取消原登记')
    row = OperationRecord(id='WQ-' + booking.uid(), store=actor.store, kind=QUEUE, actor=actor.id,
                          subject=customer.id, status='waiting', version=1, created_at=now, updated_at=now,
                          data={'customerName': customer.name, 'service': service.id,
                                'serviceName': service.data['name'], 'note': body.note, 'key': body.key})
    s.add(row)
    audit(s, actor, 'walkin.registered', queueId=row.id, customer=customer.id, service=service.id, version=1)
    return _item(row)


def _waiting(s, actor, queue_id, version, now):
    row = s.scalar(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == QUEUE,
        OperationRecord.id == queue_id).with_for_update())
    if not row:
        booking.fail('NOT_FOUND', '本店没有这条排队记录', 404)
    if (row.status != 'waiting' or row.version != version or row.created_at > now
            or row.created_at.astimezone(schedule.ZONE).date() != now.astimezone(schedule.ZONE).date()):
        booking.fail('STALE', '排队记录已变化或已过期，请刷新后核对')
    return row


def cancel(s, actor, queue_id, version):
    booking.lock_store(s, actor)
    visit_desk.manager(s, actor)
    now = booking.now()
    row = _waiting(s, actor, queue_id, version, now)
    row.status = 'cancelled'
    row.version += 1
    row.updated_at = now
    audit(s, actor, 'walkin.cancelled', queueId=row.id, version=row.version)
    return _item(row)


def booked(s, actor, appointment, queue_id):
    """Called inside booking.confirm after inserting the appointment under the store lock."""
    if queue_id is None:
        return
    visit_desk.manager(s, actor)
    now = booking.now()
    # Waiting entries are immutable. Booking and cancellation both close version 1.
    row = _waiting(s, actor, queue_id, 1, now)
    if (appointment.store != actor.store or appointment.actor != actor.id
            or appointment.customer != row.subject or appointment.data['service'] != row.data['service']):
        booking.fail('QUEUE_MISMATCH', '预约须与排队的门店、顾客和项目一致')
    if (appointment.status != 'scheduled' or appointment.start <= now
            or appointment.start.astimezone(schedule.ZONE).date() != now.astimezone(schedule.ZONE).date()):
        booking.fail('NOT_TODAY', '临时到店只能选择今天尚未开始的时段')
    row.status = 'booked'
    row.version += 1
    row.updated_at = now
    row.data = {**row.data, 'appointment': appointment.id}
    appointment.data = {**appointment.data, 'queueId': row.id}
    audit(s, actor, 'walkin.booked', queueId=row.id, appointment=appointment.id, version=row.version)


def reminded(s, actor, aid, version):
    booking.lock_store(s, actor)
    visit_desk.manager(s, actor)
    appointment = same_store(s, actor, Appointment, aid)
    now = booking.now()
    if (appointment.status != 'scheduled' or appointment.revision != version
            or not now < appointment.start <= now + WINDOW):
        booking.fail('STALE', '预约已更新或不在未来 24 小时内，请刷新后核对')
    customer = same_store(s, actor, Person, appointment.customer)
    if customer.role != 'customer' or not customer.active or customer_profile.prefs_view(customer)['denied']:
        booking.fail('CONTACT_DENIED', '顾客当前不接受联系，请勿提醒')
    record = s.scalar(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == REMINDER,
        OperationRecord.subject == aid, OperationRecord.data['appointmentVersion'].as_integer() == version))
    if not record:
        record = OperationRecord(id='WR-' + booking.uid(), store=actor.store, actor=actor.id, subject=aid,
                                 kind=REMINDER, status='recorded', created_at=now, updated_at=now,
                                 data={'appointmentVersion': version, 'start': appointment.start.isoformat()})
        s.add(record)
        audit(s, actor, 'walkin.reminded', appointment=aid, version=version, receipt=record.id)
    return {'id': record.id, 'remindedAt': record.created_at.astimezone(schedule.ZONE).isoformat()}
