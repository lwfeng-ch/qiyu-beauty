"""Role-scoped task cards for the assistant home.

Cards are derived from business facts so refreshes stay idempotent. A dismissal is
stored as a small assistant task record and never changes the underlying booking,
ledger or customer fact.
"""
from datetime import datetime
from hashlib import sha256
import json

from sqlalchemy import select

from app.db.models import Appointment, Task
from app.db.operations import OperationRecord as Record
from app.services import booking, schedule

KIND = 'assistant.task'


def _id(store: str, actor: str, key: str) -> str:
    digest = sha256(json.dumps([store, actor, key], ensure_ascii=False).encode()).hexdigest()
    return 'AT' + digest[:30]


def _dismissed(s, actor):
    rows = s.scalars(select(Record).where(
        Record.store == actor.store, Record.actor == actor.id, Record.kind == KIND,
        Record.status.in_(('dismissed', 'completed')),
    ))
    return {row.subject for row in rows if row.subject}


def _card(store, actor, key, title, detail, *, priority='normal', target=None, prompt=None, source=None):
    return {'id': _id(store, actor.id, key), 'key': key, 'title': title, 'detail': detail,
            'priority': priority, 'status': 'open', 'target': target, 'prompt': prompt, 'source': source}


def _appointment_cards(s, actor):
    now = booking.now()
    key = Appointment.staff if actor.role == 'staff' else Appointment.customer
    rows = list(s.scalars(select(Appointment).where(
        Appointment.store == actor.store, key == actor.id,
        Appointment.status.in_(('scheduled', 'arrived', 'in_service')),
        Appointment.end >= now,
    ).order_by(Appointment.start).limit(4)))
    cards = []
    for row in rows:
        local = row.start.astimezone(schedule.ZONE).strftime('%m月%d日 %H:%M')
        if actor.role == 'staff':
            title = f'{local}　准备{row.data.get("serviceName", "本次服务")}'
            detail = f'顾客 {row.data.get("customerName", "顾客")} · {row.data.get("minutes", "")} 分钟。打开日程核对床位、步骤和到店状态。'
            prompt = '下一位顾客做什么？需要准备哪些东西？'
        else:
            title = f'{local}　{row.data.get("serviceName", "护理预约")}'
            detail = f'美容师 {row.data.get("staffName", "门店安排")}。打开预约详情核对价格、权益和变更。'
            prompt = '查看下一次护理的安排和注意事项'
        cards.append(_card(actor.store, actor, f'appointment:{row.id}', title, detail,
                           priority='high' if row.start <= now else 'normal', target='预约日历',
                           prompt=prompt, source='appointment'))
    return cards


def _manager_cards(s, actor):
    cards = []
    human = list(s.scalars(select(Task).where(
        Task.store == actor.store, Task.human.is_(True),
        Task.status.not_in(('已完成', '已取消', 'closed', 'cancelled')),
    ).order_by(Task.id).limit(3)))
    for row in human:
        customer = row.conditions.get('customerName') or row.result.get('customerName') or '顾客会话'
        cards.append(_card(actor.store, actor, f'handoff:{row.id}', f'人工会话待处理 · {customer}',
                           '顾客已经转人工，先查看上下文再回复或结案。', priority='high',
                           target='人工接待', prompt='打开待处理人工会话', source='handoff'))
    pending = list(s.scalars(select(Record).where(
        Record.store == actor.store, Record.actor == actor.id,
        Record.kind == 'assistant.action', Record.status == 'pending',
    ).order_by(Record.created_at.desc()).limit(3)))
    for row in pending:
        public = row.data.get('public') or {}
        cards.append(_card(actor.store, actor, f'action:{row.id}', public.get('title', '待确认助手动作'),
                           public.get('detail', '核对后再执行。'), priority='high',
                           target='栖屿助手', prompt='打开待确认助手动作', source='action'))
    return cards


def list_tasks(s, actor, limit=5):
    dismissed = _dismissed(s, actor)
    if actor.role == 'manager':
        cards = _manager_cards(s, actor)
    else:
        cards = _appointment_cards(s, actor)
        if actor.role == 'customer':
            cards.append(_card(actor.store, actor, 'customer:rebook', '想好下一次护理了吗？',
                               '从上次项目继续查档，先看可用时间和预计另付。', target='工作台',
                               prompt='按上次的护理再查一次，明天下午有空吗？', source='rebook'))
    cards = [card for card in cards if card['id'] not in dismissed]
    cards.sort(key=lambda item: (0 if item['priority'] == 'high' else 1, item['id']))
    return cards[:max(1, min(limit, 10))]


def dismiss(s, actor, task_id, status='dismissed'):
    cards = {row['id']: row for row in list_tasks(s, actor, limit=10)}
    card = cards.get(task_id)
    if not card:
        booking.fail('NOT_FOUND', '任务不存在或已经处理', 404)
    now = booking.now()
    existing = s.scalar(select(Record).where(
        Record.store == actor.store, Record.actor == actor.id,
        Record.kind == KIND, Record.subject == task_id,
    ).with_for_update())
    if existing:
        existing.status = status
        existing.updated_at = now
    else:
        s.add(Record(id=booking.uid(), store=actor.store, actor=actor.id, kind=KIND,
                     subject=task_id, status=status, data={'key': card['key'], 'title': card['title']},
                     created_at=now, updated_at=now))
    return {'message': '已处理助手任务', 'taskId': task_id, 'status': status}
