from datetime import datetime, timedelta
from sqlalchemy import select, func
from app.db import Session
from app.db.models import (Appointment, Dashboard, Event, FollowUpTask, LedgerOrder,
                           LedgerPayment, LedgerRefund, MarketingContent, Person, Quote,
                           Task, WorkflowRun)
from app.services import analytics
from conftest import auth


def front_desk(client, pid='P6FD1'):
    with Session.begin() as s:
        if s.get(Person, pid) is None:
            s.add(Person(id=pid, store='H1', name='前台小周', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
    return auth(client, pid)


def counts():
    models = (Appointment, Task, FollowUpTask, LedgerOrder, MarketingContent, WorkflowRun, Dashboard)
    with Session() as s:
        return {m.__name__: s.scalar(select(func.count()).select_from(m)) for m in models}


def make_appointment(aid, customer, status, start_text, minutes=60):
    start = datetime.fromisoformat(start_text)
    end = start + timedelta(minutes=minutes)
    with Session.begin() as s:
        s.add(Quote(id='Q6-' + aid, actor='M1', store='H1', customer=customer, task=None, version=1,
                    data={'customer': customer}, expires=datetime.fromisoformat('2027-03-02T10:00:00+08:00')))
        s.flush()
        values = dict(id=aid, quote='Q6-' + aid, store='H1', actor='M1', customer=customer, staff='E1',
                      bed='B1', start=start, end=end,
                      data={'customer': customer, 'customerName': '林知夏', 'service': '1',
                            'serviceName': '水光沁润补水护理', 'staff': 'E1', 'staffName': '苏棠',
                            'bed': 'B1', 'start': start.isoformat(), 'end': end.isoformat(),
                            'priceFen': 39800, 'minutes': minutes},
                      status=status, revision=1)
        if status == 'completed':
            values['service_started_at'] = start
            values['service_completed_at'] = end
        s.add(Appointment(**values))
    return aid


def test_overview_metrics_and_scope(client):
    h = auth(client, 'M1')
    base_resp = client.get('/analytics/overview', headers=h)
    assert base_resp.status_code == 200, base_resp.text
    base = base_resp.json()
    with Session() as s:
        customers = s.scalar(select(func.count()).select_from(Person).where(
            Person.store == 'H1', Person.role == 'customer', Person.active.is_(True)))
    assert base['store'] == 'H1'
    assert base['from'] == '2027-01-31' and base['to'] == '2027-03-01'
    bm = base['metrics']
    assert bm['ordersCount'] == 0 and bm['paidFen'] == 0 and bm['refundedFen'] == 0 and bm['netFen'] == 0
    assert bm['appointmentsTotal'] == 0 and bm['appointmentsScheduled'] == 0
    assert bm['customersTotal'] == customers and bm['customersNone'] == customers and bm['customersOk'] == 0
    assert bm['contentsTotal'] == 0 and bm['publishRecordsTotal'] == 0 and bm['workflowRunsTotal'] == 0
    order = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'ov-ord'})
    assert order.status_code == 200, order.text
    oid = order.json()['id']
    pay = client.post('/ledger/orders/' + oid + '/payments', headers=h,
                      json={'amountFen': 10000, 'channel': 'cash', 'voucher': 'OV-1', 'requestKey': 'ov-pay'})
    assert pay.status_code == 200, pay.text
    refund = client.post('/ledger/orders/' + oid + '/refunds', headers=h,
                         json={'amountFen': 4000, 'reason': '部分退款', 'requestKey': 'ov-ref'})
    assert refund.status_code == 200, refund.text
    make_appointment('HXP6T1', 'C1', 'scheduled', '2027-02-10T10:00:00+08:00')
    content = client.post('/marketing/contents', headers=h, json={
        'template': 'festival', 'channel': 'xiaohongshu', 'title': '节日放松',
        'body': '来店做一段舒缓护理。', 'requestKey': 'ov-c1'})
    assert content.status_code == 200, content.text
    cid = content.json()['id']
    approved = client.post('/marketing/contents/' + cid + '/approve', headers=h, json={})
    assert approved.status_code == 200, approved.text
    record = client.post('/marketing/publish-records', headers=h, json={
        'contentId': cid, 'platform': 'xiaohongshu', 'publishedAt': '2027-03-01 10:30',
        'requestKey': 'ov-pr'})
    assert record.status_code == 200, record.text
    agent = client.post('/agents', headers=h, json={
        'name': '概览智能体', 'kind': 'custom', 'actions': ['reply_customer'], 'requestKey': 'ov-ag'})
    assert agent.status_code == 200, agent.text
    wf = client.post('/workflows', headers=h, json={
        'name': '概览流程',
        'nodes': [{'id': 't1', 'type': 'trigger', 'label': '触发'},
                  {'id': 'r1', 'type': 'reply', 'label': '回复', 'text': '您好，已收到咨询。'}],
        'edges': [{'from': 't1', 'to': 'r1'}],
        'requestKey': 'ov-wf'})
    assert wf.status_code == 200, wf.text
    wid = wf.json()['id']
    assert client.post('/workflows/' + wid + '/publish', headers=h, json={}).status_code == 200
    run = client.post('/workflows/' + wid + '/runs', headers=h, json={'input': {'x': 1}, 'requestKey': 'ov-run'})
    assert run.status_code == 200, run.text
    before_counts = counts()
    with Session() as s:
        events_before = s.scalar(select(func.count()).select_from(Event))
    out = client.get('/analytics/overview', headers=h).json()
    trend = client.get('/analytics/trends', headers=h)
    assert trend.status_code == 200, trend.text
    metrics = out['metrics']
    assert metrics['ordersCount'] == 1 and metrics['paidFen'] == 10000
    assert metrics['refundedFen'] == 4000 and metrics['netFen'] == 6000
    assert metrics['appointmentsTotal'] == 1 and metrics['appointmentsScheduled'] == 1
    assert metrics['appointmentsArrived'] == 0 and metrics['appointmentsCompleted'] == 0
    assert metrics['customersTotal'] == customers and metrics['customersNone'] == customers
    assert metrics['contentsTotal'] == 1 and metrics['contentsApproved'] == 1 and metrics['contentsDraft'] == 0
    assert metrics['contentsArchived'] == 0
    assert metrics['publishRecordsTotal'] == 1 and metrics['workflowRunsTotal'] == 1
    assert out['details']['ledger'] == {'ordersCount': 1, 'paidFen': 10000, 'refundedFen': 4000, 'netFen': 6000}
    assert out['details']['appointments']['total'] == 1
    assert out['details']['workflow'] == {'runsTotal': 1}
    assert trend.json()['totals']['paidFen'] == 10000
    assert counts() == before_counts
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Event)) == events_before
    customer = auth(client, 'C1')
    staff = auth(client, 'E1')
    assert client.get('/analytics/overview', headers=customer).status_code == 403
    assert client.get('/analytics/overview', headers=staff).status_code == 403
    fd = front_desk(client, 'P6FD1')
    me = client.get('/me', headers=fd).json()
    assert 'analytics.view' in me['permissions'] and 'analytics.manage' not in me['permissions']
    assert client.get('/analytics/overview', headers=fd).status_code == 200
    other = auth(client, 'MH2')
    other_out = client.get('/analytics/overview', headers=other)
    assert other_out.status_code == 200
    ojson = other_out.json()
    assert ojson['store'] == 'H2' and ojson['metrics']['ordersCount'] == 0 and ojson['metrics']['paidFen'] == 0


