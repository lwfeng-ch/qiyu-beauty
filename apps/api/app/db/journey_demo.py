"""Insert two historical visits in the fictional lakefront store, without charging a card."""
from datetime import datetime, time, timedelta

from sqlalchemy import select, text

from app.db import Session
from app.db.demo import DATASET, STORE, tagged
from app.db.models import Appointment, CareRecord, LedgerOrder, LedgerPayment, Person, Quote, Service, Store
from app.db.operations import OperationRecord
from app.services import booking, ledger, schedule, scheduling_rules

PAID_VISIT = 'HXJOURNEYEYE'
PENDING_VISIT = 'HXJOURNEYWATER'
CAMPAIGN = 'SRC-DEMO-HX-EYE'


def _sample(session, model, key, role=None):
    row = session.get(model, key)
    if (not row or row.store != STORE or row.data.get('sampleDataset') != DATASET
            or (role and row.role != role)):
        raise ValueError(f'虚构体验资料缺失或标识冲突：{key}')
    return row


def _bed(session, store, customer, staff, service, start, end):
    day = start.date().isoformat()
    # Historical days can predate the demo roster. Respect recorded shifts and removals.
    rostered = (day in staff.data.get('demoShiftDates', [])
                or any(x.get('date') == day for x in staff.data.get('shifts', [])))
    if (not staff.active or service.id not in staff.data.get('services', [])
            or scheduling_rules.skill_mismatch(staff, service) or scheduling_rules.on_leave(staff, day)
            or start.minute % store.data['step'] or end.date() != start.date()
            or start.strftime('%H:%M') < store.data['opens'] or end.strftime('%H:%M') > store.data['closes']
            or (rostered and not scheduling_rules.shift_covers(staff, day, start.strftime('%H:%M'), end.strftime('%H:%M')))):
        return None
    overlaps = list(session.scalars(select(Appointment).where(
        Appointment.store == STORE, Appointment.status != 'cancelled',
        Appointment.start < end, Appointment.end > start)))
    if any(a.staff == staff.id or a.customer == customer.id for a in overlaps):
        return None
    return next((b for b in store.data.get('beds', []) if all(a.bed != b for a in overlaps)), None)


def _paid_example(session, visit, manager):
    """A local display and its historical receipt. No publisher or payment provider is called."""
    launch = visit.start - timedelta(days=1)
    settled = visit.service_completed_at + timedelta(minutes=5)
    facts = visit.data
    order_id = ledger.derived_id('VISIT', STORE, visit.id)
    payment_id = 'PAY-' + visit.id
    if (session.get(OperationRecord, CAMPAIGN) or session.get(LedgerOrder, order_id)
            or session.get(LedgerPayment, payment_id)
            or session.scalar(select(LedgerPayment.id).where(
                LedgerPayment.store == STORE, LedgerPayment.voucher == payment_id))
            or session.scalar(select(OperationRecord.id).where(
                OperationRecord.store == STORE, OperationRecord.actor == manager.id,
                OperationRecord.kind == 'growth.campaign', OperationRecord.data['key'].as_string() == CAMPAIGN))):
        raise ValueError('虚构活动或收款标识冲突')
    session.add(OperationRecord(
        id=CAMPAIGN, store=STORE, kind='growth.campaign', actor=manager.id, subject=facts['service'],
        status='active', created_at=launch, updated_at=launch, data=tagged({
            'name': '眼周舒缓体验', 'channel': 'store', 'costFen': 3000, 'days': 30,
            'serviceName': facts['serviceName'], 'shop': 'hx', 'key': CAMPAIGN, 'versionLabel': '店内立牌·演示',
        })))
    common = {'store': STORE, 'amount_fen': facts['priceFen'], 'created_at': settled}
    session.add(LedgerOrder(
        id=order_id, customer=visit.customer, **common, data=tagged({
            'appointmentId': visit.id, 'appointmentVersion': visit.revision,
            'serviceId': facts['service'], 'serviceName': facts['serviceName'],
            'settlementMethod': 'cash', 'operator': manager.id, 'currentPriceFen': facts['priceFen'],
            'note': '虚构体验店历史收据',
        })))
    session.flush()
    session.add(LedgerPayment(
        id=payment_id, order_id=order_id, channel='cash', voucher=payment_id, **common,
        data=tagged({'operator': manager.id, 'note': '店内展示体验，模拟现金收款'})))


