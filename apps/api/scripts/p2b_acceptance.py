# -*- coding: utf-8 -*-
"""P2b quick acceptance: schedule/skill rules and waitlist hints against qiyu_test (repeatable)."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p2b-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.db import Session
from app.db.models import Appointment, Person, Service
from app.db.seed import seed

QUOTE = {'customer': 'C1', 'service': '1', 'staff': 'E1', 'start': '2027-03-05T18:30:00+08:00'}


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def main():
    seed()
    with Session.begin() as s:
        p = s.get(Person, 'P2B_F1')
        if p is None:
            s.add(Person(id='P2B_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
        svc = s.get(Service, '1')
        svc.data = {**svc.data, 'skillTags': ['hydra']}
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'skills': ['eye']}
    client = TestClient(app)
    m = login(client, 'M1')
    f = login(client, 'P2B_F1')
    c = login(client, 'C1')
    e = login(client, 'E1')
    other = login(client, 'MH2')

    r = client.post('/quotes', headers=m, json=QUOTE)
    assert r.status_code == 409 and '技能' in r.text, r.text
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'skills': ['hydra', 'eye']}
    ok = client.post('/quotes', headers=m, json=QUOTE)
    assert ok.status_code == 200, ok.text
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {**e1.data, 'leaveDates': ['2027-03-05']}
    leave = client.post('/quotes', headers=m, json=QUOTE)
    assert leave.status_code == 409 and '休假' in leave.text, leave.text
    with Session.begin() as s:
        e1 = s.get(Person, 'E1')
        e1.data = {k: v for k, v in e1.data.items() if k != 'leaveDates'}

    payload = {'customer': 'C1', 'serviceId': '1', 'staffId': 'E1', 'wantDate': '2027-04-03',
               'startTime': '18:30', 'note': '验收候补', 'requestKey': 'p2b-acc-wl'}
    w = client.post('/waitlist', headers=m, json=payload)
    assert w.status_code == 200, w.text
    w = w.json()
    assert w['status'] == 'waiting' and w['revision'] == 1
    replay = client.post('/waitlist', headers=m, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == w['id']
    dup = client.post('/waitlist', headers=m, json={**payload, 'requestKey': 'p2b-acc-wl-dup'})
    assert dup.status_code == 200 and dup.json()['id'] == w['id']
    listing = client.get('/waitlist', headers=m)
    assert listing.status_code == 200 and w['id'] in [x['id'] for x in listing.json()]
    assert client.post('/waitlist', headers=c, json=payload).status_code == 403
    assert client.post('/waitlist', headers=e, json=payload).status_code == 403
    assert client.get('/waitlist', headers=c).status_code == 403
    assert client.get('/waitlist/matches?date=2027-04-03', headers=c).status_code == 403
    fd = client.post('/waitlist', headers=f, json={'customer': 'C1', 'serviceId': '1', 'wantDate': '2027-04-04',
                                                   'requestKey': 'p2b-acc-wl-fd'})
    assert fd.status_code == 200, fd.text
    with Session() as s:
        appts_before = s.query(Appointment).count()
    matches = client.get('/waitlist/matches?date=2027-04-03', headers=m)
    assert matches.status_code == 200, matches.text
    data = matches.json()
    assert '仅提示' in data['notice'] and data['released'] == []
    entry = next(x for x in data['entries'] if x['id'] == w['id'])
    assert entry['canOffer'] is True and entry['offerStaffId'] == 'E1' and entry['offerBed'] == 'B1', entry
    with Session() as s:
        assert s.query(Appointment).count() == appts_before
    bad_cases = [
        {'customer': 'C1', 'serviceId': '1', 'wantDate': 'bad-date'},
        {'customer': 'C1', 'serviceId': '1', 'wantDate': '2024-01-01'},
        {'customer': 'MH2', 'serviceId': '1', 'wantDate': '2027-04-03'},
        {'customer': 'C1', 'serviceId': 'NOPE', 'wantDate': '2027-04-03'},
        {'customer': 'C1', 'serviceId': '1', 'wantDate': '2027-04-03', 'startTime': '99:99'},
    ]
    for bad in bad_cases:
        resp = client.post('/waitlist', headers=m, json=bad)
        assert resp.status_code == 422, (bad, resp.status_code, resp.text)
    canc = client.post('/waitlist/' + w['id'] + '/cancel', headers=m, json={'requestKey': 'p2b-acc-cancel'})
    assert canc.status_code == 200 and canc.json()['status'] == 'cancelled' and canc.json()['revision'] == 2, canc.text
    again = client.post('/waitlist/' + w['id'] + '/cancel', headers=m, json={'requestKey': 'p2b-acc-cancel-2'})
    assert again.status_code == 200 and again.json()['revision'] == 2
    assert client.post('/waitlist/' + w['id'] + '/cancel', headers=other, json={}).status_code == 404
    print(json.dumps({
        'ok': True,
        'skillMismatchStatus': 409,
        'leaveStatus': 409,
        'quoteOkStatus': ok.status_code,
        'waitlistId': w['id'],
        'frontDeskCreateStatus': fd.status_code,
        'customerCreateStatus': 403,
        'matchCanOffer': entry['canOffer'],
        'offerStaffId': entry['offerStaffId'],
        'offerBed': entry['offerBed'],
        'released': data['released'],
        'invalidCases': len(bad_cases),
        'cancelStatus': canc.json()['status'],
        'cancelRevision': canc.json()['revision'],
        'notice': data['notice'],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
