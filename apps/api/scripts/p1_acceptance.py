# -*- coding: utf-8 -*-
"""P1 quick acceptance: role mapping, permission points and master-data APIs against qiyu_test (repeatable)."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p1-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.db import Session
from app.db.models import Person
from app.db.seed import seed


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def main():
    seed()
    with Session.begin() as s:
        p = s.get(Person, 'P1_F1')
        if p is None:
            s.add(Person(id='P1_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
    client = TestClient(app)
    tokens = {a: login(client, a) for a in ('M1', 'E1', 'C1', 'P1_F1')}
    me_m = client.get('/me', headers=tokens['M1']).json()
    me_f = client.get('/me', headers=tokens['P1_F1']).json()
    me_s = client.get('/me', headers=tokens['E1']).json()
    assert me_m['roleCode'] == 'store_manager' and 'masterdata.manage' in me_m['permissions']
    assert me_f['roleCode'] == 'front_desk' and 'reception.view' in me_f['permissions'] and 'reception.reply' not in me_f['permissions']
    assert me_s['roleCode'] == 'beautician' and 'care.write' in me_s['permissions']
    maps = client.get('/master-data/role-mappings', headers=tokens['M1'])
    assert maps.status_code == 200, maps.text
    assert {x['id'] for x in maps.json()} >= {'store_manager', 'front_desk', 'beautician', 'customer'}
    assert client.get('/master-data/store', headers=tokens['P1_F1']).status_code == 200
    assert client.get('/master-data/store', headers=tokens['E1']).status_code == 403
    assert client.get('/master-data/store', headers=tokens['C1']).status_code == 403
    for ep in ('store', 'people', 'services', 'rooms', 'skills'):
        r = client.get('/master-data/' + ep, headers=tokens['M1'])
        assert r.status_code == 200, (ep, r.status_code, r.text[:200])
    bundle = {
        'store': {'skillTags': [{'code': 'p1_accept', 'name': '验收技能'}]},
        'services': [{'id': 'P1_ACCEPT_SVC', 'name': '验收演示项目', 'priceFen': 10000, 'minutes': 30,
                      'active': True, 'code': 'P1-ACCEPT', 'skillTags': ['p1_accept']}],
    }
    v = client.post('/master-data/validate', headers=tokens['M1'], json=bundle)
    assert v.status_code == 200 and v.json()['valid'] is True, v.text
    assert client.post('/master-data/import', headers=tokens['P1_F1'], json=bundle).status_code == 403
    r1 = client.post('/master-data/import', headers=tokens['M1'], json=bundle)
    assert r1.status_code == 200, r1.text
    r2 = client.post('/master-data/import', headers=tokens['M1'], json=bundle)
    assert r2.status_code == 200, r2.text
    c2 = r2.json()['counts']
    assert c2['created'] == 0 and c2['updated'] == 0, c2
    bad = client.post('/master-data/import', headers=tokens['M1'],
                      json={'store': {'rooms': [{'id': 'R1', 'name': '房间', 'bedIds': ['NO_BED']}]}})
    assert bad.status_code == 422, bad.text
    print(json.dumps({
        'ok': True,
        'me': {'M1': me_m['roleCode'], 'frontDesk': me_f['roleCode'], 'E1': me_s['roleCode']},
        'mappings': [x['id'] for x in maps.json()],
        'importFirst': r1.json()['counts'],
        'importSecond': c2,
        'invalidImportStatus': bad.status_code,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
