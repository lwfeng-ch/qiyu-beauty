from datetime import datetime, timedelta
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Appointment, Event, FollowUpTask, Person, Quote
from conftest import auth


def test_customer_profile_history_and_scope(client):
    m = auth(client, 'M1')
    listing = client.get('/customers', headers=m)
    assert listing.status_code == 200, listing.text
    ids = {x['id']: x for x in listing.json()}
    assert 'C1' in ids and 'C2' in ids and 'MH2' not in ids
    assert ids['C1']['balanceFen'] == 128000
    p = client.get('/customers/C1/profile', headers=m)
    assert p.status_code == 200, p.text
    profile = p.json()
    assert profile['id'] == 'C1' and profile['balanceFen'] == 128000
    assert profile['cards'] and profile['contactPrefs']['allowMarketing'] is False
    assert profile['contactPrefs']['denied'] is False
    assert profile['money'] == {'ordersCount': 0, 'paidFen': 0, 'refundedFen': 0, 'netFen': 0}
    assert profile['riskLevel'] == 'none'
    h = client.get('/customers/C1/history', headers=m)
    assert h.status_code == 200, h.text
    assert h.json()['customer'] == 'C1' and h.json()['appointments'] == []
    c = auth(client, 'C1')
    assert client.get('/customers', headers=c).status_code == 403
    assert client.get('/customers/C1/profile', headers=c).status_code == 200
    assert client.get('/customers/C1/history', headers=c).status_code == 200
    assert client.get('/customers/C2/profile', headers=c).status_code == 403
    e = auth(client, 'E1')
    assert client.get('/customers', headers=e).status_code == 403
    assert client.get('/customers/C1/profile', headers=e).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/customers/C1/profile', headers=other).status_code == 404
    assert client.get('/customers/C1/history', headers=other).status_code == 404
    with Session.begin() as s:
        s.add(Person(id='P3FD', store='H1', name='前台', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    fd = auth(client, 'P3FD')
    me = client.get('/me', headers=fd).json()
    assert 'customer.manage' in me['permissions'] and 'retention.view' in me['permissions']
    assert client.get('/customers', headers=fd).status_code == 200
    assert client.get('/customers/C1/profile', headers=fd).status_code == 200


def test_contact_prefs_followup_and_denied(client):
    m = auth(client, 'M1')
    r = client.post('/customers/C1/contact-prefs', headers=m, json={'allowMarketing': True, 'note': '顾客口头同意'})
    assert r.status_code == 200, r.text
    assert r.json()['contactPrefs']['allowMarketing'] is True and r.json()['contactPrefs']['denied'] is False
    body = {'customer': 'C1', 'kind': 'recall', 'dueDate': '2027-03-10', 'summary': '提醒复约补水护理', 'requestKey': 'p3-fu-1'}
    f1 = client.post('/follow-ups', headers=m, json=body)
    assert f1.status_code == 200, f1.text
    fu = f1.json()
    assert fu['status'] == 'draft' and fu['revision'] == 1 and fu['kind'] == 'recall'
    replay = client.post('/follow-ups', headers=m, json=body)
    assert replay.status_code == 200 and replay.json()['id'] == fu['id']
    dup = client.post('/follow-ups', headers=m, json={**body, 'requestKey': 'p3-fu-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == fu['id']
    listing = client.get('/follow-ups', headers=m)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [fu['id']]
    assert client.get('/follow-ups?status=draft', headers=m).json()[0]['id'] == fu['id']
    conf = client.post('/follow-ups/' + fu['id'] + '/confirm', headers=m, json={'note': '已站内确认'})
    assert conf.status_code == 200, conf.text
    assert conf.json()['status'] == 'confirmed' and conf.json()['revision'] == 2
    again = client.post('/follow-ups/' + fu['id'] + '/confirm', headers=m, json={})
    assert again.status_code == 200 and again.json()['revision'] == 2
    cancel = client.post('/follow-ups/' + fu['id'] + '/cancel', headers=m, json={'note': '取消'})
    assert cancel.status_code == 200 and cancel.json()['status'] == 'cancelled' and cancel.json()['revision'] == 3
    cancel2 = client.post('/follow-ups/' + fu['id'] + '/cancel', headers=m, json={})
    assert cancel2.status_code == 200 and cancel2.json()['revision'] == 3
    assert client.post('/follow-ups/' + fu['id'] + '/confirm', headers=m, json={}).status_code == 409

    draft = client.post('/follow-ups', headers=m, json={'customer': 'C2', 'kind': 'care', 'summary': '护理后回访', 'requestKey': 'p3-fu-2'}).json()
    deny = client.post('/customers/C2/contact-prefs', headers=m, json={'denied': True, 'allowMarketing': True})
    assert deny.status_code == 422 and deny.json()['detail']['code'] == 'INVALID_PREFS'
    deny = client.post('/customers/C2/contact-prefs', headers=m, json={'denied': True, 'note': '顾客要求不再联系'})
    assert deny.status_code == 200, deny.text
    prefs = deny.json()['contactPrefs']
    assert prefs['denied'] is True and prefs['allowMarketing'] is False and prefs['deniedAt']
    blocked = client.post('/follow-ups', headers=m, json={'customer': 'C2', 'kind': 'care', 'summary': '再次回访'})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'CONTACT_DENIED'
    confirm_blocked = client.post('/follow-ups/' + draft['id'] + '/confirm', headers=m, json={})
    assert confirm_blocked.status_code == 409 and confirm_blocked.json()['detail']['code'] == 'CONTACT_DENIED'
    enable = client.post('/customers/C2/contact-prefs', headers=m, json={'allowMarketing': True})
    assert enable.status_code == 422

    c = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.post('/customers/C1/contact-prefs', headers=c, json={'allowMarketing': True}).status_code == 403
    assert client.post('/follow-ups', headers=c, json={'customer': 'C1', 'kind': 'manual', 'summary': 'x'}).status_code == 403
    assert client.post('/follow-ups', headers=e, json={'customer': 'C1', 'kind': 'manual', 'summary': 'x'}).status_code == 403
    assert client.get('/follow-ups', headers=c).status_code == 403
    assert client.get('/follow-ups', headers=e).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/follow-ups', headers=other).json() == []
    assert client.post('/follow-ups/' + draft['id'] + '/cancel', headers=other, json={}).status_code == 404
    assert client.post('/customers/MH2/contact-prefs', headers=m, json={'note': 'x'}).status_code == 422
    assert client.post('/follow-ups', headers=m, json={'customer': 'C1', 'kind': 'care', 'dueDate': '2020-01-01', 'summary': 'x'}).status_code == 422
    assert client.post('/follow-ups', headers=m, json={'customer': 'C1', 'kind': 'bogus', 'summary': 'x'}).status_code == 422
    assert client.post('/follow-ups', headers=m, json={'customer': 'C1', 'kind': 'care', 'summary': 'x', 'dueDate': '03/10/2027'}).status_code == 422
    assert client.post('/follow-ups', headers=m, json={'customer': 'CH2', 'kind': 'care', 'summary': 'x'}).status_code == 422
    with Session() as s:
        kinds = {row.kind for row in s.scalars(select(Event))}
        assert {'customer.prefs.updated', 'followup.created', 'followup.confirmed', 'followup.cancelled'} <= kinds
        assert s.scalar(select(func.count()).select_from(FollowUpTask)) == 2


def _completed_appointment(customer, days_ago, suffix):
    today = datetime.fromisoformat('2027-03-01T10:00:00+08:00').date()
    day = today - timedelta(days=days_ago)
    start = datetime.fromisoformat(f'{day.isoformat()}T10:00:00+08:00')
    end = start + timedelta(minutes=60)
    with Session.begin() as s:
        qid = 'QP3' + suffix
        aid = 'HXP3' + suffix
        s.add(Quote(id=qid, actor='M1', store='H1', customer=customer, task=None, version=1,
                    data={'customer': customer}, expires=datetime.fromisoformat('2027-03-01T11:00:00+08:00')))
        s.flush()
        s.add(Appointment(id=aid, quote=qid, store='H1', actor='M1', customer=customer, staff='E1', bed='B1',
                          start=start, end=end,
                          data={'customer': customer, 'customerName': customer, 'service': '1',
                                'serviceName': '水光沁润补水护理', 'staff': 'E1', 'staffName': '苏棠',
                                'bed': 'B1', 'start': start.isoformat(), 'end': end.isoformat(),
                                'priceFen': 39800, 'minutes': 60, 'plannedCard': None, 'extraFen': 39800,
                                'conditions': {}},
                          status='completed', revision=1,
                          service_started_at=start, service_completed_at=end))
    return aid


def test_retention_risks_and_suggestions(client):
    m = auth(client, 'M1')
    _completed_appointment('C1', 100, '0001')
    _completed_appointment('C2', 50, '0002')
    with Session.begin() as s:
        s.add(Person(id='C3P', store='H1', name='沈语安P', role='customer', can_book=False,
                     data={'balanceFen': 10000, 'cards': [], 'sampleDataset': 'workbench-v1'}))
    _completed_appointment('C3P', 70, '0003')
    r = client.get('/retention/risks', headers=m)
    assert r.status_code == 200, r.text
    data = r.json()
    levels = {x['customer']: x for x in data['customers']}
    assert levels['C1']['riskLevel'] == 'churn' and levels['C1']['daysSinceLastVisit'] == 100
    assert levels['C2']['riskLevel'] == 'watch' and levels['C2']['daysSinceLastVisit'] == 50
    assert levels['C3P']['riskLevel'] == 'risk' and levels['C3P']['daysSinceLastVisit'] == 70
    assert levels['C1']['lastVisitDate'] == '2026-11-21'
    assert data['counts']['churn'] == 1 and data['counts']['risk'] == 1 and data['counts']['watch'] == 1
    assert data['thresholds'] == {'watchDays': 45, 'riskDays': 60, 'churnDays': 90}
    assert '仅按规则分层提示' in data['notice']
    assert [x['customer'] for x in data['customers'][:3]] == ['C1', 'C3P', 'C2']

    s_resp = client.get('/retention/suggestions', headers=m)
    assert s_resp.status_code == 200, s_resp.text
    sug = s_resp.json()
    by = {x['customer']: x for x in sug['suggestions']}
    assert set(by) == {'C1', 'C2', 'C3P'}
    assert by['C1']['riskLevel'] == 'churn' and by['C1']['canAutoDraft'] is True
    assert '不自动营销' in sug['notice']
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(FollowUpTask)) == 0
        assert s.scalar(select(func.count()).select_from(Event)) == 0

    c = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/retention/risks', headers=c).status_code == 403
    assert client.get('/retention/suggestions', headers=e).status_code == 403
    other = auth(client, 'MH2')
    other_risks = client.get('/retention/risks', headers=other)
    assert other_risks.status_code == 200 and other_risks.json()['customers'] == []
