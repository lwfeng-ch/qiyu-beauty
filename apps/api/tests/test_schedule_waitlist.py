from datetime import datetime, timedelta
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Appointment, AppointmentWaitlist, Event, Person, Quote, Service
from conftest import auth

START = '2027-03-05T18:30:00+08:00'


def quote_post(client, h, **extra):
    return client.post('/quotes', headers=h,
                       json={'customer': 'C1', 'service': '1', 'staff': 'E1', 'start': START, **extra})


def test_schedule_skill_leave_rules(client):
    m = auth(client, 'M1')
    assert quote_post(client, m).status_code == 200
    with Session.begin() as s:
        svc = s.get(Service, '1')
        svc.data = {**svc.data, 'skillTags': ['hydra']}
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'skills': ['eye']}
    r = quote_post(client, m)
    assert r.status_code == 409, r.text
    assert r.json()['detail']['code'] == 'UNAVAILABLE' and '技能' in r.json()['detail']['message']
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'skills': ['hydra', 'eye']}
    assert quote_post(client, m).status_code == 200
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'leaveDates': ['2027-03-05']}
    r2 = quote_post(client, m)
    assert r2.status_code == 409, r2.text
    assert '休假' in r2.json()['detail']['message']
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'leaveDates': []}
    r3 = quote_post(client, m, start='2027-03-05T10:30:00+08:00')
    assert r3.status_code == 409, r3.text
    assert '不在班' in r3.json()['detail']['message']
    assert quote_post(client, m).status_code == 200


