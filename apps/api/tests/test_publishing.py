import io
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4
import pytest
from PIL import Image
from sqlalchemy import select,func,text,create_engine,inspect
from imageio_ffmpeg import get_ffmpeg_exe
from app.db import Session,engine
from app.db.models import Event
from app.db.publishing import PublishAsset,PublishWork,PublishReview,PublishJob,PublishRequest,PublishGrant
from app.services import publish_storage as files
from app.services.publishing import recover_interrupted
from conftest import auth

def picture(color='pink'):
    buf=io.BytesIO();Image.new('RGB',(32,32),color).save(buf,format='PNG');return buf.getvalue()

def upload(client,h,data=None,name='宣传.png'):
    return client.post('/publishing/assets',headers={**h,'X-Filename':quote(name)},content=data or picture())

def draft(client,h,**changes):
    a=upload(client,h);assert a.status_code==200,a.text
    r=client.post('/publishing/works',headers=h,json={'expectedVersion':0,'title':'护理时光','caption':'给自己一点放松时间','assetIds':[a.json()['id']],'channels':['xhs','wx','dy'],**changes})
    assert r.status_code==200,r.text
    return r.json()

def confirmation(client,h,w,**changes):
    r=client.post(f'/publishing/works/{w["id"]}/reviews',headers=h,json={'version':w['version']})
    assert r.status_code==200,r.text
    assert not r.json()['problems'],r.text
    return {'workId':w['id'],'version':w['version'],'reviewId':r.json()['reviewId'],'key':uuid4().hex,'mode':'local','confirm':True,**changes}

def count(cls):
    with Session() as s:return s.scalar(select(func.count()).select_from(cls))

