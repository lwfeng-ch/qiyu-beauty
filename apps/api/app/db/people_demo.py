"""Add fictional customers and their first-day scenarios to the isolated demo store."""
from datetime import datetime, time, timedelta

from sqlalchemy import select, text

from app.db import Session
from app.db.demo import DATASET, STORE, tagged
from app.db.models import Appointment, Message, Person, Quote, Service, Store, Task
from app.services import booking, retention, schedule, waitlist

# Stable identities keep edits, cancellations and contact choices intact on restart.
CUSTOMERS = (
    ('DEMO_P01', '陆小满', None, 0, '首次咨询，预算 300 元，希望 40 分钟内完成。'),
    ('DEMO_P02', '夏青禾', 12, 68000, '常在下班后来店，优先安排眼周护理。'),
    ('DEMO_P03', '方语桐', 48, 29800, '工作日午后方便，愿意了解可约时段。'),
    ('DEMO_P04', '叶知遥', 66, 30000, '希望由熟悉的店员协助安排下次护理。'),
    ('DEMO_P05', '许晚晴', 106, 0, '已拒绝联系，不安排回访或推广。'),
)


def _sample(session, model, key, role=None):
    row = session.get(model, key)
    if (not row or row.store != STORE or row.data.get('sampleDataset') != DATASET
            or (role and row.role != role)):
        raise ValueError(f'虚构样板资料缺失或标识冲突：{key}')
    return row


def _visit(session, store, manager, customer, staff, service, day):
    """Past service only, with no ledger entry, deduction or future reservation."""
    start = datetime.combine(day, time(13), schedule.ZONE)
    end = start + timedelta(minutes=service.data['minutes'])
    if (not store.data.get('beds') or start.strftime('%H:%M') < store.data['opens']
            or end.date() != day or end.strftime('%H:%M') > store.data['closes']):
        return
    overlaps = list(session.scalars(select(Appointment).where(
        Appointment.store == STORE, Appointment.status != 'cancelled',
        Appointment.start < end, Appointment.end > start)))
    bed = next((b for b in store.data['beds'] if all(row.bed != b for row in overlaps)), None)
    if not bed or any(row.staff == staff.id for row in overlaps):
        return
    facts = tagged({
        'customer': customer.id, 'customerName': customer.name,
        'staff': staff.id, 'staffName': staff.name, 'service': service.id,
        'serviceName': service.data['name'], 'minutes': service.data['minutes'],
        'priceFen': service.data['priceFen'], 'extraFen': service.data['priceFen'],
        'plannedCard': None, 'source': 'manager', 'version': 1, 'conditions': {},
    })
    quote_id = f'{customer.id}_QUOTE'
    session.add(Quote(id=quote_id, actor=manager.id, store=STORE, customer=customer.id,
                      task=None, version=1, data=facts, expires=start))
    session.flush()
    session.add(Appointment(
        id=f'{customer.id}_VISIT', quote=quote_id, store=STORE, actor=manager.id,
        customer=customer.id, staff=staff.id, bed=bed, start=start, end=end,
        status='completed', service_started_at=start, service_completed_at=end, data=facts))


def _handoff(session, customer):
    task_id = f'{customer.id}_ASK'
    session.add(Task(
        id=task_id, store=STORE, actor=customer.id, version=1, status='待人工',
        conditions={'customer': customer.id}, human=True,
        result={'message': '首次到店，想先了解眼周护理的流程与单次价格。'}))
    session.flush()
    session.add(Message(
        id=f'{task_id}_MSG', task=task_id, client_id=task_id, actor=customer.id,
        body='你好，我是陆小满，第一次来，只有 40 分钟，预算 300 元。'
             '想请店员介绍眼周护理的步骤，可以按次付费吗？', result={}))


def seed_people_demo():
    now = booking.now().astimezone(schedule.ZONE)
    today = now.date()
    tomorrow = (today + timedelta(days=1)).isoformat()
    added = 0
    with Session.begin() as session:
        session.execute(text('SELECT pg_advisory_xact_lock(48201329)'))
        store = session.get(Store, STORE, with_for_update=True)
        if not store or store.tenant != 'DEMO_TENANT' or store.data.get('sampleDataset') != DATASET:
            raise ValueError('请先初始化栖屿虚构样板店')
        manager = _sample(session, Person, 'DEMO_M1', 'manager')
        staff = _sample(session, Person, 'DEMO_E2', 'staff')
        service = _sample(session, Service, 'DEMO_S2')
        if (not manager.active or not staff.active or not service.data.get('active')
                or service.id not in staff.data.get('services', [])):
            return 0
        for key, name, days, balance, note in CUSTOMERS:
            if session.get(Person, key):
                _sample(session, Person, key, 'customer')
                continue
            prefs = {'allowMarketing': key in ('DEMO_P03', 'DEMO_P04'),
                     'denied': key == 'DEMO_P05', 'note': note}
            if prefs['denied']:
                prefs['deniedAt'] = now.isoformat()
            cards = []
            if key == 'DEMO_P02':
                cards.append({'id': f'{key}_CARD', 'serviceId': service.id, 'remaining': 2,
                              'validThrough': (today + timedelta(days=150)).isoformat()})
            customer = Person(
                id=key, store=STORE, name=name, role='customer',
                data=tagged({'balanceFen': balance, 'cards': cards, 'contactPrefs': prefs}))
            session.add(customer)
            session.flush()
            added += 1
            if days is not None:
                _visit(session, store, manager, customer, staff, service, today - timedelta(days=days))
            if key == 'DEMO_P01':
                _handoff(session, customer)
            elif key in ('DEMO_P02', 'DEMO_P03'):
                waitlist.create(session, manager, {
                    'customer': key, 'serviceId': service.id, 'wantDate': tomorrow,
                    'startTime': '15:00' if key == 'DEMO_P03' else None,
                    'note': note, 'requestKey': f'{key}_WAIT',
                })
            elif key == 'DEMO_P04':
                retention.create_followup(session, manager, {
                    'customer': key, 'kind': 'recall', 'dueDate': today.isoformat(),
                    'summary': '店长核对联系许可后，了解叶知遥近期的到店安排。',
                    'note': '虚构回访草稿，仅供站内演示。', 'requestKey': f'{key}_FOLLOW',
                })
    return added


if __name__ == '__main__':
    print(f'栖屿体验店新增 {seed_people_demo()} 位虚构顾客，已有资料保持不变。')