def test_trends_range_grouping_and_validation(client):
    h = auth(client, 'M1')
    o1 = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'tr-ord-1'})
    assert o1.status_code == 200, o1.text
    o1 = o1.json()
    pay1 = client.post('/ledger/orders/' + o1['id'] + '/payments', headers=h,
                       json={'amountFen': 10000, 'voucher': 'TR-1', 'requestKey': 'tr-pay-1'})
    assert pay1.status_code == 200, pay1.text
    pay1 = pay1.json()
    ref1 = client.post('/ledger/orders/' + o1['id'] + '/refunds', headers=h,
                       json={'amountFen': 4000, 'reason': '部分退款', 'requestKey': 'tr-ref-1'})
    assert ref1.status_code == 200, ref1.text
    ref1 = ref1.json()
    o2 = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'tr-ord-2'})
    assert o2.status_code == 200, o2.text
    o2 = o2.json()
    pay2 = client.post('/ledger/orders/' + o2['id'] + '/payments', headers=h,
                       json={'amountFen': 5000, 'voucher': 'TR-2', 'requestKey': 'tr-pay-2'})
    assert pay2.status_code == 200, pay2.text
    pay2 = pay2.json()
    def stamp(text):
        return datetime.fromisoformat(text)
    with Session.begin() as s:
        s.get(LedgerOrder, o1['id']).created_at = stamp('2027-02-10T10:00:00+08:00')
        s.get(LedgerPayment, pay1['payment']['id']).created_at = stamp('2027-02-10T11:00:00+08:00')
        s.get(LedgerRefund, ref1['refund']['id']).created_at = stamp('2027-02-11T09:00:00+08:00')
        s.get(LedgerOrder, o2['id']).created_at = stamp('2027-02-12T10:00:00+08:00')
        s.get(LedgerPayment, pay2['payment']['id']).created_at = stamp('2027-02-12T10:30:00+08:00')
    make_appointment('HXP6T2', 'C1', 'completed', '2027-02-11T14:00:00+08:00')
    default = client.get('/analytics/trends', headers=h)
    assert default.status_code == 200, default.text
    data = default.json()
    assert data['from'] == '2027-01-31' and data['to'] == '2027-03-01' and data['days'] == 30 and len(data['daily']) == 30
    assert data['daily'][0]['date'] == '2027-01-31' and data['daily'][-1]['date'] == '2027-03-01'
    assert data['daily'][0]['paidFen'] == 0
    assert data['totals'] == {'ordersCount': 2, 'paidFen': 15000, 'refundedFen': 4000, 'netFen': 11000, 'appointmentsTotal': 1, 'appointmentsCompleted': 1}
    ranged = client.get('/analytics/trends', headers=h, params={'from': '2027-02-10', 'to': '2027-02-12'}).json()
    assert ranged['days'] == 3 and [x['date'] for x in ranged['daily']] == ['2027-02-10', '2027-02-11', '2027-02-12']
    d10, d11, d12 = ranged['daily']
    assert d10 == {'date': '2027-02-10', 'ordersCount': 1, 'paidFen': 10000, 'refundedFen': 0, 'netFen': 10000, 'appointmentsTotal': 0, 'appointmentsCompleted': 0}
    assert d11 == {'date': '2027-02-11', 'ordersCount': 0, 'paidFen': 0, 'refundedFen': 4000, 'netFen': -4000, 'appointmentsTotal': 1, 'appointmentsCompleted': 1}
    assert d12 == {'date': '2027-02-12', 'ordersCount': 1, 'paidFen': 5000, 'refundedFen': 0, 'netFen': 5000, 'appointmentsTotal': 0, 'appointmentsCompleted': 0}
    padded = client.get('/analytics/trends', headers=h, params={'from': '2027-02-08', 'to': '2027-02-13'}).json()
    assert padded['days'] == 6
    assert [x['date'] for x in padded['daily']] == ['2027-02-08', '2027-02-09', '2027-02-10', '2027-02-11', '2027-02-12', '2027-02-13']
    assert padded['daily'][0]['ordersCount'] == 0 and padded['daily'][0]['paidFen'] == 0
    assert padded['totals']['paidFen'] == 15000
    reversed_range = client.get('/analytics/trends', headers=h, params={'from': '2027-03-02', 'to': '2027-03-01'})
    assert reversed_range.status_code == 422
    assert reversed_range.json()['detail']['code'] == 'INVALID_RANGE'
    invalid_day = client.get('/analytics/trends', headers=h, params={'from': '2027-02-30', 'to': '2027-03-01'})
    assert invalid_day.status_code == 422 and invalid_day.json()['detail']['code'] == 'INVALID_RANGE'
    too_long = client.get('/analytics/trends', headers=h, params={'from': '2026-12-01', 'to': '2027-03-01'})
    assert too_long.status_code == 422 and too_long.json()['detail']['code'] == 'TOO_LONG'
    edge = client.get('/analytics/trends', headers=h, params={'from': '2026-12-02', 'to': '2027-03-01'})
    assert edge.status_code == 200 and edge.json()['days'] == 90
    customer = auth(client, 'C1')
    staff = auth(client, 'E1')
    assert client.get('/analytics/trends', headers=customer).status_code == 403
    assert client.get('/analytics/trends', headers=staff).status_code == 403
    fd = front_desk(client, 'P6FD2')
    assert client.get('/analytics/trends', headers=fd).status_code == 200
    other = auth(client, 'MH2')
    other_trend = client.get('/analytics/trends', headers=other)
    assert other_trend.status_code == 200 and other_trend.json()['totals']['paidFen'] == 0


