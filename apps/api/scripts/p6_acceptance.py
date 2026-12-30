# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p6-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from app.main import app
from app.db import Session
from app.db.models import (Appointment, Dashboard, FollowUpTask, LedgerOrder, MarketingContent,
                           Person, Quote, Task, WorkflowRun)
from app.db.seed import seed

ZONE = timezone(timedelta(hours=8))


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def cleanup():
    with Session.begin() as s:
        s.execute(text('''DELETE FROM publish_records WHERE data->>'requestKey' LIKE 'p6-acc%' OR content_id IN (SELECT id FROM marketing_contents WHERE data->>'requestKey' LIKE 'p6-acc%')'''))
        s.execute(text('''DELETE FROM marketing_contents WHERE data->>'requestKey' LIKE 'p6-acc%' '''))
        s.execute(text('''DELETE FROM workflow_runs WHERE data->>'requestKey' LIKE 'p6-acc%' OR workflow_id IN (SELECT id FROM workflows WHERE data->>'requestKey' LIKE 'p6-acc%')'''))
        s.execute(text('''DELETE FROM workflows WHERE data->>'requestKey' LIKE 'p6-acc%' '''))
        s.execute(text('''DELETE FROM agent_profiles WHERE data->>'requestKey' LIKE 'p6-acc%' '''))
        s.execute(text('''DELETE FROM ledger_refunds WHERE order_id IN (SELECT id FROM ledger_orders WHERE data->>'requestKey' LIKE 'p6-acc%')'''))
        s.execute(text('''DELETE FROM ledger_payments WHERE order_id IN (SELECT id FROM ledger_orders WHERE data->>'requestKey' LIKE 'p6-acc%')'''))
        s.execute(text('''DELETE FROM ledger_orders WHERE data->>'requestKey' LIKE 'p6-acc%' '''))
        s.execute(text('''DELETE FROM dashboards WHERE data->>'requestKey' LIKE 'p6-acc%' '''))
        s.execute(text('''DELETE FROM appointments WHERE id LIKE 'HXP6ACC%' '''))
        s.execute(text('''DELETE FROM quotes WHERE id LIKE 'QP6ACC%' '''))