def test_publishing_persist_and_idempotent(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    assert count(PublishJob)==0
    r=client.post('/publishing/tasks',headers=h,json=b);assert r.status_code==200,r.text
    job=r.json();assert job['mode']=='local' and job['externalSubmission'] is False
    assert {row['state'] for row in job['rows'].values()}=={'local'}
    assert 'path' not in job['snapshot']['assets'][0]
    for i in range(3):assert client.post('/publishing/tasks',headers=h,json=b).json()['id']==job['id']
    assert client.post('/publishing/tasks',headers=h,json={**b,'key':'another'}).json()['id']==job['id']
    assert count(PublishJob)==1 and count(PublishRequest)==2
    assert count(Event)==1
    other_body={**b,'key':'another','version':999}
    assert client.post('/publishing/tasks',headers=h,json=other_body).status_code==409
    with Session() as s:
        persisted=s.get(PublishJob,job['id']);a=persisted.snapshot['assets'][0]
        assert files.digest(files.resolve(a['path']))==a['hash']
    other=auth(client,'M1')
    assert client.get(f'/publishing/tasks/{job["id"]}',headers=other).json()['id']==job['id']
    assert client.get(f'/publishing/works/{w["id"]}',headers=other).json()['title']==w['title']

@pytest.mark.parametrize('actor',['C1','E1','MH2','MH3'])
def test_publishing_isolation(client,actor):
    h=auth(client,'M1');w=draft(client,h);ah=auth(client,actor)
    r=client.get('/publishing/works',headers=ah)
    assert r.status_code==403 if actor in ('C1','E1') else r.json()==[]
    assert client.get(f'/publishing/works/{w["id"]}',headers=ah).status_code in (403,404)
    assert client.get(f'/publishing/assets/{w["assets"][0]["id"]}/content',headers=ah).status_code in (403,404)
    assert upload(client,ah).status_code==403

def test_readonly_cannot_modify_or_confirm(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w);ro=auth(client,'M2')
    assert client.get('/publishing/works',headers=ro).status_code==200
    assert client.get('/publishing/capabilities',headers=ro).json()['canPublish'] is False
    assert upload(client,ro).status_code==403
    assert client.post('/publishing/tasks',headers=ro,json=b).status_code==403

def test_content_hash_and_real_preview(client):
    h=auth(client,'M1');a=upload(client,h).json();a2=upload(client,h).json()
    assert a['id']==a2['id'];assert count(PublishAsset)==1
    r=client.get(f'/publishing/assets/{a["id"]}/content',headers=h)
    assert r.content==picture() and r.headers['content-type']=='image/png'
    assert not any(k in a for k in ('path','storageRef'))
    with Session() as s:files.resolve(s.get(PublishAsset,a['id']).path).write_bytes(b'broken')
    repaired=upload(client,h)
    assert repaired.status_code==200 and repaired.json()['id']==a['id']
    assert client.get(f'/publishing/assets/{a["id"]}/content',headers=h).content==picture()

@pytest.mark.parametrize('name,data,status',[
    ('bad.svg',b'<svg/>',422),('bad.png',b'not an image',422),('../x.png',b'1',422),
    ('bad.jpg',picture(),422),('large.png',b'x'*(20*1024*1024+1),413),('fake.mp4',b'0123ftypabcd',422)])
def test_invalid_upload_no_leftovers(client,name,data,status):
    r=upload(client,auth(client,'M1'),data,name)
    assert r.status_code==status,r.text
    assert count(PublishAsset)==0
    assert not list(files.root().rglob('*.part'))
    assert not [p for p in files.root().rglob('*') if p.is_file()]

def test_real_video_decoding(client,tmp_path):
    p=tmp_path/'clip.mp4'
    subprocess.run([get_ffmpeg_exe(),'-v','error','-f','lavfi','-i','color=c=pink:s=32x32:d=0.2','-an','-y',str(p)],check=True,timeout=20)
    r=upload(client,auth(client,'M1'),p.read_bytes(),'clip.mp4')
    assert r.status_code==200,r.text;assert r.json()['kind']=='video'

def test_version_expiry_revocation_and_mixed_media(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    update={k:w[k] for k in ('title','caption','assetIds','channels')};update.update(id=w['id'],expectedVersion=1,title='新标题')
    assert client.post('/publishing/works',headers=h,json=update).status_code==200
    assert client.post('/publishing/works',headers=h,json=update).status_code==409
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==409
    w=client.get('/publishing/works/'+w['id'],headers=h).json();b=confirmation(client,h,w)
    with Session.begin() as s:s.get(PublishReview,b['reviewId']).expires-=timedelta(days=2)
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==409
    b=confirmation(client,h,w)
    with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==403
    from app.db.seed import seed
    seed()
    assert client.get('/publishing/capabilities',headers=h).json()['canPublish'] is False
    assert count(PublishJob)==0

def test_limits_review_and_no_forged_confirmation(client):
    h=auth(client,'M1');w=draft(client,h,title='长'*21)
    r=client.post('/publishing/works/'+w['id']+'/reviews',headers=h,json={'version':1}).json()
    assert r['reviewId'] is None and r['problems']
    w=draft(client,h);b=confirmation(client,h,w)
    assert client.post('/publishing/tasks',headers=h,json={**b,'confirm':'true'}).status_code==422
    assert client.post('/publishing/tasks',headers=h,json={**b,'confirm':False}).status_code==422
    assert client.post('/publishing/tasks',headers=h,json={**b,'mode':'live'}).status_code==503
    assert count(PublishJob)==0

def test_duplicate_content_and_key_reuse(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==200
    w2=draft(client,h);b2=confirmation(client,h,w2)
    assert client.post('/publishing/tasks',headers=h,json={**b2,'key':b['key']}).status_code==409
    assert client.post('/publishing/tasks',headers=h,json=b2).status_code==409
    assert count(PublishJob)==1
    assert files.audit_orphans()=={'asset_files_without_record':[],'job_packages_without_record':[],'account_evidence_without_record':[]}

def test_concurrent_confirm_one_task(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    with ThreadPoolExecutor(2) as pool:
        rows=list(pool.map(lambda _:client.post('/publishing/tasks',headers=h,json=b),range(2)))
    assert all(r.status_code==200 for r in rows),[r.text for r in rows]
    assert rows[0].json()['id']==rows[1].json()['id'] and count(PublishJob)==1
    assert not files.audit_orphans()['job_packages_without_record']

def test_competing_reviews_and_keys_do_not_duplicate(client):
    h=auth(client,'M1');w=draft(client,h)
    payloads=[confirmation(client,h,w),confirmation(client,h,w)]
    with ThreadPoolExecutor(2) as pool:
        rows=list(pool.map(lambda body:client.post('/publishing/tasks',headers=h,json=body),payloads))
    assert sorted(r.status_code for r in rows)==[200,409]
    assert count(PublishJob)==1 and not files.audit_orphans()['job_packages_without_record']

def test_permission_does_not_follow_employee_to_other_store(client):
    from app.db.models import Person
    h=auth(client,'M1')
    with Session.begin() as s:s.get(Person,'M1').store='H2'
    assert upload(client,h).status_code==403

def test_unknown_database_result_retains_package_for_audit(client,monkeypatch):
    from sqlalchemy.exc import DBAPIError
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    def uncertain():raise DBAPIError(None,None,Exception('connection lost'))
    monkeypatch.setattr('app.services.publishing._after_job_flush',uncertain)
    r=client.post('/publishing/tasks',headers=h,json=b)
    assert r.status_code==503 and r.json()['detail']['code']=='PUBLISHING_WRITE_UNKNOWN'
    assert count(PublishJob)==0
    assert len(files.audit_orphans()['job_packages_without_record'])==1

def test_corrupted_asset_and_failed_write_rollback(client,monkeypatch):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    with Session() as s:path=files.resolve(s.get(PublishAsset,w['assets'][0]['id']).path)
    path.write_bytes(b'corrupt')
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==409
    path.write_bytes(picture())
    def fail():raise RuntimeError('injected after database write')
    monkeypatch.setattr('app.services.publishing._after_job_flush',fail)
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==503
    assert count(PublishJob)==count(PublishRequest)==0
    assert not files.audit_orphans()['job_packages_without_record']
    monkeypatch.setattr('app.services.publishing._after_job_flush',lambda:None)
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==200

def test_recovery_marks_uncertain_and_preserves_snapshot(client):
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w);job=client.post('/publishing/tasks',headers=h,json=b).json()
    with Session.begin() as s:s.get(PublishJob,job['id']).rows={'xhs':{'state':'submitting','detail':'unknown'},'wx':{'state':'ack','detail':'received'}}
    recover_interrupted()
    result=client.get('/publishing/tasks/'+job['id'],headers=h).json()
    assert result['rows']['xhs']['state']=='check' and result['rows']['wx']['state']=='ack'
    assert count(PublishJob)==1

def test_publishing_process_restart_reads_same_uncertain_job(client):
    import time,httpx
    h=auth(client,'M1');w=draft(client,h);b=confirmation(client,h,w)
    job=client.post('/publishing/tasks',headers=h,json=b).json()
    with Session.begin() as s:s.get(PublishJob,job['id']).rows={'xhs':{'state':'submitting','detail':'await receipt'}}
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18002'],env=dict(os.environ),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                if httpx.get('http://127.0.0.1:18002/health').status_code==200:break
            except httpx.TransportError:pass
            time.sleep(.1)
        result=httpx.get('http://127.0.0.1:18002/publishing/tasks/'+job['id'],headers=h)
        assert result.status_code==200
        assert result.json()['id']==job['id'] and result.json()['rows']['xhs']['state']=='check'
        assert count(PublishJob)==1
    finally:
        proc.terminate();proc.wait(timeout=10)

def test_fresh_and_existing_migrations_keep_appointments(tmp_path):
    dbname='qiyu_migration_'+uuid4().hex
    admin=create_engine(engine.url.set(database='postgres'),isolation_level='AUTOCOMMIT')
    with admin.connect() as c:c.execute(text(f'CREATE DATABASE {dbname}'))
    url=engine.url.set(database=dbname);db=create_engine(url)
    env={**os.environ,'DATABASE_URL':url.render_as_string(hide_password=False)}
    def migrate(*args):
        subprocess.run([sys.executable,'-m','alembic',*args],env=env,check=True,capture_output=True,timeout=30)
    try:
        migrate('upgrade','001')
        assert 'publish_assets' not in inspect(db).get_table_names()
        with db.begin() as c:
            c.execute(text("INSERT INTO stores VALUES ('H1','T1','{}')"))
            c.execute(text("INSERT INTO people VALUES ('C1','H1','测试','customer',false,'{}'),('E1','H1','测试员工','staff',false,'{}')"))
            c.execute(text("INSERT INTO quotes VALUES ('Q1','C1','H1','C1',NULL,1,'{}','2027-03-01')"))
            c.execute(text("INSERT INTO appointments VALUES ('A1','Q1','H1','C1','C1','E1','B1','2027-03-05T18:30+08','2027-03-05T19:30+08','{}')"))
        migrate('upgrade','head');assert 'publish_assets' in inspect(db).get_table_names()
        migrate('downgrade','001')
        with db.connect() as c:assert c.scalar(text('SELECT count(*) FROM appointments'))==1
        assert 'publish_assets' not in inspect(db).get_table_names()
        migrate('upgrade','head')
    finally:
        db.dispose()
        with admin.connect() as c:c.execute(text(f'DROP DATABASE {dbname}'))
        admin.dispose()
