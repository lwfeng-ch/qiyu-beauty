from sqlalchemy import select, func
from app.db import Session
from app.db.models import Event, MarketingContent, MarketingAsset, Person, PublishRecord
from app.services import marketing_content
from conftest import auth


def front_desk(client):
    with Session.begin() as s:
        s.add(Person(id='P4FD1', store='H1', name='前台小周', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    return auth(client, 'P4FD1')


def test_content_templates_idempotent_approve_and_scope(client):
    m = auth(client, 'M1')
    payload = {'template': 'service_intro', 'channel': 'xiaohongshu', 'serviceId': '1', 'requestKey': 'p4-c-1'}
    r = client.post('/marketing/contents', headers=m, json=payload)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c['status'] == 'draft' and c['template'] == 'service_intro' and c['channel'] == 'xiaohongshu'
    assert '水光沁润补水护理' in c['title'] + c['body']
    assert c['topics'] and c['revision'] == 1
    replay = client.post('/marketing/contents', headers=m, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == c['id']
    dup = client.post('/marketing/contents', headers=m, json={**payload, 'requestKey': 'p4-c-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == c['id']
    listing = client.get('/marketing/contents', headers=m)
    assert listing.status_code == 200 and c['id'] in [x['id'] for x in listing.json()]
    assert client.get('/marketing/contents?status=draft&channel=xiaohongshu', headers=m).json()[0]['id'] == c['id']
    detail = client.get('/marketing/contents/' + c['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['title'] == c['title']
    approved = client.post('/marketing/contents/' + c['id'] + '/approve', headers=m, json={'note': '内容可用'})
    assert approved.status_code == 200, approved.text
    assert approved.json()['status'] == 'approved' and approved.json()['revision'] == 2
    another = client.post('/marketing/contents/' + c['id'] + '/approve', headers=m, json={})
    assert another.status_code == 200 and another.json()['revision'] == 2
    assert client.get('/marketing/contents?status=approved', headers=m).json()[0]['id'] == c['id']
    arch = client.post('/marketing/contents/' + c['id'] + '/archive', headers=m, json={'note': '下架'})
    assert arch.status_code == 200 and arch.json()['status'] == 'archived' and arch.json()['revision'] == 3
    assert client.post('/marketing/contents/' + c['id'] + '/archive', headers=m, json={}).json()['revision'] == 3
    blocked = client.post('/marketing/contents/' + c['id'] + '/approve', headers=m, json={})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'INVALID_STATE'
    for tmpl in ('care_reminder', 'winback', 'festival'):
        resp = client.post('/marketing/contents', headers=m, json={'template': tmpl, 'channel': 'douyin'})
        assert resp.status_code == 200, resp.text
        assert resp.json()['template'] == tmpl and resp.json()['body']
    c1 = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/marketing/contents', headers=c1).status_code == 403
    assert client.post('/marketing/contents', headers=e, json={'template': 'festival', 'channel': 'wechat'}).status_code == 403
    assert client.get('/marketing/contents', headers=e).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/marketing/contents/' + c['id'], headers=other).status_code == 404
    assert client.get('/marketing/contents', headers=other).json() == []
    fd = front_desk(client)
    me = client.get('/me', headers=fd).json()
    assert 'content.view' in me['permissions'] and 'content.manage' in me['permissions']
    fd_content = client.post('/marketing/contents', headers=fd, json={'template': 'festival', 'channel': 'moment'})
    assert fd_content.status_code == 200, fd_content.text
    assert client.get('/marketing/contents', headers=fd).status_code == 200


def test_content_precheck_and_rejections(client):
    m = auth(client, 'M1')
    base = {'template': 'festival', 'channel': 'xiaohongshu'}
    legacy = marketing_content.LEGACY_TERMS[0]
    bad_brand = client.post('/marketing/contents', headers=m, json={**base, 'title': '节日放松',
                           'body': '欢迎来' + legacy + '门店体验', 'requestKey': 'p4-bad-brand'})
    assert bad_brand.status_code == 422 and bad_brand.json()['detail']['code'] == 'MARKETING_CONTENT_INVALID'
    bad_abs = client.post('/marketing/contents', headers=m, json={**base, 'title': '节日放松',
                          'body': '全城第一的护理体验', 'requestKey': 'p4-bad-abs'})
    assert bad_abs.status_code == 422 and '绝对化' in bad_abs.json()['detail']['message']
    bad_long = client.post('/marketing/contents', headers=m, json={**base, 'title': '节日放松',
                           'body': '护' * 1001, 'requestKey': 'p4-bad-long'})
    assert bad_long.status_code == 422 and '超' in bad_long.json()['detail']['message']
    clean = client.post('/marketing/contents', headers=m, json={**base, 'title': '节日放松',
                         'body': '来店做一段舒缓护理。', 'requestKey': 'p4-clean-1'})
    assert clean.status_code == 200, clean.text
    ok = client.post('/marketing/precheck', headers=m, json={'title': '节日放松', 'body': '来店做一段舒缓护理。', 'channel': 'xiaohongshu'})
    assert ok.status_code == 200 and ok.json()['ok'] is True and ok.json()['warnings']
    bad = client.post('/marketing/precheck', headers=m, json={'title': '标' * 21,
                      'body': '全城第一的护理' + legacy, 'channel': 'xiaohongshu'})
    assert bad.status_code == 200
    out = bad.json()
    assert out['ok'] is False
    codes = {x['code'] for x in out['errors']}
    assert {'LEGACY_BRAND', 'ABSOLUTE_TERM', 'TOO_LONG'} <= codes
    assert any(x['field'] == 'title' and x['code'] == 'TOO_LONG' for x in out['errors'])
    for actor in ('C1', 'E1'):
        assert client.post('/marketing/precheck', headers=auth(client, actor),
                           json={'title': 'a', 'body': 'b'}).status_code == 403
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(MarketingContent)) == 1


def test_asset_lifecycle_and_path_safety(client):
    m = auth(client, 'M1')
    payload = {'kind': 'image', 'title': '补水护理主图', 'path': 'assets/p4-hydra.jpg',
               'tags': ['补水', '门店'], 'serviceId': '1', 'note': '店内拍摄', 'requestKey': 'p4-a-1'}
    r = client.post('/marketing/assets', headers=m, json=payload)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a['id'] and a['status'] == 'active' and a['revision'] == 1
    assert a['tags'] == ['补水', '门店'] and a['serviceId'] == '1' and a['path'] == 'assets/p4-hydra.jpg'
    replay = client.post('/marketing/assets', headers=m, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == a['id']
    dup = client.post('/marketing/assets', headers=m, json={**payload, 'requestKey': 'p4-a-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == a['id']
    listing = client.get('/marketing/assets', headers=m).json()
    assert [x['id'] for x in listing] == [a['id']]
    filtered = client.get('/marketing/assets', headers=m, params={'kind': 'image', 'tag': '补水', 'serviceId': '1'})
    assert filtered.json()[0]['id'] == a['id']
    assert client.get('/marketing/assets', headers=m, params={'tag': '其他'}).json() == []
    for bad_path in ('/etc/passwd', 'C:/secret.jpg', '../escape.jpg', 'a/../../b.jpg'):
        resp = client.post('/marketing/assets', headers=m, json={'kind': 'image', 'title': '坏路径', 'path': bad_path})
        assert resp.status_code == 422, (bad_path, resp.status_code, resp.text)
        assert resp.json()['detail']['code'] == 'INVALID_ASSET'
    upd = client.post('/marketing/assets/' + a['id'] + '/update', headers=m,
                      json={'title': '补水护理主图2', 'tags': ['补水', '上门']})
    assert upd.status_code == 200, upd.text
    assert upd.json()['revision'] == 2 and upd.json()['title'] == '补水护理主图2'
    assert upd.json()['tags'] == ['补水', '上门']
    arch = client.post('/marketing/assets/' + a['id'] + '/archive', headers=m, json={})
    assert arch.status_code == 200 and arch.json()['status'] == 'archived' and arch.json()['revision'] == 3
    arch2 = client.post('/marketing/assets/' + a['id'] + '/archive', headers=m, json={})
    assert arch2.status_code == 200 and arch2.json()['revision'] == 3
    assert client.get('/marketing/assets', headers=m).json() == []
    archived = client.get('/marketing/assets', headers=m, params={'includeArchived': 'true'}).json()
    assert [x['id'] for x in archived] == [a['id']]
    blocked = client.post('/marketing/assets/' + a['id'] + '/update', headers=m, json={'title': 'x'})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'INVALID_STATE'
    c1 = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/marketing/assets', headers=c1).status_code == 403
    assert client.post('/marketing/assets', headers=e, json={'kind': 'copy', 'title': 'x', 'text': 'y'}).status_code == 403
    other = auth(client, 'MH2')
    assert client.post('/marketing/assets/' + a['id'] + '/archive', headers=other, json={}).status_code == 404
    assert client.get('/marketing/assets', headers=other).json() == []


def test_publish_records_precheck_void_and_scope(client):
    m = auth(client, 'M1')
    created = client.post('/marketing/contents', headers=m,
                          json={'template': 'festival', 'channel': 'xiaohongshu',
                                'title': '节日放松', 'body': '来店做一段舒缓护理。', 'requestKey': 'p4-pub-content'})
    assert created.status_code == 200, created.text
    cid = created.json()['id']
    draft_publish = client.post('/marketing/publish-records', headers=m,
                                json={'contentId': cid, 'platform': 'xiaohongshu', 'requestKey': 'p4-pub-draft'})
    assert draft_publish.status_code == 409 and draft_publish.json()['detail']['code'] == 'CONTENT_NOT_APPROVED'
    approved = client.post('/marketing/contents/' + cid + '/approve', headers=m, json={})
    assert approved.status_code == 200 and approved.json()['status'] == 'approved'
    payload = {'contentId': cid, 'platform': 'xiaohongshu', 'publishedAt': '2026-12-29 20:30',
               'link': 'https://example.invalid/p/1', 'note': '人工在平台发布后登记', 'requestKey': 'p4-pub-1'}
    rec = client.post('/marketing/publish-records', headers=m, json=payload)
    assert rec.status_code == 200, rec.text
    p = rec.json()
    assert p['status'] == 'recorded' and p['contentId'] == cid and p['platform'] == 'xiaohongshu' and p['revision'] == 1
    replay = client.post('/marketing/publish-records', headers=m, json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == p['id']
    dup = client.post('/marketing/publish-records', headers=m, json={**payload, 'requestKey': 'p4-pub-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == p['id']
    listing = client.get('/marketing/publish-records', headers=m)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [p['id']]
    assert client.get('/marketing/publish-records', headers=m,
                      params={'status': 'recorded', 'platform': 'xiaohongshu'}).json()[0]['id'] == p['id']
    with Session.begin() as s:
        row = s.get(MarketingContent, cid)
        row.body = '全城第一的护理体验'
    bad_pub = client.post('/marketing/publish-records', headers=m,
                          json={'contentId': cid, 'platform': 'douyin', 'requestKey': 'p4-pub-bad'})
    assert bad_pub.status_code == 422 and bad_pub.json()['detail']['code'] == 'PRECHECK_FAILED'
    with Session.begin() as s:
        row = s.get(MarketingContent, cid)
        row.body = '来店做一段舒缓护理。'
    bad_shot = client.post('/marketing/publish-records', headers=m,
                           json={'contentId': cid, 'platform': 'wechat', 'screenshot': '../shot.png'})
    assert bad_shot.status_code == 422 and bad_shot.json()['detail']['code'] == 'INVALID_PUBLISH'
    void = client.post('/marketing/publish-records/' + p['id'] + '/void', headers=m,
                       json={'note': '平台显示异常', 'correction': '重新发布后再补登记'})
    assert void.status_code == 200, void.text
    assert void.json()['status'] == 'voided' and void.json()['revision'] == 2
    assert void.json()['voidNote'] == '平台显示异常' and void.json()['correction'] == '重新发布后再补登记'
    void2 = client.post('/marketing/publish-records/' + p['id'] + '/void', headers=m, json={})
    assert void2.status_code == 200 and void2.json()['revision'] == 2
    assert client.get('/marketing/publish-records?status=voided', headers=m).json()[0]['id'] == p['id']
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(PublishRecord)) == 1
        assert s.scalar(select(Event).where(Event.kind == 'publish.record.voided')) is not None
        assert s.scalar(select(Event).where(Event.kind == 'publish.record.created')) is not None
    c1 = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/marketing/publish-records', headers=c1).status_code == 403
    assert client.post('/marketing/publish-records', headers=e,
                       json={'contentId': cid, 'platform': 'xiaohongshu'}).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/marketing/publish-records', headers=other).json() == []
    assert client.post('/marketing/publish-records/' + p['id'] + '/void', headers=other, json={}).status_code == 404
