# -*- coding: utf-8 -*-
"""P4 quick acceptance: content templates, assets, publish records and precheck (qiyu_test, repeatable)."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p4-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.db import Session
from app.db.models import MarketingAsset, MarketingContent, Person, PublishRecord
from app.db.seed import seed
from app.services import marketing_content


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def cleanup():
    with Session.begin() as s:
        for row in list(s.scalars(select(PublishRecord))):
            s.delete(row)
        s.flush()
        for row in list(s.scalars(select(MarketingContent))):
            s.delete(row)
        s.flush()
        for row in list(s.scalars(select(MarketingAsset))):
            s.delete(row)


def main():
    seed()
    cleanup()
    with Session.begin() as s:
        p = s.get(Person, 'P4_F1')
        if p is None:
            s.add(Person(id='P4_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
    client = TestClient(app)
    m = login(client, 'M1')
    f = login(client, 'P4_F1')
    c = login(client, 'C1')
    e = login(client, 'E1')
    other = login(client, 'MH2')
    legacy = marketing_content.LEGACY_TERMS[0]

    content_body = {'template': 'service_intro', 'channel': 'xiaohongshu', 'serviceId': '1',
                    'requestKey': 'p4-acc-c1'}
    r = client.post('/marketing/contents', headers=m, json=content_body)
    assert r.status_code == 200, r.text
    content = r.json()
    cid = content['id']
    assert content['status'] == 'draft' and '水光沁润补水护理' in content['body']
    replay = client.post('/marketing/contents', headers=m, json=content_body)
    assert replay.status_code == 200 and replay.json()['id'] == cid
    checked = client.post('/marketing/precheck', headers=m,
                          json={'title': content['title'], 'body': content['body'], 'channel': 'xiaohongshu'})
    assert checked.status_code == 200 and checked.json()['ok'] is True, checked.text
    approved = client.post('/marketing/contents/' + cid + '/approve', headers=m, json={'note': '验收通过'})
    assert approved.status_code == 200 and approved.json()['status'] == 'approved', approved.text
    again = client.post('/marketing/contents/' + cid + '/approve', headers=m, json={})
    assert again.status_code == 200 and again.json()['revision'] == 2
    assert client.get('/marketing/contents', headers=m).json()[0]['id'] == cid
    assert client.get('/marketing/contents/' + cid, headers=other).status_code == 404
    assert client.get('/marketing/contents', headers=c).status_code == 403
    assert client.post('/marketing/contents', headers=e, json={'template': 'festival', 'channel': 'wechat'}).status_code == 403
    fd = client.post('/marketing/contents', headers=f,
                     json={'template': 'festival', 'channel': 'moment', 'requestKey': 'p4-acc-fd'})
    assert fd.status_code == 200, fd.text

    asset_payload = {'kind': 'image', 'title': '验收主图', 'path': 'assets/p4-accept.jpg',
                     'tags': ['补水', '验收'], 'serviceId': '1', 'requestKey': 'p4-acc-a1'}
    ar = client.post('/marketing/assets', headers=m, json=asset_payload)
    assert ar.status_code == 200, ar.text
    asset = ar.json()
    assert asset['status'] == 'active' and asset['tags'] == ['补水', '验收']
    assert client.post('/marketing/assets', headers=m, json=asset_payload).json()['id'] == asset['id']
    listed = client.get('/marketing/assets', headers=m, params={'kind': 'image', 'tag': '验收', 'serviceId': '1'})
    assert listed.status_code == 200 and listed.json()[0]['id'] == asset['id'], listed.text
    bad_asset = client.post('/marketing/assets', headers=m,
                            json={'kind': 'image', 'title': '坏路径', 'path': '../escape.jpg'})
    assert bad_asset.status_code == 422 and bad_asset.json()['detail']['code'] == 'INVALID_ASSET'
    upd = client.post('/marketing/assets/' + asset['id'] + '/update', headers=m,
                      json={'title': '验收主图2', 'tags': ['补水']})
    assert upd.status_code == 200 and upd.json()['revision'] == 2, upd.text
    assert client.post('/marketing/assets/' + asset['id'] + '/archive', headers=m, json={}).json()['status'] == 'archived'
    assert client.get('/marketing/assets', headers=m).json() == []
    assert client.get('/marketing/assets', headers=m, params={'includeArchived': 'true'}).json()[0]['id'] == asset['id']

    pub_payload = {'contentId': cid, 'platform': 'xiaohongshu', 'publishedAt': '2026-12-29 20:30',
                   'link': 'https://example.invalid/p4', 'note': '验收发布记录', 'requestKey': 'p4-acc-pr1'}
    pr = client.post('/marketing/publish-records', headers=m, json=pub_payload)
    assert pr.status_code == 200, pr.text
    record = pr.json()
    assert record['status'] == 'recorded' and record['revision'] == 1
    assert client.post('/marketing/publish-records', headers=m, json=pub_payload).json()['id'] == record['id']
    dup = client.post('/marketing/publish-records', headers=m, json={**pub_payload, 'requestKey': 'p4-acc-pr1b'})
    assert dup.status_code == 200 and dup.json()['id'] == record['id']
    assert client.get('/marketing/publish-records', headers=m).json()[0]['id'] == record['id']
    void = client.post('/marketing/publish-records/' + record['id'] + '/void', headers=m,
                       json={'note': '验收作废', 'correction': '更正登记'})
    assert void.status_code == 200, void.text
    assert void.json()['status'] == 'voided' and void.json()['revision'] == 2 and void.json()['correction'] == '更正登记'
    assert client.post('/marketing/publish-records/' + record['id'] + '/void', headers=m, json={}).json()['revision'] == 2
    assert client.get('/marketing/publish-records', headers=m, params={'status': 'voided'}).json()[0]['id'] == record['id']
    assert client.get('/marketing/publish-records', headers=c).status_code == 403
    assert client.post('/marketing/publish-records', headers=e, json={'contentId': cid, 'platform': 'xiaohongshu'}).status_code == 403
    assert client.get('/marketing/publish-records', headers=other).json() == []
    assert client.post('/marketing/publish-records/' + record['id'] + '/void', headers=other, json={}).status_code == 404

    draft_content = client.post('/marketing/contents', headers=m,
                                json={'template': 'festival', 'channel': 'xiaohongshu', 'title': '验收草稿',
                                      'body': '来店做一段舒缓护理。', 'requestKey': 'p4-acc-draft'})
    assert draft_content.status_code == 200, draft_content.text
    not_approved = client.post('/marketing/publish-records', headers=m,
                               json={'contentId': draft_content.json()['id'], 'platform': 'xiaohongshu',
                                     'requestKey': 'p4-acc-draft-pub'})
    assert not_approved.status_code == 409 and not_approved.json()['detail']['code'] == 'CONTENT_NOT_APPROVED'
    bad_brand = client.post('/marketing/contents', headers=m,
                            json={'template': 'festival', 'channel': 'xiaohongshu',
                                  'title': '验收', 'body': '欢迎来' + legacy + '门店', 'requestKey': 'p4-acc-bad-brand'})
    assert bad_brand.status_code == 422 and bad_brand.json()['detail']['code'] == 'MARKETING_CONTENT_INVALID'
    bad_abs = client.post('/marketing/contents', headers=m,
                          json={'template': 'festival', 'channel': 'xiaohongshu',
                                'title': '验收', 'body': '全城第一的护理', 'requestKey': 'p4-acc-bad-abs'})
    assert bad_abs.status_code == 422
    bad_long = client.post('/marketing/contents', headers=m,
                           json={'template': 'festival', 'channel': 'xiaohongshu',
                                 'title': '验收', 'body': '护' * 1001, 'requestKey': 'p4-acc-bad-long'})
    assert bad_long.status_code == 422
    pre = client.post('/marketing/precheck', headers=m,
                      json={'title': '标' * 21, 'body': '全城第一的护理' + legacy, 'channel': 'xiaohongshu'})
    assert pre.status_code == 200 and pre.json()['ok'] is False
    codes = {x['code'] for x in pre.json()['errors']}
    assert {'LEGACY_BRAND', 'ABSOLUTE_TERM', 'TOO_LONG'} <= codes, codes
    print(json.dumps({
        'ok': True,
        'content': {'id': cid, 'title': content['title'], 'status': approved.json()['status'],
                    'revision': approved.json()['revision']},
        'asset': {'id': asset['id'], 'title': upd.json()['title'], 'revision': upd.json()['revision'],
                  'archived': True},
        'publishRecord': {'id': record['id'], 'status': void.json()['status'],
                          'revision': void.json()['revision'], 'correction': void.json()['correction']},
        'precheck': {'ok': False, 'codes': sorted(codes)},
        'permissions': {'customerContentsStatus': 403, 'staffCreateStatus': 403,
                        'frontDeskCreateStatus': fd.status_code, 'crossStoreContentStatus': 404},
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
