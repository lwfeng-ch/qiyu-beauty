"""Reviewed amendments append a publication; existing care records are immutable."""
from datetime import timedelta
from sqlalchemy import select
from app.db.models import CareRecord, CareCorrectionReview, Event
from app.services import booking, care_records


def authorized(s, actor, aid):
    current, appointment = care_records.scope(s, actor, aid, lock=True)
    if not care_records.can_write(current, appointment):
        booking.fail('FORBIDDEN', '当前身份不能更正本次护理记录', 403)
    if appointment.status != 'completed':
        booking.fail('INVALID_STATE', '仅已完成服务可追加更正记录')
    return current, appointment


def snapshot(record):
    return {'id': record.id, 'revision': record.revision, 'summary': record.summary,
            'aftercare': record.aftercare, 'internalNotes': record.internal_notes}


def propose(s, actor, aid, body):
    booking.lock_store(s, actor)
    current, appointment = authorized(s, actor, aid)
    record = care_records.latest(s, appointment)
    if not record or record.state != 'published':
        booking.fail('RECORD_REQUIRED', '本次服务尚无已发布记录', 422)
    if appointment.revision != body.appointmentVersion or record.revision != body.baseVersion:
        booking.fail('STALE_CARE_RECORD', '记录或预约已更新，请重新读取')
    after = {'summary':body.summary.strip(), 'aftercare':body.aftercare.strip(),
             'internalNotes':body.internalNotes.strip()}
    reason = body.reason.strip()
    if not after['summary'] or not reason:
        booking.fail('INVALID_CORRECTION', '服务摘要和更正原因不能为空', 422)
    if all(after[key] == snapshot(record)[key] for key in after):
        booking.fail('INVALID_CORRECTION', '请修改需要更正的内容', 422)
    review = CareCorrectionReview(id=booking.uid(), store=current.store, actor=current.id,
        appointment=aid, appointment_revision=appointment.revision,
        data={'before':snapshot(record),'after':after,'reason':reason}, expires=booking.now()+timedelta(minutes=10))
    s.add(review);s.flush()
    return {'id':review.id, 'before':care_records.visible(record,current.role),
            'after':after, 'reason':reason, 'expires':review.expires.isoformat()}


def confirm(s, actor, review_id, key, inject_failure=False):
    booking.lock_store(s, actor)
    review = s.get(CareCorrectionReview, review_id)
    if not review or review.store != actor.store or review.actor != actor.id:
        booking.fail('NOT_FOUND', '更正核对单不存在', 404)
    current, appointment = authorized(s, actor, review.appointment)
    old = s.scalar(select(CareCorrectionReview).where(CareCorrectionReview.store==current.store,
        CareCorrectionReview.actor==current.id,CareCorrectionReview.request_key==key))
    if old and old.id != review.id:
        booking.fail('KEY_REUSED', '请求标识已用于另一张更正核对单')
    if review.result is not None:
        return review.result
    if review.expires <= booking.now():
        booking.fail('EXPIRED', '更正核对单已过期')
    latest = care_records.latest(s, appointment)
    if (appointment.revision != review.appointment_revision or not latest or latest.state != 'published'
            or snapshot(latest) != review.data['before']):
        booking.fail('STALE_CARE_RECORD', '护理记录已变化，请重新核对')
    after = review.data['after']
    record = CareRecord(id=booking.uid(), store=current.store, appointment=appointment.id,
        revision=latest.revision+1, actor=current.id, created=booking.now(), state='published',
        summary=after['summary'], aftercare=after['aftercare'], internal_notes=after['internalNotes'],
        correction_reason=review.data['reason'], supersedes=latest.id, fingerprint='')
    s.add(record);s.flush()
    if inject_failure:
        raise RuntimeError('injected correction failure')
    result={'reviewId':review.id,'appointment':appointment.id,'record':care_records.visible(record,current.role)}
    review.result=result;review.request_key=key
    s.add(Event(id=booking.uid(), actor=current.id, kind='care.corrected',
        data={'appointment':appointment.id,'customer':appointment.customer,'record':record.id,
              'supersedes':latest.id,'reason':review.data['reason']}))
    s.flush()
    return result
