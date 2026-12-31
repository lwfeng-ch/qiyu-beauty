"""Resolve missed visits and late arrivals under a versioned, auditable store lock."""
from sqlalchemy import select
from app.db.models import Appointment, CareRecord
from app.services import booking, schedule, role_mapping
from app.services.journey import audit, same_store


def manager(s, actor):
    p = role_mapping.require_permission(s, actor, 'appointment.view')
    if p.role != 'manager' or not p.can_book or role_mapping.role_code(p) != 'store_manager':
        booking.fail('FORBIDDEN', '需要有服务处理权的店长', 403)


def queue(s, actor):
    manager(s, actor)
    now = booking.now()
    rows = s.scalars(select(Appointment).where(
        Appointment.store == actor.store, Appointment.status == 'scheduled',
        Appointment.start <= now).order_by(Appointment.start.desc()).limit(200))
    return [{**schedule.item(a, 'manager'), 'today': a.start.astimezone(schedule.ZONE).date() == now.astimezone(schedule.ZONE).date(),
             'ended': a.end <= now} for a in rows]


def resolve(s, actor, aid, body):
    booking.lock_store(s, actor)
    manager(s, actor)
    row = same_store(s, actor, Appointment, aid)
    now = booking.now()
    if row.status != 'scheduled' or row.revision != body.version or now < row.start:
        booking.fail('STALE', '预约状态或时间已变化，请重新核对')
    if body.action == 'absent':
        if now < row.end:
            booking.fail('NOT_ENDED', '预约原时段结束后才能登记未到')
        row.status = 'cancelled'
    elif body.action == 'late':
        if row.start.astimezone(schedule.ZONE).date() != now.astimezone(schedule.ZONE).date():
            booking.fail('NOT_TODAY', '跨日请使用补录或重新预约')
        if now >= row.end:
            booking.fail('NOT_AVAILABLE', '原时段已结束，请重新查档')
        row.status = 'arrived'
    else:
        if (now < row.end or not body.summary or not body.actualStart or not body.actualEnd
                or not row.start <= body.actualStart < body.actualEnd <= row.end):
            booking.fail('INVALID_RECEIPT', '补录需提供原预约时段内的实际起止时间及服务摘要', 422)
        if s.scalar(select(CareRecord.id).where(CareRecord.appointment == aid)):
            booking.fail('CARE_EXISTS', '已有护理记录，请检查历史')
        row.status = 'completed'
        row.service_started_at, row.service_completed_at = body.actualStart, body.actualEnd
        s.add(CareRecord(id=booking.uid(), store=actor.store, appointment=aid, actor=actor.id,
                         revision=1, state='published', summary=body.summary, aftercare=body.aftercare,
                         internal_notes='', created=now, fingerprint=''))
    row.data = {**row.data, 'exceptionKind': body.action}
    row.revision += 1
    audit(s, actor, 'appointment.exception', appointment=row.id, action=body.action,
          reason=body.reason, revision=row.revision)
    s.flush()
    return schedule.item(row, 'manager')

