"""Isolated, repeatable synthetic store. Existing values are never reset."""
import argparse
from datetime import date, datetime, time, timedelta
from sqlalchemy import select, text
from app.db import Session
from app.db.models import Store, Person, Service, Quote, Appointment, Task, Message
from app.db.publishing import PublishGrant, PublishScope
from app.services import booking, schedule
from app.services.role_mapping import seed_defaults as seed_role_mappings

STORE = 'DEMO_HX'
DATASET = 'workbench-v1'


def tagged(data):
    return {**data, 'sampleDataset': DATASET}


def ensure(s, model, key, **values):
    row = s.get(model, key)
    if row:
        if row.data.get('sampleDataset') != DATASET:
            raise ValueError(f'Reserved demo ID collision: {model.__name__}')
        if model != Store and row.store != STORE:
            raise ValueError('Reserved demo store collision')
        if model == Person and row.role != values['role']:
            raise ValueError('Reserved demo role collision')
        return row
    row = model(id=key, **values)
    s.add(row)
    s.flush()
    return row


def seed_demo(first_day: date | None = None):
    first_day = first_day or booking.now().astimezone(schedule.ZONE).date()
    # Validate the complete range before any writes.
    dates = [first_day + timedelta(days=i) for i in range(7)]
    inserted = 0
    skipped = 0
    with Session.begin() as s:
        s.execute(text('SELECT pg_advisory_xact_lock(48201329)'))
        seed_role_mappings(s)
        store = ensure(s, Store, STORE, tenant='DEMO_TENANT', data=tagged({
            'name': '栖屿·湖滨体验店', 'opens': '09:00', 'closes': '21:00', 'step': 30,
            'beds': ['体验床1', '体验床2', '体验床3']}))
        manager = ensure(s, Person, 'DEMO_M1', store=STORE, name='林店长', role='manager', can_book=True, can_manage_access=True, data=tagged({}))
        readonly = ensure(s, Person, 'DEMO_M2', store=STORE, name='只读同事', role='manager', can_book=False, can_manage_access=False, data=tagged({}))
        # 归位既有演示身份的只读映射（幂等；ensure 对既有行不覆盖 role_code）
        if readonly.role_code != 'readonly':
            readonly.role_code = 'readonly'
        front_desk = ensure(s, Person, 'DEMO_F1', store=STORE, name='周前台', role='manager', can_book=False,
                            can_manage_access=False, role_code='front_desk', data=tagged({}))
        if front_desk.role_code != 'front_desk':
            front_desk.role_code = 'front_desk'
        for i, (name, price, minutes) in enumerate([
            ('水光沁润补水护理', 39800, 60), ('眼周舒缓护理', 29800, 30), ('面部舒润修护', 45800, 60)], 1):
            ensure(s, Service, f'DEMO_S{i}', store=STORE, data=tagged({'name': name, 'priceFen': price, 'minutes': minutes, 'active': True}))
        for i, name in enumerate(['林知夏', '陈曼婷', '沈语安'], 1):
            ensure(s, Person, f'DEMO_C{i}', store=STORE, name=name, role='customer', can_book=False, data=tagged({
                'balanceFen': 128000 if i == 1 else 60000, 'cards': [{'id': f'DEMO_K{i}', 'serviceId': 'DEMO_S1',
                'remaining': 3, 'validThrough': (first_day + timedelta(days=365)).isoformat()}]}))
        for i, name in enumerate(['苏棠', '许静', '林悦'], 1):
            employee = ensure(s, Person, f'DEMO_E{i}', store=STORE, name=name, role='staff', can_book=False,
                              data=tagged({'services': ['DEMO_S1', 'DEMO_S2', 'DEMO_S3'], 'shifts': [], 'demoShiftDates': []}))
            shifts = list(employee.data.get('shifts', []))
            seeded_dates = list(employee.data.get('demoShiftDates', []))
            for day in dates:
                if day.isoformat() not in seeded_dates:
                    if not any(x.get('date') == day.isoformat() for x in shifts):
                        shifts.append({'date': day.isoformat(), 'start': '09:00', 'end': '21:00'})
                    seeded_dates.append(day.isoformat())
            if shifts != employee.data.get('shifts', []) or seeded_dates != employee.data.get('demoShiftDates', []):
                employee.data = {**employee.data, 'shifts': shifts, 'demoShiftDates': seeded_dates}
        if not s.get(PublishScope, STORE):
            s.add(PublishScope(store=STORE))
        if not s.get(PublishGrant, (STORE, manager.id)):
            s.add(PublishGrant(store=STORE, actor=manager.id, allowed=True))
        s.flush()
        s.scalar(select(Store).where(Store.id == STORE).with_for_update())
        for day in dates:
            for index, hour in enumerate([10, 11.5, 14, 15.5, 17, 18.5], 1):
                key = f'HXDEMO{day:%Y%m%d}{index:02d}'
                existing = s.get(Appointment, key)
                if existing:
                    if existing.store != STORE or existing.data.get('sampleDataset') != DATASET:
                        raise ValueError('Reserved demo appointment collision')
                    continue
                number = (index - 1) % 3 + 1
                customer = s.get(Person, f'DEMO_C{number}')
                employee = s.get(Person, f'DEMO_E{number}')
                service = s.get(Service, f'DEMO_S{number}')
                start = datetime.combine(day, time(int(hour), 30 if hour % 1 else 0), schedule.ZONE)
                end = start + timedelta(minutes=service.data['minutes'])
                # Respect edited demo facts; do not fill through conflicts or cancelled shifts.
                shifts = employee.data.get('shifts', [])
                if (not service.data.get('active') or service.id not in employee.data.get('services', [])
                    or start.minute % store.data['step']
                    or end.date() != day or start.strftime('%H:%M') < store.data['opens'] or end.strftime('%H:%M') > store.data['closes']
                    or not any(x['date'] == day.isoformat() and x['start'] <= start.strftime('%H:%M') and x['end'] >= end.strftime('%H:%M') for x in shifts)):
                    skipped += 1
                    continue
                overlaps = list(s.scalars(select(Appointment).where(Appointment.store == STORE, Appointment.status != 'cancelled', Appointment.start < end, Appointment.end > start)))
                bed = next((b for b in store.data.get('beds', []) if all(a.bed != b for a in overlaps)), None)
                if not bed or any(a.customer == customer.id or a.staff == employee.id for a in overlaps):
                    skipped += 1
                    continue
                quote_id = f'DEMO_Q_{day:%Y%m%d}_{index}'
                if s.get(Quote, quote_id):
                    raise ValueError('Reserved demo quote collision')
                facts = tagged({'customer': customer.id, 'customerName': customer.name, 'staff': employee.id,
                    'staffName': employee.name, 'service': service.id, 'serviceName': service.data['name'],
                    'minutes': service.data['minutes'], 'priceFen': service.data['priceFen'], 'extraFen': service.data['priceFen'],
                    'plannedCard': None, 'source': 'manager', 'version': 1, 'conditions': {}})
                s.add(Quote(id=quote_id, actor=manager.id, store=STORE, customer=customer.id, task=None,
                            version=1, data=facts, expires=start))
                s.flush()
                s.add(Appointment(id=key, quote=quote_id, store=STORE, actor=manager.id, customer=customer.id,
                                  staff=employee.id, bed=bed, start=start, end=end, data=facts))
                s.flush()
                inserted += 1
        task = s.get(Task, 'DEMO_HUMAN')
        if task is None:
            s.add(Task(id='DEMO_HUMAN', store=STORE, actor='DEMO_C1', version=1, status='待人工',
                       conditions={}, human=True, result={'message': '模拟咨询已转人工，等待店长回复。'}))
            s.flush()
            s.add(Message(id='DEMO_HUMAN_MESSAGE', task='DEMO_HUMAN', client_id='demo-1', actor='DEMO_C1',
                          body='模拟咨询：这次护理想先和店长沟通，请帮我转人工。', result={}))
        elif task.store != STORE or task.actor != 'DEMO_C1':
            raise ValueError('Reserved demo task collision')
    return {'store': STORE, 'date': first_day.isoformat(), 'insertedAppointments': inserted, 'skippedConflicts': skipped,
            'accounts': ['DEMO_M1', 'DEMO_M2', 'DEMO_F1', 'DEMO_E1', 'DEMO_C1'], 'sampleData': True}


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser(description='补充独立的虚构体验门店，不覆盖已有数据')
    parser.add_argument('--date', type=date.fromisoformat)
    args = parser.parse_args()
    print(json.dumps(seed_demo(args.date), ensure_ascii=False))
