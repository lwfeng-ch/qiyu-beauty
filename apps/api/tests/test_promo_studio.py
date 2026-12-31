import io
from base64 import b64decode
from urllib.parse import quote

import pytest
from imageio_ffmpeg import count_frames_and_secs
from PIL import Image
from sqlalchemy import select

from app.db import Session
from app.db.models import Service
from app.db.publishing import PublishAsset, PublishJob
from app.services import promo_studio as studio
from conftest import auth

PREFIX = '/publishing/studio'


def test_promo_preview_and_existing_handoff(client, tmp_path):
    headers = auth(client, 'M1')
    options = client.get(PREFIX + '/catalog', headers=headers).json()
    assert {item['id'] for item in options} == {'1', '6'}
    response = client.post(PREFIX + '/generate', headers=headers, json={'serviceId': '6'})
    assert response.status_code == 200, response.text[:200]
    data = response.json()
    assert data['mode'] == 'local-template' and not data['warning']
    assert all('298' in text and '30' in text for text in data['captions'].values())
    assert len(set(data['captions'].values())) == 4
    assert len(data['title']) <= 20
    with Image.open(io.BytesIO(b64decode(data['poster']))) as image:
        assert image.size == (720, 960) and image.format == 'PNG'
        image.verify()
    clip = tmp_path / 'short.mp4'
    clip.write_bytes(b64decode(data['video']))
    assert count_frames_and_secs(str(clip)) == (360, 15.0)
    with Session() as session:
        assert session.scalar(select(PublishAsset)) is None
        assert session.scalar(select(PublishJob)) is None
    upload = client.post('/publishing/assets', headers={**headers, 'X-Filename': quote('栖屿.mp4')},
                         content=clip.read_bytes())
    assert upload.status_code == 200, upload.text[:200]
    draft = client.post('/publishing/works', headers=headers, json={
        'expectedVersion': 0, 'title': data['title'], 'caption': data['captions']['dy'],
        'assetIds': [upload.json()['id']], 'channels': ['dy', 'wx'], 'offer': data['offer'],
    }).json()
    assert draft['offer'] == data['offer']
    review = client.post(f"/publishing/works/{draft['id']}/reviews", headers=headers,
                         json={'version': draft['version']}).json()
    assert review['reviewId'] and not review['problems']
    assert client.get('/publishing/tasks', headers=headers).json() == []


def test_promo_denies_other_roles_stores_and_missing_facts(client):
    for actor in ('M2', 'E1', 'C1', 'MH2'):
        headers = auth(client, actor)
        assert client.get(PREFIX + '/catalog', headers=headers).status_code == 403
        assert client.post(PREFIX + '/generate', headers=headers, json={'serviceId': '1'}).status_code == 403
    headers = auth(client, 'M1')
    with Session.begin() as session:
        service = session.get(Service, '1')
        session.add(Service(id='other', store='H2', data=service.data))
        service.data = {**service.data, 'active': False}
        service = session.get(Service, '6')
        service.data = {**service.data, 'minutes': None}
    assert client.get(PREFIX + '/catalog', headers=headers).json() == []
    for key in ('1', '6', 'other'):
        assert client.post(PREFIX + '/generate', headers=headers, json={'serviceId': key}).status_code == 404
    body = {'serviceId': '1', 'store': 'H2', 'priceFen': 0}
    assert client.post(PREFIX + '/generate', headers=headers, json=body).status_code == 422


def test_promo_retains_copy_and_poster_if_encoder_missing(client, monkeypatch):
    def unavailable():
        raise RuntimeError('unavailable')

    monkeypatch.setattr(studio, 'get_ffmpeg_exe', unavailable)
    response = client.post(PREFIX + '/generate', headers=auth(client, 'M1'),
                           json={'serviceId': '1', 'theme': 'intro'})
    assert response.status_code == 200, response.text[:220]
    data = response.json()
    assert data['poster'] and data['video'] is None
    assert '短片未生成' in data['warning']
    assert '398' in data['captions']['dy']


def _editor_input(client, headers):
    image = io.BytesIO()
    Image.new('RGB', (32, 32), 'pink').save(image, format='PNG')
    asset = client.post('/publishing/assets', headers={**headers, 'X-Filename': 'poster.png'},
                        content=image.getvalue()).json()
    offer = next(o for o in client.get(PREFIX + '/catalog', headers=headers).json() if o['id'] == '6')
    return {'title': offer['name'], 'caption': '门店价 298 元', 'expectedVersion': 0,
            'assetIds': [asset['id']], 'channels': ['dy'], 'offer': offer}


@pytest.mark.parametrize('change', [
    {'priceFen': 31000}, {'active': False}, {'name': '新项目名称'}, {'minutes': 50},
])
def test_generated_offer_rechecked_through_editor(client, change):
    h = auth(client, 'M1')
    payload = _editor_input(client, h)
    draft = client.post('/publishing/works', headers=h, json=payload).json()
    path = '/publishing/works/' + draft['id']
    assert client.get(path, headers=h).json()['offer'] == payload['offer']
    review = client.post(path + '/reviews', headers=h, json={'version': 1}).json()
    body = {'workId': draft['id'], 'version': 1, 'reviewId': review['reviewId'],
            'key': 'guard', 'mode': 'manual', 'confirm': True}
    with Session.begin() as session:
        service = session.get(Service, '6')
        service.data = {**service.data, **change}
    # Omitting the new field on a legacy update cannot remove the stored check.
    legacy_edit = {**payload, 'id': draft['id'], 'expectedVersion': 1}
    del legacy_edit['offer']
    for endpoint, data in (('/publishing/works', payload), ('/publishing/works', legacy_edit),
                           (path + '/reviews', {'version': 1}), ('/publishing/tasks', body)):
        result = client.post(endpoint, headers=h, json=data)
        assert result.status_code == 409, result.text
        assert result.json()['detail']['code'] == 'PROMO_CHANGED'
    assert client.get('/publishing/tasks', headers=h).json() == []
    manual = client.post('/publishing/works', headers=h, json={
        **legacy_edit, 'id': None, 'expectedVersion': 0, 'title': '手工作品', 'caption': '到店前先咨询',
    })
    assert manual.status_code == 200 and 'offer' not in manual.json()


def test_committed_offer_replay_survives_price_change(client):
    h = auth(client, 'M1')
    payload = _editor_input(client, h)
    draft = client.post('/publishing/works', headers=h, json=payload).json()
    path = '/publishing/works/' + draft['id'] + '/reviews'
    review = client.post(path, headers=h, json={'version': 1}).json()
    body = {'workId': draft['id'], 'version': 1, 'reviewId': review['reviewId'],
            'key': 'original', 'mode': 'manual', 'confirm': True}
    first = client.post('/publishing/tasks', headers=h, json=body).json()
    assert first['snapshot']['offer'] == payload['offer']
    with Session.begin() as session:
        service = session.get(Service, '6')
        service.data = {**service.data, 'priceFen': 31000}
    for key in ('original', 'retry'):
        retry = client.post('/publishing/tasks', headers=h, json={**body, 'key': key})
        assert retry.json()['id'] == first['id']
