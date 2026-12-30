import io
import json
import zipfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import pytest
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Person
from app.db.publishing import PublishGrant, PublishJob
from app.db.manual_publishing import ManualPublishReceipt
from app.services import manual_publishing as svc, publish_storage as storage
from conftest import auth
from test_publishing import draft, confirmation, picture
from test_publisher_queue import setup


def job(client, headers, **changes):
    work = draft(client, headers, channels=['dy', 'wx'], **changes)
    body = confirmation(client, headers, work, mode='manual')
    response = client.post('/publishing/tasks', headers=headers, json=body)
    assert response.status_code == 200, response.text
    return work, response.json(), body


def route(j, channel='dy'):
    return f'/publishing/tasks/{j["id"]}/manual/{channel}'


def report_body(**changes):
    return {'revision': 0, 'requestKey': uuid4().hex, 'state': 'submitted',
            'url': '', 'note': '测试人工报告', 'confirmed': True, **changes}


@pytest.fixture
def exports(monkeypatch, tmp_path):
    original = svc.tempfile.TemporaryDirectory
    paths = []
    def directory(**kw):
        value = original(dir=tmp_path, **kw)
        paths.append(Path(value.name))
        return value
    monkeypatch.setattr(svc.tempfile, 'TemporaryDirectory', directory)
    return paths


def test_manual_package_is_confirmed_snapshot_and_cleans_up(client, exports):
    h = auth(client, 'M1'); work, j, _ = job(client, h)
    response = client.post('/publishing/works', headers=h, json={
        'id': work['id'], 'expectedVersion': work['version'], 'title': '已修改草稿',
        'caption': '这段不应出现在旧快照', 'assetIds': work['assetIds'], 'channels': ['dy', 'wx']})
    assert response.status_code == 200
    for ch in ('dy', 'wx'):
        r = client.get(route(j, ch)+'/package', headers=h)
        assert r.status_code == 200, r.text
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            manifest = json.loads(z.read('清单.json'))
            assert manifest['title'] == work['title'] and manifest['channel'] == ch
            assert manifest['externalSubmission'] is False
            assert 'path' not in manifest['assets'][0]
            assert z.read(manifest['assets'][0]['file']) == picture()
            assert svc.PLATFORMS[ch]['url'] in z.read('人工发布说明.txt').decode()
        assert r.headers['cache-control'] == 'no-store'
    assert exports and all(not p.exists() for p in exports)
    assert j['mode']=='manual' and {r['state'] for r in j['rows'].values()} == {'manual'}


def test_manual_rejects_xhs_and_destination_bindings(client):
    h = auth(client, 'M1'); w = draft(client, h, channels=['xhs'])
    assert client.post('/publishing/tasks', headers=h,
                       json=confirmation(client,h,w,mode='manual')).status_code == 422


def test_manual_rejects_actual_executor_binding(client):
    h, e, _ = setup(client)
    a = client.post('/publishing/accounts', headers=h, json={
        'channel':'dy','label':'抖音测试','executorId':e['id']}).json()
    w = draft(client,h,channels=['dy'],destinations={'dy':a['id']})
    assert client.post('/publishing/tasks',headers=h,
                       json=confirmation(client,h,w,mode='manual')).status_code == 422


def test_consumed_review_cannot_change_modes(client):
    h=auth(client,'M1');w=draft(client,h,channels=['dy'])
    b=confirmation(client,h,w)
    assert client.post('/publishing/tasks',headers=h,json=b).status_code == 200
    changed={**b,'key':uuid4().hex,'mode':'manual'}
    r=client.post('/publishing/tasks',headers=h,json=changed)
    assert r.status_code==409 and r.json()['detail']['code']=='MODE_CHANGED'


@pytest.mark.parametrize('who', ['C1','E1','M2','MH2'])
def test_manual_export_and_report_permissions(client, who):
    h=auth(client,'M1');_,j,_=job(client,h);other=auth(client,who)
    assert client.get(route(j)+'/package',headers=other).status_code in (403,404)
    assert client.post(route(j)+'/receipts',headers=other,json=report_body()).status_code in (403,404)


