"""Versioned care records; customer responses expose published public fields only."""
import hashlib
import json
from sqlalchemy import select
from app.db.models import Appointment, CareRecord, Event
from app.services import booking, schedule


def scope(s, actor, aid, lock=False):
    current, _, query = schedule.scoped(s, actor)
    query = query.where(Appointment.id == aid)
    row = s.scalar(query.with_for_update() if lock else query)
    if row is None:
        booking.fail('NOT_FOUND', '预约不存在或无权查看', 404)
    return current, row


def can_write(actor, row):
    return (actor.role == 'manager' and actor.can_book
            or actor.role == 'staff' and actor.id == row.staff)


def latest(s, row):
    return s.scalar(select(CareRecord).where(CareRecord.store == row.store,
        CareRecord.appointment == row.id).order_by(CareRecord.revision.desc()).limit(1))


def visible(record, role):
    result = {'id': record.id, 'revision': record.revision, 'state': record.state,
              'summary': record.summary, 'aftercare': record.aftercare,
              'createdAt': record.created.astimezone(schedule.ZONE).isoformat()}
    if role in ('manager', 'staff'):
        result.update(internalNotes=record.internal_notes, author=record.actor, correctionReason=record.correction_reason, supersedes=record.supersedes)
    return result


def read(s, actor, aid):
    current, row = scope(s, actor, aid)
    query = select(CareRecord).where(CareRecord.store == row.store, CareRecord.appointment == row.id)
    if current.role == 'customer':
        records = [] if row.status != 'completed' else list(s.scalars(
            query.where(CareRecord.state == 'published').order_by(CareRecord.revision.desc())))
    else:
        records = list(s.scalars(query.order_by(CareRecord.revision.desc())))
    views = [visible(r, current.role) for r in records]
    if current.role == 'customer':
        # Public version numbers count publications, never private draft revisions.
        for index, view in enumerate(views):
            view['revision'] = len(views) - index
    return {'records': views,
            'latestVersion': views[0]['revision'] if views else 0,
            'canEdit': can_write(current, row) and row.status in ('arrived', 'in_service'),
            'canCorrect': can_write(current,row) and row.status=='completed' and any(r.state=='published' for r in records),
            'appointmentVersion': row.revision}


def save(s, actor, aid, body):
    booking.lock_store(s, actor)
    current, row = scope(s, actor, aid, lock=True)
    if not can_write(current, row):
        booking.fail('FORBIDDEN', '当前身份不能编辑本次护理记录', 403)
    payload = body.model_dump(exclude={'requestKey'})
    fingerprint = hashlib.sha256(json.dumps({'appointment': aid, **payload}, sort_keys=True).encode()).hexdigest()
    old = s.scalar(select(CareRecord).where(CareRecord.store == current.store,
        CareRecord.actor == current.id, CareRecord.request_key == body.requestKey))
    if old:
        if old.fingerprint != fingerprint:
            booking.fail('KEY_REUSED', '此请求标识已用于其他护理记录')
        return visible(old, current.role)
    if row.status not in ('arrived', 'in_service'):
        booking.fail('INVALID_STATE', '仅已到店或服务中的预约可以保存护理草稿')
    if row.revision != body.appointmentVersion:
        booking.fail('STALE', '预约状态已更新，请重新读取详情')
    prior = latest(s, row)
    if body.baseVersion != (prior.revision if prior else 0):
        booking.fail('STALE_CARE_RECORD', '护理记录已被更新，请重新读取后编辑')
    summary = body.summary.strip()
    if not summary:
        booking.fail('RECORD_REQUIRED', '请填写本次服务摘要', 422)
    record = CareRecord(id=booking.uid(), store=row.store, appointment=row.id,
        revision=body.baseVersion+1, actor=current.id, created=booking.now(), state='draft',
        summary=summary, aftercare=body.aftercare.strip(), internal_notes=body.internalNotes.strip(),
        request_key=body.requestKey, fingerprint=fingerprint)
    s.add(record);s.flush()
    s.add(Event(id=booking.uid(), actor=current.id, kind='care.saved',
                data={'appointment':row.id,'customer':row.customer,'record':record.id,'revision':record.revision}))
    return visible(record, current.role)


def snapshot(s, row, revision):
    record = latest(s, row)
    if not record or record.state != 'draft':
        booking.fail('RECORD_REQUIRED', '请先保存护理记录草稿', 422)
    if revision != record.revision:
        booking.fail('STALE_CARE_RECORD', '护理草稿版本已变化，请重新核对')
    if not record.summary.strip():
        booking.fail('RECORD_REQUIRED', '护理记录缺少服务摘要', 422)
    return {'id':record.id,'revision':record.revision,'summary':record.summary,
            'aftercare':record.aftercare,'internalNotes':record.internal_notes}


def publish(s, row, actor, expected):
    actual = snapshot(s, row, expected['revision'])
    if actual != expected:
        booking.fail('STALE_CARE_RECORD', '护理记录内容已变化，请重新核对')
    published = CareRecord(id=booking.uid(), store=row.store, appointment=row.id,
        revision=actual['revision']+1, actor=actor.id, created=booking.now(), state='published',
        summary=actual['summary'], aftercare=actual['aftercare'], internal_notes=actual['internalNotes'],
        fingerprint='')
    s.add(published);s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='care.published',
                data={'appointment':row.id,'customer':row.customer,'record':published.id,'revision':published.revision}))

