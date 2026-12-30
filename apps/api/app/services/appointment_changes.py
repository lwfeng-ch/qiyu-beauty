"""Server-owned review and commit for appointment lifecycle operations."""
from datetime import datetime, timedelta
from sqlalchemy import select
from app.db.models import Appointment, AppointmentChange, Event, Person
from app.services import booking, schedule

LABELS = {'reschedule': '改期', 'cancel': '取消预约', 'arrive': '登记到店', 'start': '开始服务', 'finish': '完成服务'}


def load(s, actor, aid):
    current, _, query = schedule.scoped(s, actor)
    row = s.scalar(query.where(Appointment.id == aid).with_for_update())
    if not row:
        booking.fail('NOT_FOUND', '预约不存在或无权操作', 404)
    return current, row


def has_permission(actor, row, kind):
    manager = actor.role == 'manager' and actor.can_book
    if kind in ('arrive', 'start', 'finish'):
        return manager or actor.role == 'staff' and actor.id == row.staff
    return manager or actor.role == 'customer' and actor.id == row.customer


def transition_allowed(row, kind):
    now = booking.now().astimezone(schedule.ZONE)
    if kind == 'finish':
        return row.status == 'in_service' and row.service_started_at is not None and row.service_started_at <= now
    expected = 'arrived' if kind == 'start' else 'scheduled'
    if row.status != expected:
        return False
    return row.start.astimezone(schedule.ZONE).date() == now.date() if kind in ('arrive', 'start') else row.start > now


def guard(actor, row, kind, transition=True):
    if not has_permission(actor, row, kind):
        booking.fail('FORBIDDEN', '当前身份没有此预约操作权限', 403)
    if transition and not transition_allowed(row, kind):
        booking.fail('INVALID_STATE', '预约状态或时间已变化，当前不能执行此操作')


def describe(s, actor, row):
    actions = [kind for kind in LABELS if has_permission(actor, row, kind) and transition_allowed(row, kind)]
    staff = []
    if 'reschedule' in actions:
        staff = [{'id': p.id, 'name': p.name} for p in s.scalars(select(Person).where(
            Person.store == actor.store, Person.role == 'staff', Person.active.is_(True)).order_by(Person.name))
                 if row.data.get('service') in p.data.get('services', [])]
    return {'actions': actions, 'rescheduleStaff': staff}


def record(row):
    return {**schedule.item(row, 'manager'), 'priceFen': row.data.get('priceFen'),
            'usesCard': bool(row.data.get('plannedCard'))}


def visible(data, role):
    keys = {'id','customer','customerName','staff','staffName','serviceName','start','end',
            'minutes','status','appointmentVersion','serviceStartedAt','serviceCompletedAt'}
    if role in ('manager','staff'):
        keys.add('bed')
    if role in ('manager','customer'):
        keys.update(('extraFen','priceFen','usesCard'))
    if role == 'manager':
        keys.update(('actor','source','version'))
    return {key: value for key, value in data.items() if key in keys}


def proposal_view(change, role):
    notices = {'reschedule': '预约不扣款、不扣次。改期沿用原项目、预算和用卡选择；原绝对离店时间不沿用，请核对新结束时间。',
               'cancel': '取消后释放时段，保留原预约号和变更记录。预约不扣款、不扣次。',
               'arrive': '本次仅登记已到店，不代表服务完成或收款，不扣款、不扣次。',
               'start': '确认后以服务器当前时间记录服务开始，不扣款、不扣次。',
               'finish': '确认后发布已保存的服务摘要和护理提醒；内部备注仅门店可见，不扣款、不扣次。'}
    return {'id': change.id, 'kind': change.kind, 'title': LABELS[change.kind],
            'expires': change.expires.isoformat(), 'reason': change.data['reason'],
            'before': visible(change.data['before'], role), 'after': visible(change.data['after'], role),
            'notice': notices[change.kind],
            **({'care': {k:v for k,v in change.data['care'].items() if k in ('revision','summary','aftercare')}} if change.kind == 'finish' else {})}