def _visit(session, store, manager, customer, *, key, staff_id, service_id, start, summary, aftercare):
    prior = session.get(Appointment, key)
    if prior:
        if (prior.store != STORE or prior.customer != customer.id or prior.data.get('sampleDataset') != DATASET
                or prior.data.get('journeySample') != key):
            raise ValueError(f'虚构预约标识冲突：{key}')
        # Never recreate a receipt, reopen a campaign or undo a later settlement.
        return 0
    staff = _sample(session, Person, staff_id, 'staff')
    service = _sample(session, Service, service_id)
    price = service.data.get('priceFen')
    if not service.data.get('active') or type(price) is not int or not 0 < price <= ledger.MAX_AMOUNT_FEN:
        return 0
    end = start + timedelta(minutes=service.data['minutes'])
    bed = _bed(session, store, customer, staff, service, start, end)
    if not bed:
        return 0
    quote_id, care_id = 'Q-' + key, 'CARE-' + key
    if (session.get(Quote, quote_id) or session.get(CareRecord, care_id)
            or session.scalar(select(LedgerOrder.id).where(
                LedgerOrder.store == STORE, LedgerOrder.data['appointmentId'].as_string() == key))):
        raise ValueError(f'虚构护理或订单标识冲突：{key}')
    paid = key == PAID_VISIT
    card = None if paid else booking.eligible_card(customer, service.id, booking.now().astimezone(schedule.ZONE).date())
    conditions = {'customer': customer.id, 'staff': staff.id, 'service': service.id,
                  'start': start.isoformat(), 'allowExistingCard': not paid}
    if paid:
        conditions['source'] = CAMPAIGN
    facts = tagged({
        'journeySample': key, 'customer': customer.id, 'customerName': customer.name,
        'staff': staff.id, 'staffName': staff.name, 'service': service.id, 'serviceName': service.data['name'],
        'bed': bed, 'start': start.isoformat(), 'end': end.isoformat(), 'minutes': service.data['minutes'],
        'priceFen': price, 'extraFen': 0 if card else price, 'plannedCard': card, 'conditions': conditions,
    })
    session.add(Quote(id=quote_id, store=STORE, actor=customer.id, customer=customer.id,
                      version=1, data=facts, expires=start))
    session.flush()
    visit = Appointment(
        id=key, quote=quote_id, store=STORE, actor=customer.id, customer=customer.id, staff=staff.id,
        bed=bed, start=start, end=end, status='completed', service_started_at=start, service_completed_at=end,
        data={**facts, 'version': 1, 'source': 'customer', 'campaignId': conditions.get('source')})
    session.add(visit)
    session.flush()
    session.add(CareRecord(
        id=care_id, store=STORE, actor=staff.id, appointment=key, created=end, revision=1,
        state='published', summary=summary, aftercare=aftercare, internal_notes='虚构体验记录'))
    if paid:
        _paid_example(session, visit, manager)
    return 1


def seed_journey_demo():
    today = booking.now().astimezone(schedule.ZONE).date()
    with Session.begin() as session:
        session.execute(text('SELECT pg_advisory_xact_lock(48201329)'))
        store = session.get(Store, STORE, with_for_update=True)
        if not store or store.tenant != 'DEMO_TENANT' or store.data.get('sampleDataset') != DATASET:
            raise ValueError('请先初始化栖屿虚构样板店')
        manager = _sample(session, Person, 'DEMO_M1', 'manager')
        customer = _sample(session, Person, 'DEMO_C1', 'customer')
        if not manager.active or not customer.active or store.data.get('status', 'active') != 'active':
            return 0
        added = _visit(
            session, store, manager, customer, key=PAID_VISIT, staff_id='DEMO_E2', service_id='DEMO_S2',
            start=datetime.combine(today - timedelta(days=6), time(18), schedule.ZONE),
            summary='完成眼周清洁、舒缓湿敷和保湿护理。', aftercare='下次到店可告诉我们偏好的湿敷温度。')
        added += _visit(
            session, store, manager, customer, key=PENDING_VISIT, staff_id='DEMO_E1', service_id='DEMO_S1',
            start=datetime.combine(today - timedelta(days=3), time(13, 30), schedule.ZONE),
            summary='完成面部清洁、补水面膜和保湿护理。', aftercare='本次选择了清爽质地，下次可按肤感调整。')
        return added


if __name__ == '__main__':
    print(f'栖屿体验店新增 {seed_journey_demo()} 次虚构到店记录，已有订单和次卡保持不变。')
