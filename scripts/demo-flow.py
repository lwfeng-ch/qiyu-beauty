# -*- coding: utf-8 -*-
"""Qiyu end-to-end demo flow over HTTP (synthetic data, configured intent extraction).

Run: conda run -n qiyu python scripts/demo-flow.py
Idempotent: each run picks a fresh future slot for the booking demo.
"""
import json, os, sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx

for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy','ALL_PROXY','all_proxy'):
    os.environ.pop(k, None)

BASE = os.getenv('DEMO_BASE', 'http://127.0.0.1:8000')
OUT = Path('runtime/e2e/demo-flow-report.json')
OUT.parent.mkdir(parents=True, exist_ok=True)
report = {
    'base': BASE,
    'startedAt': datetime.now(timezone.utc).isoformat(),
    'steps': [],
    'ok': True,
    'seedSummary': {
        'dataMode': 'synthetic',
        'sampleDataset': 'workbench-v1',
        'seedModules': ['app.db.seed', 'app.db.checkpoints', 'app.db.demo', 'app.db.brief_demo',
                        'app.db.people_demo', 'app.db.journey_demo', 'app.db.access_demo',
                        'app.db.accounts_demo'],
        'roles': ['manager', 'front_desk', 'readonly', 'beautician', 'customer'],
        'accounts': ['DEMO_M1', 'DEMO_M3', 'DEMO_F1', 'DEMO_M2', 'DEMO_E1', 'DEMO_C1'],
        'idempotent': True,
        'externalWrites': False,
    },
}

def step(name, fn):
    try:
        detail = fn()
        report['steps'].append({'name': name, 'status': 'OK', 'detail': detail})
        print(f'  [OK] {name}: {str(detail)[:120]}', flush=True)
        return detail
    except Exception as e:
        report['steps'].append({'name': name, 'status': 'FAIL', 'error': type(e).__name__ + ': ' + str(e)[:240]})
        report['ok'] = False
        print(f'  [FAIL] {name}: {type(e).__name__}: {str(e)[:160]}', flush=True)
        return None

c = httpx.Client(base_url=BASE, timeout=90, trust_env=False)

def login(account, password='qiyu-demo'):
    r = c.post('/dev/login', json={'account': account, 'password': password})
    r.raise_for_status()
    return {'Authorization': 'Bearer ' + r.json()['token']}

def get(h, path):
    r = c.get(path, headers=h); r.raise_for_status(); return r.json()

def post(h, path, body):
    r = c.post(path, headers=h, json=body); r.raise_for_status(); return r.json()

