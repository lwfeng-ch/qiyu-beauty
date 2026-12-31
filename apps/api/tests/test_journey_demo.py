from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import Session
from app.db.brief_demo import seed_brief_demo
from app.db.demo import STORE, seed_demo
from app.db.journey_demo import CAMPAIGN, PAID_VISIT, PENDING_VISIT, seed_journey_demo
from app.db.models import Appointment, LedgerOrder, LedgerPayment, Person, Store
from app.db.operations import OperationRecord
from app.db.people_demo import seed_people_demo
from app.services import booking
from conftest import auth, body, q


def test_journey_demo_connects_visits_care_settlements_and_campaign(client):
    seed_demo()
    seed_brief_demo()
    seed_people_demo()
    manager, customer, staff = [auth(client, actor) for actor in ('DEMO_M1', 'DEMO_C1', 'DEMO_E1')]
    benefits = client.get('/benefits/DEMO_C1', headers=customer).json()
    assert seed_journey_demo() == 2
    assert seed_journey_demo() == 0
    visits = client.get('/journey/mine', headers=customer).json()['items']
    assert [(row['id'], row['service']) for row in visits] == [
        (PENDING_VISIT, 'DEMO_S1'), (PAID_VISIT, 'DEMO_S2')]
    for visit in visits:
        records = client.get(f"/appointments/{visit['id']}/care-records", headers=customer).json()['records']
        assert len(records) == 1 and records[0]['state'] == 'published'
        assert records[0]['summary'] and records[0]['aftercare'] and 'internalNotes' not in records[0]
    assert client.get(f'/settlements/{PAID_VISIT}', headers=staff).status_code == 404
    pending = client.get(f'/settlements/{PENDING_VISIT}', headers=staff).json()
    assert pending['status'] == 'pending' and 'priceFen' not in pending
    pending = client.get(f'/settlements/{PENDING_VISIT}', headers=manager).json()
    assert pending['plannedCardId'] == 'DEMO_K1' and pending['cards'][0]['remaining'] == 3
    review = client.post(f'/settlements/{PENDING_VISIT}/review', headers=manager, json={
        'version': pending['version'], 'priceFen': pending['priceFen'], 'action': 'pass', 'cardId': 'DEMO_K1'})
    assert review.json()['usage']['after'] == 2
    repeat = q(client, customer, customer='DEMO_C1', service='DEMO_S1', staff='DEMO_E1',
               start='2027-03-02T09:00:00+08:00', originAppointment=PENDING_VISIT)
    assert repeat['extraFen'] == 0 and repeat['plannedCard']['id'] == 'DEMO_K1'
    assert client.get('/benefits/DEMO_C1', headers=customer).json() == benefits

    paid = client.get(f'/settlements/{PAID_VISIT}', headers=customer).json()
    assert paid['status'] == 'paid' and paid['method'] == 'cash' and paid['netFen'] == 29800
    assert paid['payments'][0]['amountFen'] == 29800 and 'voucher' not in paid['payments'][0]
    with Session() as session:
        visit = session.get(Appointment, PAID_VISIT)
        order = session.get(LedgerOrder, paid['orderId'])
        payment = session.get(LedgerPayment, paid['payments'][0]['id'])
        assert order.data['appointmentId'] == visit.id and payment.order_id == order.id
        assert visit.service_started_at < visit.service_completed_at <= order.created_at <= payment.created_at
        assert payment.created_at < booking.now() - timedelta(days=3)
    report = client.get('/journey/campaigns', headers=manager).json()
    assert report['shop'] == 'hx' and len(report['items']) == 1
    campaign = report['items'][0]
    assert campaign['id'] == CAMPAIGN and campaign['status'] == 'active'
    assert campaign['scheduled'] == campaign['arrived'] == campaign['new'] == 1
    assert campaign['netFen'] == 29800 and campaign['unmatched'] == 0
    assert not client.get('/journey/campaigns', headers=auth(client, 'DEMO_M3')).json()['items']
    brief = client.post('/business-brief', json={}, headers=manager).json()['totals']
    assert brief['netFen'] == 900000 and brief['deltaFen'] == -125000


def test_rerun_preserves_stopped_campaign_and_edited_card(client, monkeypatch):
    seed_demo()
    seed_journey_demo()
    manager = auth(client, 'DEMO_M1')
    stop = client.post(f'/journey/campaigns/{CAMPAIGN}/stop', headers=manager, json={'confirmed': True})
    assert stop.status_code == 200
    with Session.begin() as session:
        customer = session.get(Person, 'DEMO_C1')
        customer.data = {**customer.data, 'cards': []}
    later = booking.now() + timedelta(days=4)
    monkeypatch.setattr(booking, 'now', lambda: later)
    assert seed_journey_demo() == 0
    with Session() as session:
        assert session.get(OperationRecord, CAMPAIGN).status == 'stopped'
        assert session.get(Person, 'DEMO_C1').data['cards'] == []
        assert len(list(session.scalars(select(LedgerPayment).where(LedgerPayment.store == STORE)))) == 1


def test_conflicting_customer_visit_never_gets_a_sample_charge(client, monkeypatch):
    seed_demo()
    customer = auth(client, 'DEMO_C1')
    quote = q(client, customer, customer='DEMO_C1', service='DEMO_S2', staff='DEMO_E1',
              start='2027-03-01T18:00:00+08:00')
    existing = client.post('/appointments', headers=customer, json=body(client, customer, quote)).json()['id']
    later = booking.now() + timedelta(days=6)
    monkeypatch.setattr(booking, 'now', lambda: later)
    assert seed_journey_demo() == 1
    with Session() as session:
        assert session.get(Appointment, existing).status == 'scheduled'
        assert session.get(Appointment, PAID_VISIT) is None
        assert session.get(Appointment, PENDING_VISIT).status == 'completed'
        assert session.get(OperationRecord, CAMPAIGN) is None
        assert session.scalar(select(LedgerOrder.id).where(LedgerOrder.store == STORE)) is None


def test_journey_demo_rejects_wrong_tenant_and_rolls_back_on_prior_bill():
    with pytest.raises(ValueError, match='样板店'):
        seed_journey_demo()
    seed_demo()
    with Session.begin() as session:
        session.add(LedgerOrder(id='existing', store=STORE, customer='DEMO_C1', amount_fen=100,
                                data={'appointmentId': PENDING_VISIT}))
    with pytest.raises(ValueError, match='标识冲突'):
        seed_journey_demo()
    with Session.begin() as session:
        assert session.get(LedgerOrder, 'existing').amount_fen == 100
        assert session.get(Appointment, PAID_VISIT) is None
        assert session.get(OperationRecord, CAMPAIGN) is None
        session.get(Store, STORE).tenant = 'OTHER'
    with pytest.raises(ValueError, match='样板店'):
        seed_journey_demo()