def ensure_people():
    with Session.begin() as s:
        fd = s.get(Person, 'P6_F1')
        if fd is None:
            s.add(Person(id='P6_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            fd.role_code = 'front_desk'
            fd.active = True
        c = s.get(Person, 'P6_ACC_C')
        if c is None:
            s.add(Person(id='P6_ACC_C', store='H1', name='验收顾客', role='customer', can_book=False,
                         data={'balanceFen': 0, 'cards': []}))


def counts():
    models = (Appointment, Task, FollowUpTask, LedgerOrder, MarketingContent, WorkflowRun, Dashboard)
    with Session() as s:
        return {m.__name__: s.scalar(select(func.count()).select_from(m)) for m in models}


def main():
    seed()
    cleanup()
    ensure_people()
    client = TestClient(app)
    h = login(client, 'M1')
    f = login(client, 'P6_F1')
    c = login(client, 'C1')
    e = login(client, 'E1')
    other = login(client, 'MH2')
    today = datetime.now(timezone.utc).astimezone(ZONE).date()

    before_resp = client.get('/analytics/overview', headers=h)
    assert before_resp.status_code == 200, before_resp.text
    before = before_resp.json()['metrics']
    assert before_resp.json()['store'] == 'H1'

    order = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'p6-acc-ord'})
    assert order.status_code == 200, order.text
    oid = order.json()['id']
    pay = client.post('/ledger/orders/' + oid + '/payments', headers=h,
                      json={'amountFen': 10000, 'channel': 'cash', 'voucher': 'P6A-V1', 'requestKey': 'p6-acc-pay1'})
    assert pay.status_code == 200, pay.text
    refund = client.post('/ledger/orders/' + oid + '/refunds', headers=h,
                         json={'amountFen': 4000, 'reason': '验收部分退款', 'requestKey': 'p6-acc-ref1'})
    assert refund.status_code == 200, refund.text
    assert refund.json()['order']['status'] == 'partial_refund'

    content = client.post('/marketing/contents', headers=h, json={
        'template': 'festival', 'channel': 'xiaohongshu', 'title': '验收节日放松',
        'body': '来店做一段舒缓护理。', 'requestKey': 'p6-acc-c1'})
    assert content.status_code == 200, content.text
    cid = content.json()['id']
    approved = client.post('/marketing/contents/' + cid + '/approve', headers=h, json={'note': '验收通过'})
    assert approved.status_code == 200, approved.text
    record = client.post('/marketing/publish-records', headers=h, json={
        'contentId': cid, 'platform': 'xiaohongshu', 'publishedAt': today.isoformat() + ' 12:00',
        'link': 'https://example.invalid/p6-acc', 'requestKey': 'p6-acc-pr1'})
    assert record.status_code == 200, record.text

    agent = client.post('/agents', headers=h, json={
        'name': '验收经营智能体', 'kind': 'custom', 'actions': ['reply_customer'], 'requestKey': 'p6-acc-ag'})
    assert agent.status_code == 200, agent.text
    wf = client.post('/workflows', headers=h, json={
        'name': '验收经营流程',
        'nodes': [{'id': 't1', 'type': 'trigger', 'label': '触发'},
                  {'id': 'r1', 'type': 'reply', 'label': '回复', 'text': '您好，已记录您的咨询。'}],
        'edges': [{'from': 't1', 'to': 'r1'}],
        'requestKey': 'p6-acc-wf'})
    assert wf.status_code == 200, wf.text
    wid = wf.json()['id']
    assert client.post('/workflows/' + wid + '/publish', headers=h, json={'note': '验收发布'}).status_code == 200
    run = client.post('/workflows/' + wid + '/runs', headers=h, json={'input': {'source': 'p6-acc'}, 'requestKey': 'p6-acc-run1'})
    assert run.status_code == 200, run.text
    assert run.json()['status'] == 'completed'

    start = datetime.fromisoformat(today.isoformat() + 'T12:00:00+08:00')
    end = start + timedelta(minutes=30)
    with Session.begin() as s:
        s.add(Quote(id='QP6ACC0000000001', actor='M1', store='H1', customer='P6_ACC_C', task=None, version=1,
                    data={'customer': 'P6_ACC_C'}, expires=datetime.now(timezone.utc) + timedelta(days=1)))
        s.flush()
        s.add(Appointment(id='HXP6ACC000000001', quote='QP6ACC0000000001', store='H1', actor='M1',
                          customer='P6_ACC_C', staff='E1', bed='P6-BED', start=start, end=end,
                          data={'customer': 'P6_ACC_C', 'service': '1', 'serviceName': '水光沁润补水护理',
                                'staff': 'E1', 'staffName': '苏棠', 'bed': 'P6-BED'},
                          status='scheduled', revision=1))

    c_before = counts()
    after_resp = client.get('/analytics/overview', headers=h)
    assert after_resp.status_code == 200, after_resp.text
    after = after_resp.json()['metrics']
    assert after['ordersCount'] == before['ordersCount'] + 1
    assert after['paidFen'] == before['paidFen'] + 10000
    assert after['refundedFen'] == before['refundedFen'] + 4000
    assert after['netFen'] == before['netFen'] + 6000
    assert after['contentsTotal'] == before['contentsTotal'] + 1
    assert after['contentsApproved'] == before['contentsApproved'] + 1
    assert after['publishRecordsTotal'] == before['publishRecordsTotal'] + 1
    assert after['workflowRunsTotal'] == before['workflowRunsTotal'] + 1
    assert after['appointmentsTotal'] == before['appointmentsTotal'] + 1
    assert after['appointmentsScheduled'] == before['appointmentsScheduled'] + 1

    trends_resp = client.get('/analytics/trends', headers=h)
    assert trends_resp.status_code == 200, trends_resp.text
    trend = trends_resp.json()
    assert trend['to'] == today.isoformat()
    assert trend['days'] == 30 and len(trend['daily']) == 30
    assert trend['daily'][-1]['date'] == today.isoformat()
    assert trend['totals']['paidFen'] == after['paidFen']
    assert trend['totals']['refundedFen'] == after['refundedFen']
    assert trend['totals']['ordersCount'] == after['ordersCount']
    assert trend['totals']['appointmentsTotal'] == after['appointmentsTotal']
    assert sum(x['paidFen'] for x in trend['daily']) == trend['totals']['paidFen']
    ranged = client.get('/analytics/trends', headers=h, params={'from': (today - timedelta(days=2)).isoformat(), 'to': today.isoformat()})
    assert ranged.status_code == 200 and ranged.json()['days'] == 3
    bad_range = client.get('/analytics/trends', headers=h, params={'from': today.isoformat(), 'to': (today - timedelta(days=1)).isoformat()})
    assert bad_range.status_code == 422 and bad_range.json()['detail']['code'] == 'INVALID_RANGE'
    too_long = client.get('/analytics/trends', headers=h, params={'from': (today - timedelta(days=90)).isoformat(), 'to': today.isoformat()})
    assert too_long.status_code == 422 and too_long.json()['detail']['code'] == 'TOO_LONG'
    edge = client.get('/analytics/trends', headers=h, params={'from': (today - timedelta(days=89)).isoformat(), 'to': today.isoformat()})
    assert edge.status_code == 200 and edge.json()['days'] == 90
    assert counts() == c_before

    dash_payload = {'name': '验收经营看板', 'cards': [{'metric': 'netFen'}, {'metric': 'ordersCount', 'title': '订单量'}], 'requestKey': 'p6-acc-db'}
    dresp = client.post('/dashboards', headers=h, json=dash_payload)
    assert dresp.status_code == 200, dresp.text
    dash = dresp.json()
    did = dash['id']
    assert dash['status'] == 'draft' and dash['version'] == 1 and dash['published'] is False
    assert dash['cards'][0] == {'metric': 'netFen', 'title': '净额（分）', 'order': 0}
    assert dash['cards'][1]['title'] == '订单量'
    replay = client.post('/dashboards', headers=h, json=dash_payload)
    assert replay.status_code == 200 and replay.json()['id'] == did
    bad_card = client.post('/dashboards', headers=h, json={'name': '坏看板', 'cards': [{'metric': 'nope'}], 'requestKey': 'p6-acc-db-bad'})
    assert bad_card.status_code == 422 and bad_card.json()['detail']['code'] == 'INVALID_DASHBOARD'
    pub_resp = client.post('/dashboards/' + did + '/publish', headers=h, json={'note': '验收发布'})
    assert pub_resp.status_code == 200, pub_resp.text
    assert pub_resp.json()['status'] == 'published' and pub_resp.json()['version'] == 1 and pub_resp.json()['publishedVersion'] == 1
    upd_resp = client.post('/dashboards/' + did + '/update', headers=h, json={'name': '验收经营看板 v2', 'cards': [{'metric': 'paidFen', 'title': '实收'}], 'note': '修改草稿'})
    assert upd_resp.status_code == 200, upd_resp.text
    changed = upd_resp.json()
    assert changed['status'] == 'draft' and changed['version'] == 1 and changed['published'] is True and changed['publishedVersion'] == 1
    pub2 = client.post('/dashboards/' + did + '/publish', headers=h, json={})
    assert pub2.status_code == 200 and pub2.json()['version'] == 2 and pub2.json()['publishedVersion'] == 2, pub2.text
    assert client.get('/dashboards', headers=f).status_code == 200
    assert client.get('/dashboards/' + did, headers=f).status_code == 200
    assert client.get('/dashboards', headers=c).status_code == 403
    assert client.get('/dashboards', headers=e).status_code == 403
    assert client.post('/dashboards', headers=f, json={**dash_payload, 'requestKey': 'p6-acc-db-fd'}).status_code == 403
    assert client.get('/dashboards/' + did, headers=other).status_code == 404

    export_resp = client.post('/analytics/export', headers=h, json={})
    assert export_resp.status_code == 200, export_resp.text[:200]
    assert export_resp.headers['content-type'].startswith('text/csv')
    assert export_resp.content.startswith(bytes([0xef, 0xbb, 0xbf]))
    text_body = export_resp.content.decode('utf-8-sig')
    lines = text_body.splitlines()
    assert lines[0] == 'metric,value'
    blank = lines.index('')
    metric_rows = dict(line.split(',', 1) for line in lines[1:blank])
    assert metric_rows['paidFen'] == str(after['paidFen'])
    assert metric_rows['ordersCount'] == str(after['ordersCount'])
    assert metric_rows['netFen'] == str(after['netFen'])
    assert metric_rows['workflowRunsTotal'] == str(after['workflowRunsTotal'])
    assert lines[blank + 1] == 'date,ordersCount,paidFen,refundedFen,netFen,appointmentsTotal,appointmentsCompleted'
    trend_rows = lines[blank + 2:]
    assert len(trend_rows) == 30
    assert trend_rows[-1].startswith(today.isoformat() + ',')
    ranged_export = client.post('/analytics/export', headers=h, json={'from': (today - timedelta(days=2)).isoformat(), 'to': today.isoformat()})
    assert ranged_export.status_code == 200
    rlines = ranged_export.content.decode('utf-8-sig').splitlines()
    rb = rlines.index('')
    rrows = rlines[rb + 2:]
    assert len(rrows) == 3 and rrows[0].startswith((today - timedelta(days=2)).isoformat() + ',')
    bad_export = client.post('/analytics/export', headers=h, json={'from': today.isoformat(), 'to': (today - timedelta(days=1)).isoformat()})
    assert bad_export.status_code == 422 and bad_export.json()['detail']['code'] == 'INVALID_RANGE'
    assert client.post('/analytics/export', headers=c, json={}).status_code == 403
    assert client.post('/analytics/export', headers=e, json={}).status_code == 403
    fd_export = client.post('/analytics/export', headers=f, json={})
    assert fd_export.status_code == 200 and fd_export.content.startswith(bytes([0xef, 0xbb, 0xbf]))

    summary = {
        'ok': True,
        'overview': {'ordersCount': after['ordersCount'], 'paidFen': after['paidFen'],
                     'refundedFen': after['refundedFen'], 'netFen': after['netFen'],
                     'appointmentsTotal': after['appointmentsTotal'],
                     'contentsTotal': after['contentsTotal'], 'contentsApproved': after['contentsApproved'],
                     'publishRecordsTotal': after['publishRecordsTotal'],
                     'workflowRunsTotal': after['workflowRunsTotal']},
        'deltas': {'ordersCount': after['ordersCount'] - before['ordersCount'],
                   'paidFen': after['paidFen'] - before['paidFen'],
                   'refundedFen': after['refundedFen'] - before['refundedFen'],
                   'netFen': after['netFen'] - before['netFen'],
                   'appointmentsTotal': after['appointmentsTotal'] - before['appointmentsTotal'],
                   'contentsTotal': after['contentsTotal'] - before['contentsTotal'],
                   'publishRecordsTotal': after['publishRecordsTotal'] - before['publishRecordsTotal'],
                   'workflowRunsTotal': after['workflowRunsTotal'] - before['workflowRunsTotal']},
        'trends': {'from': trend['from'], 'to': trend['to'], 'days': trend['days'],
                   'totals': trend['totals']},
        'dashboard': {'id': did, 'name': changed['name'], 'statusAfterUpdate': changed['status'],
                      'publishedVersionAfterUpdate': changed['publishedVersion'],
                      'versionAfterSecondPublish': pub2.json()['version']},
        'export': {'bytes': len(export_resp.content), 'metricRows': len(metric_rows),
                   'trendRows': len(trend_rows), 'frontDeskStatus': fd_export.status_code},
        'permissions': {'customerListStatus': 403, 'staffListStatus': 403,
                        'frontDeskListStatus': 200, 'frontDeskCreateStatus': 403,
                        'customerExportStatus': 403, 'staffExportStatus': 403,
                        'crossStoreDashboardStatus': 404},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