def test_dashboard_lifecycle_snapshot_and_permissions(client):
    h = auth(client, 'M1')
    payload = {'name': '经营看板', 'cards': [{'metric': 'netFen'}, {'metric': 'ordersCount', 'title': '订单量', 'order': 2}], 'requestKey': 'db-1'}
    r = client.post('/dashboards', headers=h, json=payload)
    assert r.status_code == 200, r.text
    dash = r.json()
    assert dash['status'] == 'draft' and dash['version'] == 1 and dash['published'] is False
    assert dash['cards'] == [{'metric': 'netFen', 'title': '净额（分）', 'order': 0}, {'metric': 'ordersCount', 'title': '订单量', 'order': 2}]
    did = dash['id']
    replay = client.post('/dashboards', headers=h, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == did
    dup = client.post('/dashboards', headers=h, json={**payload, 'requestKey': 'db-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == did
    listing = client.get('/dashboards', headers=h)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [did]
    assert client.get('/dashboards', headers=h, params={'status': 'draft'}).json()[0]['id'] == did
    assert client.get('/dashboards/' + did, headers=h).json()['name'] == '经营看板'
    for i, bad_cards in enumerate(([{'metric': 'unknown'}], [{'metric': 'netFen'}, {'metric': 'netFen'}])):
        bad = client.post('/dashboards', headers=h, json={'name': '坏看板', 'cards': bad_cards, 'requestKey': 'db-bad-' + str(i)})
        assert bad.status_code == 422 and bad.json()['detail']['code'] == 'INVALID_DASHBOARD'
    bad_update = client.post('/dashboards/' + did + '/update', headers=h, json={'cards': [{'metric': 'ghost'}]})
    assert bad_update.status_code == 422 and bad_update.json()['detail']['code'] == 'INVALID_DASHBOARD'
    pub = client.post('/dashboards/' + did + '/publish', headers=h, json={'note': '首次发布'})
    assert pub.status_code == 200, pub.text
    out = pub.json()
    assert out['status'] == 'published' and out['version'] == 1 and out['published'] is True
    assert out['publishedVersion'] == 1 and out['publishedAt']
    original_cards = out['cards']
    with Session() as s:
        row = s.get(Dashboard, did)
        assert row.data['published']['cards'] == original_cards
        assert row.data['published']['version'] == 1
    upd = client.post('/dashboards/' + did + '/update', headers=h, json={'name': '经营看板 v2', 'cards': [{'metric': 'paidFen', 'title': '实收'}]})
    assert upd.status_code == 200, upd.text
    changed = upd.json()
    assert changed['status'] == 'draft' and changed['version'] == 1 and changed['published'] is True and changed['publishedVersion'] == 1
    assert changed['name'] == '经营看板 v2' and changed['cards'] == [{'metric': 'paidFen', 'title': '实收', 'order': 0}]
    with Session() as s:
        row = s.get(Dashboard, did)
        assert row.data['published']['cards'] == original_cards
        assert row.data['cards'] == changed['cards']
    pub2 = client.post('/dashboards/' + did + '/publish', headers=h, json={})
    assert pub2.status_code == 200 and pub2.json()['version'] == 2 and pub2.json()['publishedVersion'] == 2 and pub2.json()['status'] == 'published'
    with Session() as s:
        assert s.get(Dashboard, did).data['published']['cards'] == changed['cards']
    customer = auth(client, 'C1')
    staff = auth(client, 'E1')
    assert client.get('/dashboards', headers=customer).status_code == 403
    assert client.get('/dashboards', headers=staff).status_code == 403
    fd = front_desk(client, 'P6FD3')
    me = client.get('/me', headers=fd).json()
    assert 'analytics.view' in me['permissions'] and 'analytics.manage' not in me['permissions']
    assert client.get('/dashboards', headers=fd).status_code == 200
    assert client.get('/dashboards/' + did, headers=fd).status_code == 200
    assert client.post('/dashboards', headers=fd, json=payload).status_code == 403
    assert client.post('/dashboards/' + did + '/update', headers=fd, json={'name': '越权'}).status_code == 403
    assert client.post('/dashboards/' + did + '/publish', headers=fd, json={}).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/dashboards', headers=other).json() == []
    assert client.get('/dashboards/' + did, headers=other).status_code == 404
    assert client.post('/dashboards/' + did + '/update', headers=other, json={'name': '越店'}).status_code == 404
    with Session() as s:
        kinds = {row.kind for row in s.scalars(select(Event))}
        assert {'dashboard.created', 'dashboard.updated', 'dashboard.published'} <= kinds


def test_export_csv_and_side_effects(client):
    h = auth(client, 'M1')
    order = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'ex-ord'})
    assert order.status_code == 200, order.text
    order = order.json()
    pay = client.post('/ledger/orders/' + order['id'] + '/payments', headers=h,
                      json={'amountFen': 10000, 'voucher': 'EX-1', 'requestKey': 'ex-pay'})
    assert pay.status_code == 200, pay.text
    with Session() as s:
        customers = s.scalar(select(func.count()).select_from(Person).where(
            Person.store == 'H1', Person.role == 'customer', Person.active.is_(True)))
    tracked = (Appointment, Task, FollowUpTask, LedgerOrder, MarketingContent, WorkflowRun, Dashboard)
    def snapshot():
        with Session() as s:
            return {m.__name__: s.scalar(select(func.count()).select_from(m)) for m in tracked}
    before = snapshot()
    resp = client.post('/analytics/export', headers=h, json={})
    assert resp.status_code == 200, resp.text[:200]
    assert resp.headers['content-type'].startswith('text/csv')
    assert 'filename=' in resp.headers.get('content-disposition', '') and 'qiyu-analytics.csv' in resp.headers.get('content-disposition', '')
    assert resp.content.startswith(bytes([0xef, 0xbb, 0xbf]))
    text = resp.content.decode('utf-8-sig')
    lines = text.splitlines()
    assert lines[0] == 'metric,value'
    blank = lines.index('')
    metric_lines = lines[1:blank]
    metrics = dict(line.split(',', 1) for line in metric_lines)
    assert len(metrics) == len(analytics.METRIC_KEYS) == 22
    assert metrics['ordersCount'] == '1' and metrics['paidFen'] == '10000'
    assert metrics['refundedFen'] == '0' and metrics['netFen'] == '10000'
    assert metrics['customersTotal'] == str(customers)
    assert lines[blank + 1] == 'date,ordersCount,paidFen,refundedFen,netFen,appointmentsTotal,appointmentsCompleted'
    trend_rows = lines[blank + 2:]
    assert len(trend_rows) == 30
    assert trend_rows[0].startswith('2027-01-31,')
    assert trend_rows[-1] == '2027-03-01,1,10000,0,10000,0,0'
    ranged = client.post('/analytics/export', headers=h, json={'from': '2027-02-01', 'to': '2027-02-03'})
    assert ranged.status_code == 200
    rlines = ranged.content.decode('utf-8-sig').splitlines()
    rb = rlines.index('')
    rmetrics = dict(line.split(',', 1) for line in rlines[1:rb])
    assert rmetrics['ordersCount'] == '0' and rmetrics['paidFen'] == '0'
    rtrend = rlines[rb + 2:]
    assert len(rtrend) == 3 and rtrend[0].startswith('2027-02-01,') and rtrend[-1].startswith('2027-02-03,')
    invalid = client.post('/analytics/export', headers=h, json={'from': '2027-03-02', 'to': '2027-03-01'})
    assert invalid.status_code == 422 and invalid.json()['detail']['code'] == 'INVALID_RANGE'
    assert snapshot() == before
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Event).where(Event.kind == 'analytics.exported')) == 2
    customer = auth(client, 'C1')
    staff = auth(client, 'E1')
    assert client.post('/analytics/export', headers=customer, json={}).status_code == 403
    assert client.post('/analytics/export', headers=staff, json={}).status_code == 403
    fd = front_desk(client, 'P6FD4')
    fd_export = client.post('/analytics/export', headers=fd, json={})
    assert fd_export.status_code == 200
    assert fd_export.content.startswith(bytes([0xef, 0xbb, 0xbf]))