def test_manual_report_idempotent_corrections_are_not_platform_ack(client):
    h=auth(client,'M1');_,j,_=job(client,h);b=report_body(url='https://www.douyin.com/video/123?share=private#x')
    r=client.post(route(j)+'/receipts',headers=h,json=b)
    assert r.status_code==200,r.text
    first=r.json();assert first['source']=='user_reported' and first['platformVerified'] is False
    assert first['url']=='https://www.douyin.com/video/123'
    assert client.post(route(j)+'/receipts',headers=h,json=b).json()['id']==first['id']
    assert client.post(route(j)+'/receipts',headers=h,json={**b,'note':'冲突'}).status_code==409
    corrected=report_body(revision=1,state='failed',note='更正原报告')
    assert client.post(route(j)+'/receipts',headers=h,json=corrected).status_code==200
    # An old key must still return its historical result after later corrections.
    assert client.post(route(j)+'/receipts',headers=h,json=b).json()['id']==first['id']
    history=client.get(route(j)+'/receipts',headers=h).json()
    assert [r['revision'] for r in history]==[2,1]
    current=client.get('/publishing/tasks/'+j['id'],headers=h).json()
    assert current['rows']['dy']['state']=='manual' and current['externalSubmission'] is False
    with Session() as s:assert s.scalar(select(func.count()).select_from(ManualPublishReceipt))==2


def test_manual_report_concurrent_revision_and_revocation(client):
    h=auth(client,'M1');_,j,_=job(client,h)
    def send(_):return client.post(route(j)+'/receipts',headers=h,json=report_body())
    with ThreadPoolExecutor(max_workers=2) as pool:responses=list(pool.map(send,range(2)))
    assert sorted(r.status_code for r in responses)==[200,409]
    b=report_body(revision=1)
    assert client.post(route(j)+'/receipts',headers=h,json=b).status_code==200
    with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    assert client.post(route(j)+'/receipts',headers=h,json=b).status_code==403
    assert client.get(route(j)+'/package',headers=h).status_code==403


@pytest.mark.parametrize('changes',[{'confirmed':'true'},{'confirmed':False},
    {'url':'http://www.douyin.com/video/123'},{'url':'https://www.douyin.com.evil.example/'},
    {'url':'https://user:pass@www.douyin.com/'},{'url':'https://channels.weixin.qq.com/'},
    {'state':'ack'},{'revision':-1}])
def test_manual_report_rejects_invalid_claims(client,changes):
    h=auth(client,'M1');_,j,_=job(client,h)
    assert client.post(route(j)+'/receipts',headers=h,json=report_body(**changes)).status_code==422


def test_export_corruption_during_zip_write_rejected_and_cleaned(client,exports,monkeypatch):
    h=auth(client,'M1');_,j,_=job(client,h)
    with Session() as s:source=storage.resolve(s.get(PublishJob,j['id']).snapshot['assets'][0]['path'])
    original=svc.zipfile.ZipFile.open
    def mutate(z,name,mode='r',*args,**kwargs):
        if mode=='w' and str(name).startswith('素材/'):
            source.write_bytes(b'changed after opening source')
        return original(z,name,mode,*args,**kwargs)
    monkeypatch.setattr(svc.zipfile.ZipFile,'open',mutate)
    r=client.get(route(j)+'/package',headers=h)
    assert r.status_code==409 and r.json()['detail']['code']=='ASSET_CHANGED'
    assert exports and all(not p.exists() for p in exports)


def test_export_rechecks_permission_after_writing_and_cleans(client,exports,monkeypatch):
    h=auth(client,'M1');_,j,_=job(client,h)
    def revoke():
        with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    monkeypatch.setattr(svc,'_after_export_write',revoke)
    assert client.get(route(j)+'/package',headers=h).status_code==403
    assert exports and all(not p.exists() for p in exports)


def test_export_other_failures_clean_temp_files(client,exports,monkeypatch):
    h=auth(client,'M1');_,j,_=job(client,h)
    def fail():raise RuntimeError('simulated failure after zip write')
    monkeypatch.setattr(svc,'_after_export_write',fail)
    with pytest.raises(RuntimeError):client.get(route(j)+'/package',headers=h)
    assert exports and all(not p.exists() for p in exports)


def test_stale_export_audit_only_cleans_marked_inactive_old_directory(tmp_path,monkeypatch):
    monkeypatch.setattr(svc.tempfile,'gettempdir',lambda:str(tmp_path))
    monkeypatch.setattr(svc,'_process_running',lambda pid:pid==123)
    for name,pid,age in [('old',456,90000),('live',123,90000),('young',456,10)]:
        d=tmp_path/('qiyu-manual-'+name);d.mkdir()
        (d/'.qiyu-export').write_text(json.dumps({'format':'qiyu-manual-v1','created':time.time()-age,'pid':pid}))
    unmarked=tmp_path/'qiyu-manual-unmarked';unmarked.mkdir()
    assert [r['directory'] for r in svc.audit_exports()]==['qiyu-manual-old']
    assert (tmp_path/'qiyu-manual-old').exists()
    assert svc.audit_exports(cleanup=True)[0]['removed'] is True
    assert not (tmp_path/'qiyu-manual-old').exists()
    assert all((tmp_path/('qiyu-manual-'+name)).exists() for name in ('live','young','unmarked'))
