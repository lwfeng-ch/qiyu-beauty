"""Only synthetic accounts, locally generated video and in-process HTTP transports."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from sqlalchemy import select

from app.db import Session
from app.db.models import Account, Person, Service
from app.db.operations import OperationRecord
from app.db.publishing import PublishAsset, PublishGrant, PublishReview
from app.services import accounts, distribution, publish_storage
from conftest import auth

BASE = '/publishing/distribution'


@pytest.fixture(autouse=True)
def isolate_platform(monkeypatch):
    # Keep password sessions on the same clock as identity and publishing.
    monkeypatch.setattr('app.services.booking.now', distribution.now)
    monkeypatch.delenv('QIYU_DOUYIN_LIVE', raising=False)
    monkeypatch.delenv('QIYU_DOUYIN_ACCOUNTS', raising=False)

    def forbidden():
        pytest.fail('unplanned outbound request')

    monkeypatch.setattr(distribution, '_client', forbidden)


def _session(actor='M1'):
    with Session.begin() as session:
        person = session.get(Person, actor)
        session.add(Account(id='test-' + actor, username='test-' + actor, actor=actor,
                            password_hash='disabled', must_change_password=False,
                            password_changed_at=distribution.now()))
        token = accounts.session(session, person)['token']
    return {'Authorization': 'Bearer ' + token}


def _config(monkeypatch, **changes):
    config = dict(account='虚构门店签约号', openId='fiction-open-1234', agreementId='demo-agreement',
                  accessToken='act.fictional-only', scopes=['video.create.bind', 'posting.behavior'],
                  expiresAt=(distribution.now() + timedelta(hours=1)).isoformat())
    monkeypatch.setenv('QIYU_DOUYIN_LIVE', '1')
    monkeypatch.setenv('QIYU_DOUYIN_ACCOUNTS', json.dumps({'H1': {**config, **changes}}))


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv('DEV_LOGIN', 'false')
    _config(monkeypatch)
    return _session()


@pytest.fixture
def work(client, live, tmp_path):
    path = tmp_path / 'test.mp4'
    subprocess.run([get_ffmpeg_exe(), '-v', 'error', '-f', 'lavfi', '-i',
                    'color=c=pink:s=32x32:d=0.2', '-an', '-y', str(path)], timeout=20, check=True)
    asset = client.post('/publishing/assets', content=path.read_bytes(),
                        headers={**live, 'X-Filename': 'test.mp4'}).json()
    offer = client.get('/publishing/studio/catalog', headers=live).json()[0]
    return client.post('/publishing/works', headers=live, json={
        'expectedVersion': 0, 'title': '到店指南', 'caption': '体验护理 #栖屿',
        'assetIds': [asset['id']], 'channels': ['dy'], 'offer': offer,
    }).json()


def _review(client, headers, work):
    result = client.post(BASE + '/reviews', headers=headers, json={
        'workId': work['id'], 'version': work['version'],
    })
    assert result.status_code == 200, result.text
    assert 'fictional-only' not in result.text and 'fiction-open' not in result.text
    return BASE + '/' + result.json()['reviewId']


def _reply(code=0, **data):
    return httpx.Response(200, json={
        'data': {'error_code': code, **data}, 'extra': {'error_code': code},
    })


def _transport(monkeypatch, *replies):
    requests = []

    def handle(request):
        assert request.method == 'POST' and request.url.host == 'open.douyin.com'
        assert request.url.scheme == 'https' and request.url.params['open_id'] == 'fiction-open-1234'
        assert request.headers['access-token'] == 'act.fictional-only'
        reply = replies[len(requests)]
        requests.append(request)
        if isinstance(reply, Exception):
            raise reply
        return reply() if callable(reply) else reply

    monkeypatch.setattr(distribution, '_client', lambda: httpx.Client(transport=httpx.MockTransport(handle)))
    return requests


def _upload():
    return _reply(video={'video_id': '@upload-video'})


def test_closed_by_default_and_credential_guards(client, monkeypatch):
    development = auth(client, 'M1')
    for actor in ['M2', 'E1', 'C1', 'MH2']:
        assert client.get(BASE, headers=auth(client, actor)).status_code == 403
    assert not client.get(BASE, headers=development).json()['ready']
    _config(monkeypatch)
    assert not client.get(BASE, headers=development).json()['ready']
    headers = _session()
    monkeypatch.setenv('DEV_LOGIN', 'false')
    for bad in [{'expiresAt': distribution.now().isoformat()}, {'agreementId': ''},
                {'accessToken': 'invalid'}, {'scopes': ['posting.behavior']}]:
        _config(monkeypatch, **bad)
        assert not client.get(BASE, headers=headers).json()['ready']
        assert client.post(BASE + '/reviews', headers=headers,
                           json={'workId': 'unknown', 'version': 1}).status_code == 403
    monkeypatch.setenv('QIYU_DOUYIN_ACCOUNTS', '[]')
    assert not client.get(BASE, headers=headers).json()['ready']


def test_confirm_once_query_exact_item_and_manual_separation(client, monkeypatch, live, work):
    url = _review(client, live, work)
    competitor = _review(client, live, work)
    for body in [{'confirm': 'true'}, {'confirm': 1}, {'confirm': False},
                 {'confirm': True, 'store': 'H2'}, {'confirm': True, 'accessToken': 'bad'}]:
        assert client.post(url + '/confirm', headers=live, json=body).status_code == 422
    requests = _transport(monkeypatch, _upload(), _reply(item_id='@receipt', video_id='123456'),
                          _reply(list=[{'item_id': '@wrong', 'video_id': '123456'}]),
                          _reply(list=[{'item_id': '@receipt', 'video_id': '123456', 'video_status': 5}]),
                          httpx.ReadTimeout('do not expose'))
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(url + '/confirm', headers=live,
                                                      json={'confirm': True}), range(2)))
    assert all(result.status_code == 200 for result in results)
    assert len({result.json()['id'] for result in results}) == 1
    assert len(requests) == 2
    assert requests[0].url.path == '/api/douyin/v1/video/upload_video/'
    assert b'name="video"' in requests[0].content
    assert requests[1].url.path == '/api/douyin/v1/video/create_video/'
    assert json.loads(requests[1].content) == {
        'text': '到店指南\n体验护理 #栖屿', 'video_id': '@upload-video', 'private_status': 0,
    }
    assert client.post(competitor + '/confirm', headers=live, json={'confirm': True}).status_code == 409
    state = client.get(BASE, headers=live)
    assert 'fictional-only' not in state.text and 'fiction-open' not in state.text
    record = state.json()['records'][0]
    assert record['status'] == 'accepted' and record['videoId'] == '123456'
    for expected in ('accepted', 'matched', 'matched'):
        record = client.post(url + '/query', headers=live, json={'version': record['version']}).json()
        assert record['status'] == expected
        assert requests[-1].url.path.endswith('/video_basic_info/')
        assert json.loads(requests[-1].content) == {'item_ids': ['@receipt']}
    assert record['matchedAt'] and '回查未完成' in record['message']
    body = {'confirm': True, 'state': 'visible', 'version': record['version'], 'note': '本人见到该视频'}
    saved = client.post(url + '/observations', headers=live, json=body).json()
    assert saved['status'] == 'matched' and saved['observations'][0]['platformVerified'] is False
    assert client.post(url + '/observations', headers=live, json=body).status_code == 409
    with Session() as session:
        for row in session.scalars(select(OperationRecord)):
            assert 'fictional-only' not in str(row.data) and 'fiction-open' not in str(row.data)


@pytest.mark.parametrize('change', ['offer', 'grant', 'token', 'account', 'expired', 'asset'])
def test_confirm_rechecks_every_fact_before_upload(client, monkeypatch, live, work, change):
    url = _review(client, live, work)
    with Session.begin() as session:
        if change == 'offer':
            service = session.get(Service, work['offer']['id'])
            service.data = {**service.data, 'priceFen': service.data['priceFen'] + 1}
        elif change == 'grant':
            session.get(PublishGrant, ('H1', 'M1')).allowed = False
        elif change == 'token':
            _config(monkeypatch, expiresAt=distribution.now().isoformat())
        elif change == 'account':
            _config(monkeypatch, openId='fiction-other-1234')
        elif change == 'expired':
            session.scalar(select(PublishReview)).expires -= timedelta(hours=1)
        else:
            asset = session.get(PublishAsset, work['assetIds'][0])
            publish_storage.resolve(asset.path).write_bytes(b'changed')
    assert client.post(url + '/confirm', headers=live, json={'confirm': True}).status_code in (403, 409)


def test_revoked_while_uploading_blocks_creation(client, monkeypatch, live, work):
    url = _review(client, live, work)

    def revoke():
        with Session.begin() as session:
            session.get(PublishGrant, ('H1', 'M1')).allowed = False
        return _upload()

    requests = _transport(monkeypatch, revoke)
    assert client.post(url + '/confirm', headers=live, json={'confirm': True}).status_code == 403
    assert len(requests) == 1
    with Session() as session:
        assert session.scalar(select(OperationRecord)).status == 'stopped'


def test_unknown_result_never_resubmitted_across_routes_or_stores(client, live, work, monkeypatch):
    url = _review(client, live, work)
    requests = _transport(monkeypatch, _upload(), httpx.ReadTimeout('lost'))
    for _ in range(2):
        result = client.post(url + '/confirm', headers=live, json={'confirm': True}).json()
        assert result['status'] == 'unknown' and not result['acceptedAt']
    assert client.post(url + '/query', headers=live, json={'version': result['version']}).status_code == 403
    assert _manual(client, live, work).status_code == 409
    other = _session('MH2')
    with Session.begin() as session:
        session.merge(PublishGrant(store='H2', actor='MH2', allowed=True))
    assert client.get(BASE, headers=other).json()['records'] == []
    assert client.post(url + '/confirm', headers=other, json={'confirm': True}).status_code == 404
    assert len(requests) == 2


def _manual(client, live, work):
    base = client.post('/publishing/works/' + work['id'] + '/reviews', headers=live,
                       json={'version': work['version']}).json()
    data = {'workId': work['id'], 'version': work['version'], 'key': 'manual-test',
            'reviewId': base['reviewId'], 'confirm': True, 'mode': 'manual'}
    return client.post('/publishing/tasks', headers=live, json=data)


def test_manual_handoff_blocks_direct_and_stays_separate(client, live, work):
    url = _review(client, live, work)
    assert _manual(client, live, work).status_code == 200
    assert client.post(url + '/confirm', headers=live, json={'confirm': True}).status_code == 409
    data = client.get(BASE, headers=live).json()
    assert len(data['manual']) == 1 and not data['records']


def test_direct_rejects_local_review_wrong_channel_and_missing_snapshot(client, live, work):
    old = client.post('/publishing/works/' + work['id'] + '/reviews', headers=live,
                      json={'version': work['version']}).json()
    assert client.post(BASE + '/' + old['reviewId'] + '/confirm',
                       headers=live, json={'confirm': True}).status_code == 404
    for changes in ({'channels': ['dy', 'wx']}, {'offer': None}, {'caption': '永久有效'}):
        body = {field: work[field] for field in ['title', 'caption', 'assetIds', 'channels', 'offer']}
        draft = client.post('/publishing/works', headers=live,
                            json={**body, 'expectedVersion': 0, **changes}).json()
        assert client.post(BASE + '/reviews', headers=live, json={
            'workId': draft['id'], 'version': draft['version'],
        }).status_code == 422


def test_no_query_without_scope_and_no_automatic_retry_on_upload_failure(client, live, work, monkeypatch):
    _config(monkeypatch, scopes=['video.create.bind'])
    url = _review(client, live, work)
    requests = _transport(monkeypatch, httpx.ReadTimeout('lost'), _upload(), _reply(item_id='@item'))
    for _ in range(2):
        response = client.post(url + '/confirm', headers=live, json={'confirm': True}).json()
        assert response['status'] == 'stopped'
    assert len(requests) == 1
    fresh = _review(client, live, work)
    result = client.post(fresh + '/confirm', headers=live, json={'confirm': True}).json()
    assert result['status'] == 'accepted'
    assert client.post(fresh + '/query', headers=live, json={'version': result['version']}).status_code == 403
    assert len(requests) == 3


@pytest.mark.parametrize(('response', 'status'), [
    (_reply(28001008), 'rejected'),
    (_reply(video_id='1234'), 'unknown'),
    (httpx.Response(500), 'unknown'),
    (httpx.Response(200, json={'data': {'item_id': '@fake'}}), 'unknown'),
])
def test_requires_valid_platform_receipt(client, live, work, monkeypatch, response, status):
    url = _review(client, live, work)
    _transport(monkeypatch, _upload(), response)
    result = client.post(url + '/confirm', headers=live, json={'confirm': True}).json()
    assert result['status'] == status and not result['acceptedAt']
