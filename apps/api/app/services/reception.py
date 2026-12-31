"""Staff triage, permission delegation and accountable handoffs. No external messages."""
from datetime import datetime, timedelta

from sqlalchemy import select

from app.db.models import Message, Person, Task
from app.services import booking, role_mapping, schedule
from app.services.journey import audit, same_store

REMIND_AFTER = timedelta(minutes=3)


def available_responders(s, actor):
    role_mapping.require_permission(s, actor, 'reception.view')
    rows = s.scalars(select(Person).where(Person.store == actor.store, Person.role == 'manager',
                                          Person.active.is_(True)).order_by(Person.name))
    return [{'id': p.id, 'name': p.name, 'canReply': role_mapping.has_permission(p, 'reception.reply', s),
             'roleCode': role_mapping.role_code(p)} for p in rows]


def set_reply(s, actor, pid, body):
    booking.lock_store(s, actor)
    owner = role_mapping.require_permission(s, actor, 'access.manage')
    target = same_store(s, actor, Person, pid)
    if (not owner.can_manage_access or owner.id == target.id or target.can_manage_access
            or target.role != 'manager' or role_mapping.role_code(target) != 'front_desk' or not target.active):
        booking.fail('FORBIDDEN', '授权管理员只能调整本店在岗前台的接待回复权', 403)
    if bool(target.data.get('receptionReply')) == body.enabled:
        return {'enabled': body.enabled}
    target.data = {**target.data, 'receptionReply': body.enabled}
    if not body.enabled:
        for t in s.scalars(select(Task).where(Task.store == actor.store, Task.human.is_(True))):
            if t.result.get('ownerId') == target.id:
                t.result = {**t.result, 'ownerId': None, 'ownerName': None,
                            'waitingSince': booking.now().isoformat()}
                t.status = '待人工'
    audit(s, owner, 'reception.delegated', target=target.id, enabled=body.enabled)
    return {'enabled': body.enabled}


def request(t):
    current = t.result if t.human else {}
    t.human = True
    t.status = '待人工'
    t.result = {**current, 'message': '已转人工接待，自动推荐已暂停。',
                'waitingSince': current.get('waitingSince') or booking.now().isoformat()}


def status(t):
    stamp = t.result.get('waitingSince')
    waiting = datetime.fromisoformat(stamp) if stamp else None
    return {'ownerId': t.result.get('ownerId'), 'ownerName': t.result.get('ownerName'),
            'overdue': bool(waiting and booking.now() >= waiting + REMIND_AFTER),
            'waitingSince': waiting.astimezone(schedule.ZONE).isoformat() if waiting else None}


def assign(s, actor, tid, body):
    booking.lock_store(s, actor)
    responder = role_mapping.require_permission(s, actor, 'reception.reply')
    thread = same_store(s, actor, Task, tid)
    if not thread.human:
        booking.fail('CLOSED', '该会话已结束')
    owner = thread.result.get('ownerId')
    if owner != body.expectedOwner:
        booking.fail('STALE', '接待人已变化，请刷新')
    if owner and owner != actor.id and not responder.can_manage_access:
        booking.fail('ASSIGNED', '请由当前接待人或授权管理员处理', 403)
    if body.action == 'close':
        if responder.id != owner and not responder.can_manage_access:
            booking.fail('FORBIDDEN','仅接待人或授权管理员可结案',403)
        if thread.version != body.version:
            booking.fail('STALE','顾客有新消息，请刷新后处理')
        if not body.note:
            booking.fail('NOTE_REQUIRED', '请填写结案结果', 422)
        thread.human = False
        thread.status = '已完成'
        thread.version += 1
        thread.result = {'message': '本次接待已结束，可开始新的咨询。', 'closedBy': responder.id}
        s.add(Message(id=booking.uid(), task=tid, actor=actor.id, client_id='closed-' + booking.uid(),
                      body='接待已结束。' + body.note, result={}))
    else:
        target = responder if body.action == 'claim' else same_store(s, actor, Person, body.target or '')
        if target.role != 'manager' or not target.active or not role_mapping.has_permission(target, 'reception.reply', s):
            booking.fail('REPLY_REQUIRED', '接收人需要有效的本店回复权限', 403)
        if body.action == 'transfer' and not owner and not responder.can_manage_access:
            booking.fail('CLAIM_FIRST', '请先认领再转派')
        thread.result = {**thread.result, 'ownerId': target.id, 'ownerName': target.name}
        thread.status='人工处理中'
    audit(s, actor, 'reception.' + body.action, task=tid, owner=thread.result.get('ownerId'), previous=owner)
    return status(thread)


def before_reply(s, actor, t):
    if t.result.get('ownerId') not in (None, actor.id):
        booking.fail('ASSIGNED', '当前会话已由其他同事接手，请先转派')
    t.result = {**t.result, 'ownerId': actor.id, 'ownerName': actor.name,
                'waitingSince': None, 'message': '店员已回复，您可以继续咨询。'}
    t.status = '人工处理中'
    audit(s, actor, 'reception.reply', task=t.id)

