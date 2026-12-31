from app.db.brief_demo import seed_brief_demo
from app.db.demo import seed_demo
from app.services import booking
from conftest import auth


def test_growth_events_are_deduped_and_manager_can_read_funnel(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    manager = auth(client, 'DEMO_M1')
    created = client.post('/journey/campaigns', headers=manager, json={
        'confirmed': True, 'name': '周末活动', 'channel': 'store', 'versionLabel': 'V1',
        'service': 'DEMO_S2', 'costFen': 8800, 'days': 30, 'key': 'growth-test',
    })
    assert created.status_code == 200, created.text
    campaign = created.json()['id']
    payload = {'eventType': 'consult_started', 'campaignId': campaign,
               'sessionKey': 'synthetic-session', 'channel': 'store'}
    first = client.post('/growth/events', headers=manager, json=payload)
    second = client.post('/growth/events', headers=manager, json=payload)
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()['deduped'] is False and second.json()['deduped'] is True
    report = client.get('/growth/attribution', headers=manager)
    assert report.status_code == 200, report.text
    row = next(item for item in report.json()['items'] if item['campaignId'] == campaign)
    assert row['consultStarted'] == 1 and report.json()['localOnly'] is True


def test_growth_receipt_requires_platform_verification_for_accepted(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    manager = auth(client, 'DEMO_M1')
    created = client.post('/journey/campaigns', headers=manager, json={
        'confirmed': True, 'name': '回执活动', 'channel': 'store', 'versionLabel': 'V1',
        'service': 'DEMO_S2', 'costFen': 8800, 'days': 30, 'key': 'receipt-test',
    }).json()
    path = '/growth/campaigns/' + created['id'] + '/receipt'
    rejected = client.post(path, headers=manager, json={
        'confirmed': True, 'state': 'accepted', 'platform': 'store', 'note': '人工回填',
    })
    assert rejected.status_code == 422
    observed = client.post(path, headers=manager, json={
        'confirmed': True, 'state': 'unknown', 'platform': 'store', 'note': '等待核实',
    })
    assert observed.status_code == 200
    assert observed.json()['state'] == 'unknown'


def test_customer_cannot_read_growth_attribution(client):
    response = client.get('/growth/attribution', headers=auth(client, 'C1'))
    assert response.status_code == 403


def test_client_cannot_forge_server_fact_events(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    manager = auth(client, 'DEMO_M1')
    for event_type in ('arrived', 'completed', 'paid', 'refunded', 'appointment_confirmed'):
        response = client.post('/growth/events', headers=manager, json={'eventType': event_type})
        assert response.status_code == 403, (event_type, response.text)


def test_accepted_receipt_cannot_be_self_attested_and_frontdesk_cannot_write(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    manager = auth(client, 'DEMO_M1')
    created = client.post('/journey/campaigns', headers=manager, json={
        'confirmed': True, 'name': '安全活动', 'channel': 'store', 'versionLabel': 'V1',
        'service': 'DEMO_S2', 'costFen': 8800, 'days': 30, 'key': 'security-receipt-test',
    }).json()
    path = '/growth/campaigns/' + created['id'] + '/receipt'
    accepted = client.post(path, headers=manager, json={
        'confirmed': True, 'state': 'accepted', 'platform': 'store', 'platformVerified': True,
    })
    assert accepted.status_code == 422
    assert client.post(path, headers=auth(client, 'DEMO_F1'), json={
        'confirmed': True, 'state': 'unknown', 'platform': 'store',
    }).status_code == 403


def test_campaign_filter_returns_only_requested_campaign(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    manager = auth(client, 'DEMO_M1')
    ids = []
    for key in ('filter-a', 'filter-b'):
        ids.append(client.post('/journey/campaigns', headers=manager, json={
            'confirmed': True, 'name': key, 'channel': 'store', 'versionLabel': 'V1',
            'service': 'DEMO_S2', 'costFen': 8800, 'days': 30, 'key': key,
        }).json()['id'])
    for campaign_id in ids:
        client.post('/growth/events', headers=manager, json={
            'eventType': 'consult_started', 'campaignId': campaign_id,
            'sessionKey': 'filter-' + campaign_id, 'channel': 'store',
        })
    report = client.get('/growth/attribution?campaignId=' + ids[0], headers=manager)
    assert report.status_code == 200
    rows = report.json()['items']
    assert {row['campaignId'] for row in rows} == {ids[0]}
