# -*- coding: utf-8 -*-
"""P3 quick acceptance: profile/history, contact prefs, follow-up drafts and retention hints (qiyu_test, repeatable)."""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p3-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.db import Session
from app.db.models import Appointment, Person, Quote
from app.db.seed import seed

ZONE = timezone(timedelta(hours=8))


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def ensure_completed(customer, days_ago, qid, aid):
    day = datetime.now(timezone.utc).astimezone(ZONE).date() - timedelta(days=days_ago)
    start = datetime.fromisoformat(f'{day.isoformat()}T10:00:00+08:00')
    end = start + timedelta(minutes=60)
    with Session.begin() as s:
        person = s.get(Person, customer)
        if person is None:
            s.add(Person(id=customer, store='H1', name='验收顾客', role='customer', can_book=False,
                         data={'balanceFen': 50000, 'cards': []}))
            s.flush()
        if s.get(Quote, qid) is None:
            s.add(Quote(id=qid, actor='M1', store='H1', customer=customer, task=None, version=1,
                        data={'customer': customer}, expires=datetime.now(timezone.utc) + timedelta(days=1)))
            s.flush()
        row = s.get(Appointment, aid)
        if row is None:
            s.add(Appointment(id=aid, quote=qid, store='H1', actor='M1', customer=customer, staff='E1', bed='B1',
                              start=start, end=end,
                              data={'customer': customer, 'customerName': '验收顾客', 'service': '1',
                                    'serviceName': '水光沁润补水护理', 'staff': 'E1', 'staffName': '苏棠',
                                    'bed': 'B1', 'start': start.isoformat(), 'end': end.isoformat(),
                                    'priceFen': 39800, 'minutes': 60, 'plannedCard': None, 'extraFen': 39800,
                                    'conditions': {}},
                              status='completed', revision=1,
                              service_started_at=start, service_completed_at=end))
        else:
            row.start = start
            row.end = end
            row.status = 'completed'
            row.service_started_at = start
            row.service_completed_at = end
    return aid


def main():
    seed()
    with Session.begin() as s:
        p = s.get(Person, 'P3_F1')
        if p is None:
            s.add(Person(id='P3_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
    ensure_completed('P3_ACC_C1', 100, 'QP3ACC1', 'HXP3ACC000000001')
    client = TestClient(app)
    m = login(client, 'M1')
    f = login(client, 'P3_F1')
    c = login(client, 'C1')
    e = login(client, 'E1')
    other = login(client, 'MH2')

    listing = client.get('/customers', headers=m)
    assert listing.status_code == 200, listing.text
    ids = {x['id'] for x in listing.json()}
    assert 'C1' in ids and 'P3_ACC_C1' in ids and 'MH2' not in ids
    prof = client.get('/customers/P3_ACC_C1/profile', headers=m)
    assert prof.status_code == 200, prof.text
    prof = prof.json()
    assert prof['riskLevel'] == 'churn' and prof['daysSinceLastVisit'] == 100, prof
    hist = client.get('/customers/P3_ACC_C1/history', headers=m)
    assert hist.status_code == 200 and len(hist.json()['appointments']) == 1, hist.text
    assert hist.json()['appointments'][0]['status'] == 'completed'
    assert client.get('/customers/C1/profile', headers=c).status_code == 200
    assert client.get('/customers/P3_ACC_C1/profile', headers=c).status_code == 403
    assert client.get('/customers', headers=c).status_code == 403
    assert client.get('/customers/C1/profile', headers=e).status_code == 403
    assert client.get('/customers/C1/profile', headers=other).status_code == 404
    assert client.get('/customers', headers=f).status_code == 200

    reset = client.post('/customers/P3_ACC_C1/contact-prefs', headers=m,
                        json={'allowMarketing': True, 'denied': False, 'note': '验收：顾客口头同意'})
    assert reset.status_code == 200 and reset.json()['contactPrefs']['allowMarketing'] is True, reset.text
    due = (datetime.now(timezone.utc).astimezone(ZONE).date() + timedelta(days=7)).isoformat()
    fu_body = {'customer': 'P3_ACC_C1', 'kind': 'recall', 'dueDate': due,
               'summary': '验收随访草稿', 'requestKey': 'p3-acc-fu-1'}
    fu = client.post('/follow-ups', headers=m, json=fu_body)
    assert fu.status_code == 200, fu.text
    fu = fu.json()
    assert fu['status'] in ('draft', 'confirmed'), fu
    replay = client.post('/follow-ups', headers=m, json=fu_body)
    assert replay.status_code == 200 and replay.json()['id'] == fu['id']
    conf = client.post('/follow-ups/' + fu['id'] + '/confirm', headers=m, json={'note': '站内确认'})
    assert conf.status_code == 200 and conf.json()['status'] == 'confirmed' and conf.json()['revision'] == 2, conf.text
    assert client.post('/follow-ups', headers=c, json={'customer': 'C1', 'kind': 'manual', 'summary': 'x'}).status_code == 403
    assert client.post('/follow-ups', headers=e, json={'customer': 'C1', 'kind': 'manual', 'summary': 'x'}).status_code == 403
    deny = client.post('/customers/P3_ACC_C1/contact-prefs', headers=m, json={'denied': True, 'note': '验收：拒联'})
    assert deny.status_code == 200, deny.text
    assert deny.json()['contactPrefs']['denied'] is True and deny.json()['contactPrefs']['allowMarketing'] is False
    blocked = client.post('/follow-ups', headers=m, json={'customer': 'P3_ACC_C1', 'kind': 'care', 'summary': '拒联后随访'})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'CONTACT_DENIED', blocked.text
    assert client.post('/customers/P3_ACC_C1/contact-prefs', headers=m, json={'allowMarketing': True}).status_code == 422

    risks = client.get('/retention/risks', headers=m)
    assert risks.status_code == 200, risks.text
    data = risks.json()
    entry = next(x for x in data['customers'] if x['customer'] == 'P3_ACC_C1')
    assert entry['riskLevel'] == 'churn' and entry['denied'] is True and entry['daysSinceLastVisit'] == 100, entry
    sug = client.get('/retention/suggestions', headers=m)
    assert sug.status_code == 200, sug.text
    sug = sug.json()
    s_entry = next(x for x in sug['suggestions'] if x['customer'] == 'P3_ACC_C1')
    assert s_entry['canAutoDraft'] is False and '拒联' in s_entry['suggestion'], s_entry
    assert '不自动营销' in sug['notice']
    assert client.get('/retention/risks', headers=c).status_code == 403
    assert client.get('/retention/risks', headers=other).status_code == 200
    print(json.dumps({
        'ok': True,
        'customersCount': len(listing.json()),
        'profile': {'id': prof['id'], 'balanceFen': prof['balanceFen'], 'riskLevel': prof['riskLevel'],
                    'daysSinceLastVisit': prof['daysSinceLastVisit'], 'money': prof['money']},
        'historyAppointments': len(hist.json()['appointments']),
        'followUp': {'id': fu['id'], 'kind': fu['kind'], 'status': conf.json()['status'],
                     'revision': conf.json()['revision']},
        'deniedBlockStatus': blocked.status_code,
        'deniedBlockCode': blocked.json()['detail']['code'],
        'risk': {'riskLevel': entry['riskLevel'], 'daysSinceLastVisit': entry['daysSinceLastVisit'],
                 'denied': entry['denied']},
        'suggestion': s_entry,
        'customerListStatus': 403,
        'staffProfileStatus': 403,
        'crossStoreProfileStatus': 404,
        'notice': sug['notice'],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