def test_waitlist_create_idempotent_list_cancel_and_permissions(client):
    m = auth(client, 'M1')
    payload = {'customer': 'C1', 'serviceId': '1', 'staffId': 'E1', 'wantDate': '2027-03-06',
               'startTime': '14:00', 'note': '下午候补', 'requestKey': 'wl-p2b-1'}
    r = client.post('/waitlist', headers=m, json=payload)
    assert r.status_code == 200, r.text
    w = r.json()
    assert w['status'] == 'waiting' and w['wantDate'] == '2027-03-06' and w['staffId'] == 'E1' and w['revision'] == 1
    replay = client.post('/waitlist', headers=m, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == w['id']
    dup = client.post('/waitlist', headers=m, json={**payload, 'requestKey': 'wl-p2b-dup'})
    assert dup.status_code == 200 and dup.json()['id'] == w['id']
    listing = client.get('/waitlist', headers=m)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [w['id']]
    assert client.get('/waitlist?status=waiting', headers=m).json()[0]['status'] == 'waiting'
    assert client.post('/waitlist', headers=auth(client, 'E1'), json=payload).status_code == 403
    assert client.post('/waitlist', headers=auth(client, 'C1'), json=payload).status_code == 403
    assert client.get('/waitlist', headers=auth(client, 'C1')).status_code == 403
    with Session.begin() as s:
        s.add(Person(id='WFD', store='H1', name='前台', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    fd = auth(client, 'WFD')
    me = client.get('/me', headers=fd).json()
    assert 'waitlist.manage' in me['permissions'] and 'ledger.write' not in me['permissions']
    assert client.get('/waitlist', headers=fd).status_code == 200
    other = auth(client, 'MH2')
    assert client.get('/waitlist', headers=other).json() == []
    assert client.post(f"/waitlist/{w['id']}/cancel", headers=other, json={}).status_code == 404
    c1 = client.post(f"/waitlist/{w['id']}/cancel", headers=m, json={'requestKey': 'wl-p2b-cancel'})
    assert c1.status_code == 200, c1.text
    assert c1.json()['status'] == 'cancelled' and c1.json()['revision'] == 2
    c2 = client.post(f"/waitlist/{w['id']}/cancel", headers=m, json={'requestKey': 'wl-p2b-cancel-2'})
    assert c2.status_code == 200 and c2.json()['revision'] == 2
    assert client.get('/waitlist?status=waiting', headers=m).json() == []
    with Session() as s:
        assert s.scalar(select(Event).where(Event.kind == 'waitlist.created')) is not None
        assert s.scalar(select(Event).where(Event.kind == 'waitlist.cancelled')) is not None
    again = client.post('/waitlist', headers=m, json={**payload, 'requestKey': 'wl-p2b-3'})
    assert again.status_code == 200 and again.json()['id'] != w['id'] and again.json()['status'] == 'waiting'


def test_waitlist_validation(client):
    m = auth(client, 'M1')
    base = {'customer': 'C1', 'serviceId': '1', 'wantDate': '2027-03-06'}
    cases = [
        {**base, 'wantDate': '03/06/2027'},
        {**base, 'wantDate': '2026-01-01'},
        {**base, 'customer': 'MH2'},
        {**base, 'serviceId': 'NOPE'},
        {**base, 'staffId': 'E1', 'startTime': '25:99'},
        {**base, 'staffId': 'C1'},
    ]
    for payload in cases:
        r = client.post('/waitlist', headers=m, json=payload)
        assert r.status_code == 422, (payload, r.status_code, r.text)
        assert r.json()['detail']['code'] == 'INVALID_WAITLIST'
    assert client.get('/waitlist?status=bogus', headers=m).status_code == 422
    assert client.get('/waitlist/matches?date=bad', headers=m).status_code == 422
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(AppointmentWaitlist)) == 0


def make_appointment(aid):
    start = datetime.fromisoformat(START)
    end = start + timedelta(minutes=60)
    with Session.begin() as s:
        s.add(Quote(id='Q-' + aid, actor='M1', store='H1', customer='C1', task=None, version=1,
                    data={'customer': 'C1'}, expires=datetime.fromisoformat('2027-03-01T11:00:00+08:00')))
        s.flush()
        s.add(Appointment(id=aid, quote='Q-' + aid, store='H1', actor='M1', customer='C1', staff='E1', bed='B1',
                          start=start, end=end,
                          data={'customer': 'C1', 'customerName': '林知夏', 'service': '1',
                                'serviceName': '水光沁润补水护理', 'staff': 'E1', 'staffName': '苏棠',
                                'bed': 'B1', 'start': START, 'end': end.isoformat(), 'priceFen': 39800,
                                'minutes': 60, 'plannedCard': None, 'extraFen': 39800, 'conditions': {}},
                          status='scheduled', revision=1))
    return aid


def test_waitlist_matches_after_release_without_holding(client):
    m = auth(client, 'M1')
    aid = make_appointment('HXP2BTEST00000001')
    payload = {'customer': 'C1', 'serviceId': '1', 'staffId': 'E1', 'wantDate': '2027-03-05',
               'startTime': '18:30', 'requestKey': 'wl-match-1'}
    w = client.post('/waitlist', headers=m, json=payload).json()
    payload2 = {'customer': 'C2', 'serviceId': '1', 'wantDate': '2027-03-05', 'requestKey': 'wl-match-2'}
    w2 = client.post('/waitlist', headers=m, json=payload2).json()
    before = client.get('/waitlist/matches?date=2027-03-05', headers=m)
    assert before.status_code == 200, before.text
    data = before.json()
    assert '仅提示' in data['notice']
    entry = next(x for x in data['entries'] if x['id'] == w['id'])
    assert entry['canOffer'] is False and any('已有预约' in r for r in entry['reasons'])
    entry2 = next(x for x in data['entries'] if x['id'] == w2['id'])
    assert entry2['canOffer'] is False and data['released'] == []
    assert client.get('/waitlist/matches?date=2027-03-05', headers=auth(client, 'C1')).status_code == 403
    c = auth(client, 'C1')
    proposal = client.post(f'/appointments/{aid}/changes', headers=c,
                           json={'kind': 'cancel', 'version': 1, 'reason': '顾客临时有事'})
    assert proposal.status_code == 200, proposal.text
    confirmed = client.post('/appointment-changes/' + proposal.json()['id'] + '/confirm', headers=c,
                            json={'requestKey': 'cancel-p2b-1'})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()['appointment']['status'] == '已取消'
    with Session() as s:
        counts_before = s.scalar(select(func.count()).select_from(Appointment))
    after = client.get('/waitlist/matches?date=2027-03-05', headers=m)
    assert after.status_code == 200, after.text
    data2 = after.json()
    assert any(x['appointment'] == aid and x['kind'] == 'cancelled' for x in data2['released'])
    entry = next(x for x in data2['entries'] if x['id'] == w['id'])
    assert entry['canOffer'] is True and entry['offerStaffId'] == 'E1' and entry['offerBed'] == 'B1'
    entry2 = next(x for x in data2['entries'] if x['id'] == w2['id'])
    assert entry2['canOffer'] is True
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Appointment)) == counts_before
        row = s.get(AppointmentWaitlist, w['id'])
        assert row.status == 'waiting' and row.revision == 1
    listing = client.get('/waitlist?status=waiting', headers=m).json()
    assert len(listing) == 2