def propose(s, actor, aid, body):
    booking.lock_store(s, actor)
    current, row = load(s, actor, aid)
    guard(current, row, body.kind)
    if row.revision != body.version:
        booking.fail('STALE', '预约已更新，请重新打开详情')
    before = record(row)
    after = dict(before)
    facts = None
    care = None
    if body.kind != 'finish' and body.careVersion is not None:
        booking.fail('INVALID_CHANGE', '该操作不接受护理记录版本', 422)
    if body.kind == 'reschedule':
        if body.start is None or body.staff is None:
            booking.fail('INVALID_CHANGE', '改期需选择时间和美容师', 422)
        if body.start == row.start and body.staff == row.staff:
            booking.fail('INVALID_CHANGE', '请修改时间或美容师', 422)
        original = row.data.get('conditions', {})
        conditions = {'customer': row.customer, 'service': row.data['service'], 'staff': body.staff,
                      'start': body.start.isoformat(), 'allowExistingCard': original.get('allowExistingCard', True)}
        if original.get('budgetFen') is not None:
            conditions['budgetFen'] = original['budgetFen']
        facts = booking.snapshot(s, current, conditions, exclude_appointment=row.id)
        for key in ('customerName','staff','staffName','serviceName','start','end','minutes','bed','extraFen','priceFen'):
            after[key] = facts[key]
        after['usesCard'] = bool(facts['plannedCard'])
    else:
        if body.start is not None or body.staff is not None:
            booking.fail('INVALID_CHANGE', '该操作不接受改期字段', 422)
        after['status'] = {'cancel':'已取消','arrive':'已到店','start':'服务中','finish':'已完成'}[body.kind]
        if body.kind == 'finish':
            from app.services import care_records
            care = care_records.snapshot(s, row, body.careVersion)
    after['appointmentVersion'] = row.revision + 1
    change = AppointmentChange(id=booking.uid(), store=current.store, appointment=row.id,
        actor=current.id, kind=body.kind, expected_revision=row.revision,
        data={'before': before, 'beforeData': row.data, 'after': after, 'facts': facts, 'reason': body.reason, 'care': care},
        expires=booking.now()+timedelta(minutes=10))
    s.add(change);s.flush()
    return proposal_view(change, current.role)


def result_view(result, role):
    return {**result, 'appointment': visible(result['appointment'], role)}


def confirm(s, actor, change_id, key, inject_failure=False):
    booking.lock_store(s, actor)
    change = s.get(AppointmentChange, change_id)
    if not change or change.store != actor.store or change.actor != actor.id:
        booking.fail('NOT_FOUND', '核对单不存在或不属于当前身份', 404)
    current, row = load(s, actor, change.appointment)
    guard(current, row, change.kind, transition=False)
    old = s.scalar(select(AppointmentChange).where(AppointmentChange.store == current.store,
        AppointmentChange.actor == current.id, AppointmentChange.request_key == key))
    if old and old.id != change.id:
        booking.fail('KEY_REUSED', '请求标识已用于另一张核对单')
    # A completed review survives timeout/restart and is read, never applied again.
    if change.result is not None:
        return result_view(change.result, current.role)
    if change.expires <= booking.now():
        booking.fail('EXPIRED', '核对单已过期，请重新核对')
    if row.revision != change.expected_revision or record(row) != change.data['before'] or row.data != change.data['beforeData']:
        booking.fail('STALE', '预约已更新，请重新核对')
    guard(current, row, change.kind)
    before = record(row)
    if change.kind == 'reschedule':
        facts = booking.snapshot(s, current, change.data['facts']['conditions'], exclude_appointment=row.id)
        if facts != change.data['facts']:
            booking.fail('FACT_CHANGED', '价格、权益或资源已变化，请重新核对')
        row.staff = facts['staff'];row.bed = facts['bed']
        row.start = datetime.fromisoformat(facts['start']);row.end = datetime.fromisoformat(facts['end'])
        row.data = {**row.data, **facts}
    else:
        row.status = {'cancel':'cancelled','arrive':'arrived','start':'in_service','finish':'completed'}[change.kind]
        if change.kind == 'start':
            row.service_started_at = booking.now()
        elif change.kind == 'finish':
            from app.services import care_records
            row.service_completed_at = booking.now()
            care_records.publish(s, row, current, change.data['care'])
    row.revision += 1
    s.flush()
    if inject_failure:
        raise RuntimeError('injected lifecycle failure')
    result = {'changeId': change.id, 'appointment': record(row), 'message': LABELS[change.kind]+'已完成'}
    change.result = result;change.request_key = key
    s.add(Event(id=booking.uid(), actor=current.id, kind='appointment.'+change.kind,
                data={'appointment':row.id,'customer':row.customer,'change':change.id,
                      'before':before,'after':record(row),'reason':change.data['reason']}))
    s.flush()
    return result_view(result, current.role)
