from datetime import datetime

from sqlalchemy import func, select

from app.db import Session
from app.db.brief_demo import seed_brief_demo
from app.db.demo import seed_demo
from app.db.models import AppointmentWaitlist, LedgerOrder, LedgerPayment, Person
from conftest import auth

PATH = '/business-brief'


def grant(stores, role_code='store_manager'):
    with Session.begin() as session:
        manager = session.get(Person, 'M1')
        manager.data = {**manager.data, 'briefReadStores': stores}
        manager.role_code = role_code


def test_brief_scope_is_personal_tenant_limited_and_revocable(client):
    headers = auth(client, 'M1')
    for principal in ('E1', 'C1'):
        assert client.post(PATH, json={}, headers=auth(client, principal)).status_code == 403
    assert client.post(PATH, json={'store': 'H2'}, headers=headers).status_code == 422
    grant(['H2', 'H2', 'H3', 'missing'])
    brief = client.post(PATH, json={}, headers=headers).json()
    assert [r['id'] for r in brief['rows']] == ['H1', 'H2']
    assert not brief['complete'] and brief['totals'] is None
    assert '暂不合计' in brief['document']
    local = client.post(PATH, json={'scope': 'home'}, headers=headers).json()
    assert [r['id'] for r in local['rows']] == ['H1']
    assert local['complete']
    for stores, role in ((['H2'], 'front_desk'), (['H2'], 'readonly'), ([], 'store_manager')):
        grant(stores, role)
        brief = client.post(PATH, json={'scope': 'all'}, headers=headers).json()
        assert not brief['canCompareStores']
        assert [r['id'] for r in brief['rows']] == ['H1']


def test_brief_demo_amounts_and_permissions(client):
    seed_demo()
    seed_brief_demo()
    seed_brief_demo()
    headers = auth(client, 'DEMO_M1')
    response = client.post(PATH, json={'question': '昨天哪家店净收下降最多？出一页晨报'}, headers=headers)
    assert response.status_code == 200, response.text
    assert 'no-store' in response.headers['cache-control']
    report = response.json()
    assert report['date'] == '2027-02-28' and report['comparedTo'] == '2027-02-27'
    assert report['totals']['netFen'] == 900000
    assert report['totals']['deltaFen'] == -125000
    for question in ('昨天哪家店退款最多', '昨天哪家店收款最多'):
        ranked = client.post(PATH, json={'question': question}, headers=headers).json()
        assert '湖滨体验店' in ranked['answer'] and '最高' in ranked['answer']
    assert '湖滨体验店' in report['answer'] and '12.2%' in report['answer']
    assert '600.00 元' in report['document'] and '城西店' in report['document']
    with Session.begin() as session:
        assert session.scalar(select(func.count()).select_from(LedgerOrder)) == 4
        person = session.get(Person, 'DEMO_M1')
        person.data = {**person.data, 'briefReadStores': []}
    seed_brief_demo()
    refreshed = client.post(PATH, json={}, headers=headers).json()
    assert '城西店' not in refreshed['document']
    assert refreshed['totals']['netFen'] == 500000


def test_ledger_midnight_and_handover_read_only(client):
    with Session.begin() as session:
        stamp = datetime.fromisoformat('2027-02-27T16:00:00+00:00')
        session.add(LedgerOrder(id='bo', store='H1', amount_fen=101, created_at=stamp))
        session.flush()
        session.add(LedgerPayment(id='bp', store='H1', order_id='bo', amount_fen=101, created_at=stamp))
        session.add(AppointmentWaitlist(id='bq', store='H1', customer='C1', service_id='1',
                                        want_date='2027-03-02', status='waiting'))
    headers = auth(client, 'M1')
    report = client.post(PATH, json={'question': '昨天实收多少'}, headers=headers).json()
    assert '1.01 元' in report['answer'] and report['totals']['previousFen'] == 0
    result = client.post(PATH, json={'question': '列明天的候补，出交接单'}, headers=headers).json()
    assert result['kind'] == 'handover' and result['future']
    assert result['totals']['waiting'] == 1
    assert '候补 1 条' in result['document'] and 'C1' not in result['document']
    with Session() as session:
        assert session.get(AppointmentWaitlist, 'bq').status == 'waiting'
    for question in ('明天净收多少', '上周实收多少', '帮我预约以外的内容' * 30, '导出名单'):
        assert client.post(PATH, json={'question': question}, headers=headers).status_code == 422