def main():
    print('=== Qiyu full-flow demo ===', flush=True)
    health = step('health & model mode', lambda: get({}, '/health'))
    if not health or health.get('application') != 'qiyu':
        report['ok'] = False

    hm = login('DEMO_M1'); hf = login('DEMO_F1'); hr = login('DEMO_M2'); he = login('DEMO_E1'); hc = login('DEMO_C1')
    step('manager /me permissions', lambda: (lambda m: {'roleCode': m['roleCode'], 'permCount': len(m['permissions']), 'canPublish': m['canPublish']})(get(hm, '/me')))
    step('front_desk /me permissions', lambda: (lambda m: {'roleCode': m['roleCode'], 'permCount': len(m['permissions']), 'reply': 'reception.reply' in m['permissions']})(get(hf, '/me')))
    step('readonly /me permissions', lambda: (lambda m: {'roleCode': m['roleCode'], 'permCount': len(m['permissions']), 'writes': [p for p in m['permissions'] if p.endswith(('.write','.manage','.reply'))]})(get(hr, '/me')))
    step('beautician & customer /me', lambda: {'staff': get(he, '/me')['roleCode'], 'customer': get(hc, '/me')['roleCode']})

    # 1) Check the configured conversational intent adapter
    def benefits_chat():
        t = post(hm, '/conversations', {})
        r = post(hm, '/conversations/' + t['id'] + '/messages',
                 {'text': '查林知夏的权益', 'clientId': 'demo-' + uuid.uuid4().hex, 'version': t['version']})
        return {'status': r['status'], 'message': r.get('result', {}).get('message'),
                'customer': (r.get('result', {}).get('benefits') or {}).get('name')}
    step('conversation -> benefits', benefits_chat)

    # 2) Booking full flow: probe an available slot, then quote -> review -> confirm (idempotent)
    def booking_flow():
        today = datetime.now(timezone(timedelta(hours=8))).date()
        q = None; start = None
        for d in range(0, 7):
            day = today + timedelta(days=d)
            for hh in (9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20):
                candidate = day.isoformat() + f'T{hh:02d}:00:00+08:00'
                if datetime.fromisoformat(candidate) <= datetime.now(timezone.utc):
                    continue
                r = c.post('/quotes', headers=hm, json={'customer': 'DEMO_C1', 'service': 'DEMO_S1',
                                                        'staff': 'DEMO_E1', 'start': candidate})
                if r.status_code == 200:
                    q = r.json(); start = candidate; break
            if q: break
        assert q is not None, 'no available slot in the next 7 demo days'
        rev = post(hm, '/reviews', {'quoteId': q['id'], 'version': q['version']})
        body = {'quoteId': q['id'], 'version': q['version'], 'reviewId': rev['reviewId'],
                'key': 'demo-confirm-' + uuid.uuid4().hex}
        a = post(hm, '/appointments', body)
        again = post(hm, '/appointments', body)  # idempotency
        assert a['id'] == again['id'], 'confirmation not idempotent'
        return {'appointmentId': a['id'], 'start': start, 'idempotent': True}
    step('quote -> review -> confirm (idempotent)', booking_flow)

    # 3) Role-scoped reads (manager vs readonly vs staff vs customer)
    step('manager经营中心只读聚合', lambda: {
        'analytics': get(hm, '/analytics/overview') is not None,
        'ledger': len(get(hm, '/ledger/orders')) >= 0,
        'retention': get(hm, '/retention/risks') is not None})
    step('front_desk可看接待/经营只读', lambda: {
        'handoffs': len(get(hf, '/handoffs')) >= 0,
        'analytics': get(hf, '/analytics/overview') is not None})
    step('staff本店本人日程', lambda: {'appointments': len(get(he, '/appointments')) >= 0, 'history': get(he, '/service-history') is not None})
    step('customer本人档案与权益', lambda: {
        'profile': get(hc, '/customers/DEMO_C1/profile')['name'],
        'history': len(get(hc, '/customers/DEMO_C1/history')['appointments']) >= 0,
        'benefits': get(hc, '/benefits/DEMO_C1') is not None})

    # 4) Permission negative checks (403)
    def forbidden():
        checks = {
            'readonly ledger.write': c.post('/ledger/orders', headers=hr, json={'serviceId': 'DEMO_S1', 'requestKey': 'demo-' + uuid.uuid4().hex}).status_code,
            'readonly reception.reply': c.post('/handoffs/DEMO_HUMAN/reply', headers=hr, json={'text':'x','clientId':'demo-'+uuid.uuid4().hex,'version':0}).status_code,
            'front_desk masterdata.import': c.post('/master-data/import', headers=hf, json={}).status_code,
            'staff handoffs': c.get('/handoffs', headers=he).status_code,
            'customer analytics': c.get('/analytics/overview', headers=hc).status_code,
        }
        assert all(v == 403 for v in checks.values()), checks
        return checks
    step('permission boundaries (403)', forbidden)

    report['finishedAt'] = datetime.now(timezone.utc).isoformat()
    report['seedSummary']['verifiedAt'] = report['finishedAt']
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('=== RESULT:', 'ALL PASS' if report['ok'] else 'HAS FAILURES', '->', OUT, '===', flush=True)
    return 0 if report['ok'] else 1

if __name__ == '__main__':
    sys.exit(main())
