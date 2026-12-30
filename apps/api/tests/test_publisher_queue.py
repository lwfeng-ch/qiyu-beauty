import json,os,subprocess,sys,time
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import httpx
from sqlalchemy import select
from app.db import Session
from app.db.models import Person
from app.db.publishing import PublishGrant,PublishJob
from app.db.publisher_queue import PublisherExecutor,PublisherDelivery
from app.services.booking import now
from app.services.publishing import recover_interrupted
from app.workers.publisher import run_once
from conftest import auth
from test_publishing import draft,confirmation

def setup(client):
    h=auth(client,'M1')
    e=client.post('/publishing/executors',headers=h,json={'name':'本机测试执行端'}).json()
    a=client.post('/publishing/accounts',headers=h,json={'channel':'xhs','label':'门店演练登记','executorId':e['id']}).json()
    assert a['status']=='unverified'
    return h,e,a

def enqueue(client,h,a,title='队列演练作品'):
    w=draft(client,h,title=title,channels=['xhs'],destinations={'xhs':a['id']})
    r=client.post('/publishing/tasks',headers=h,json=confirmation(client,h,w,mode='queued-local'))
    assert r.status_code==200,r.text
    return r.json()

def claim(client,e):return client.post('/publishing/worker/claim',headers={'Authorization':'Bearer '+e['token']})
def result_payload(d):return {'leaseId':d['leaseId'],'version':d['version'],'state':'local','hashes':[a['hash'] for a in d['assets']]}
def report(client,e,d,payload=None):return client.post('/publishing/worker/deliveries/'+d['id']+'/report',headers={'Authorization':'Bearer '+e['token']},json=payload or result_payload(d))

def test_registration_is_not_login_and_tokens_never_listed(client):
    h,e,a=setup(client)
    assert not e['online'] and e['expiresAt']
    assert 'token' not in client.get('/publishing/executors',headers=h).json()[0]
    assert client.post('/publishing/executors',headers=auth(client,'M2'),json={'name':'bad'}).status_code==403
    assert client.get('/publishing/accounts',headers=auth(client,'MH2')).json()==[]
    with Session() as s:assert s.get(PublisherExecutor,e['id']).token_hash!=e['token']

def test_queue_claim_download_report_replay(client):
    h,e,a=setup(client);j=enqueue(client,h,a)
    assert j['rows']['xhs']['state']=='queued'
    d=claim(client,e).json()['delivery'];assert d['mode']=='queued-local'
    asset=d['assets'][0]
    r=client.get(f'/publishing/worker/deliveries/{d["id"]}/assets/{asset["id"]}',headers={'Authorization':'Bearer '+e['token']},params={'leaseId':d['leaseId'],'version':d['version']})
    assert r.status_code==200
    assert report(client,e,d).json()['rows']['xhs']['state']=='local'
    assert report(client,e,d).status_code==200
    assert report(client,e,d,{**result_payload(d),'state':'failed','hashes':[]}).status_code==409
    assert client.get('/publishing/executors',headers=h).json()[0]['online']

def test_missing_wrong_channel_and_changed_binding(client):
    h,e,a=setup(client)
    w=draft(client,h,channels=['xhs'])
    assert client.post('/publishing/tasks',headers=h,json=confirmation(client,h,w,mode='queued-local')).status_code==422
    w=draft(client,h,channels=['xhs'],destinations={'xhs':a['id']});b=confirmation(client,h,w,mode='queued-local')
    preview=client.post('/publishing/works/'+w['id']+'/reviews',headers=h,json={'version':w['version']}).json()
    assert preview['work']['routes']['xhs']['label']==a['label']
    assert preview['work']['routes']['xhs']['executorName']==e['name']
    change={k:a[k] for k in ('id','version','channel','label','executorId','enabled')};change['label']='更新的登记名'
    assert client.post('/publishing/accounts',headers=h,json=change).status_code==200
    assert client.post('/publishing/tasks',headers=h,json=b).status_code==409

def test_concurrent_claim_only_one_and_account_serialization(client):
    h,e,a=setup(client);enqueue(client,h,a,'第一份');enqueue(client,h,a,'第二份')
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:claim(client,e).json()['delivery'],range(2)))
    assert sum(d is not None for d in results)==1
    d=next(d for d in results if d);assert report(client,e,d).status_code==200
    assert claim(client,e).json()['delivery'] is not None

def test_expired_lease_blocks_late_report_and_needs_manual_resolution(client):
    h,e,a=setup(client);j=enqueue(client,h,a);d=claim(client,e).json()['delivery']
    with Session.begin() as s:s.get(PublisherDelivery,d['id']).lease_until=now()-timedelta(seconds=1)
    assert report(client,e,d).status_code==409
    assert claim(client,e).json()['delivery'] is None
    row=client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs'];assert row['state']=='check'
    assert client.post('/publishing/deliveries/'+d['id']+'/resolve',headers=h,json={'version':row['version'],'action':'retry'}).status_code==409
    r=client.post('/publishing/deliveries/'+d['id']+'/resolve',headers=h,json={'version':row['version'],'action':'cancel'}).json()
    r=client.post('/publishing/deliveries/'+d['id']+'/resolve',headers=h,json={'version':r['rows']['xhs']['version'],'action':'retry'}).json()
    new=claim(client,e).json()['delivery'];assert new['leaseId']!=d['leaseId'] and new['version']>d['version']
    assert report(client,e,d).status_code==409
    assert report(client,e,new).status_code==200

def test_token_rotation_expiry_and_revocation(client):
    h,e,a=setup(client)
    rotated=client.post('/publishing/executors/'+e['id']+'/rotate',headers=h,json={'version':e['version']}).json()
    assert claim(client,e).status_code==401
    assert claim(client,rotated).status_code==200
    with Session.begin() as s:s.get(PublisherExecutor,e['id']).expires_at=now()-timedelta(seconds=1)
    assert claim(client,rotated).status_code==401
    with Session.begin() as s:
        ex=s.get(PublisherExecutor,e['id']);ex.expires_at=now()+timedelta(days=1);ex.enabled=False
    assert claim(client,rotated).status_code==401

def test_grant_revoked_after_queue_blocks_worker(client):
    h,e,a=setup(client);j=enqueue(client,h,a)
    with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    assert claim(client,e).json()['delivery'] is None
    row=client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs'];assert row['state']=='blocked'

def test_completed_report_replay_rechecks_permission(client):
    h,e,a=setup(client);enqueue(client,h,a);d=claim(client,e).json()['delivery']
    assert report(client,e,d).status_code==200
    with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    r=report(client,e,d)
    assert r.status_code==409 and 'snapshot' not in r.json()

def test_cross_executor_and_invalid_evidence(client):
    h,e,a=setup(client);enqueue(client,h,a);d=claim(client,e).json()['delivery']
    other=client.post('/publishing/executors',headers=h,json={'name':'另一执行端'}).json()
    assert report(client,other,d).status_code==404
    assert report(client,e,d,{**result_payload(d),'hashes':['wrong']}).status_code==409
    assert report(client,e,d,{**result_payload(d),'state':'ack'}).status_code==422
    assert client.get(f'/publishing/worker/deliveries/{d["id"]}/assets/other',headers={'Authorization':'Bearer '+e['token']},params={'leaseId':d['leaseId'],'version':d['version']}).status_code==404

def test_restart_keeps_queued_and_only_expires_running(client):
    h,e,a=setup(client);j=enqueue(client,h,a)
    recover_interrupted()
    assert client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs']['state']=='queued'
    d=claim(client,e).json()['delivery'];recover_interrupted()
    assert client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs']['state']=='running'
    with Session.begin() as s:s.get(PublisherDelivery,d['id']).lease_until=now()-timedelta(seconds=1)
    recover_interrupted()
    assert client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs']['state']=='check'

def test_real_worker_process_downloads_and_reports(client):
    h,e,a=setup(client);j=enqueue(client,h,a)
    env=dict(os.environ);env['PUBLISHER_TOKEN']=e['token']
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18003'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                if httpx.get('http://127.0.0.1:18003/health').status_code==200:break
            except httpx.TransportError:pass
            time.sleep(.1)
        p=subprocess.run([sys.executable,'-m','app.workers.publisher','--once','--api','http://127.0.0.1:18003'],env=env,capture_output=True,text=True,timeout=30)
        assert p.returncode==0,p.stderr
        r=json.loads(p.stdout);assert r['status']=='local' and r['jobId']==j['id'] and r['externalSubmission'] is False
        assert e['token'] not in p.stdout+p.stderr
    finally:server.terminate();server.wait(timeout=10)
    assert client.get('/publishing/tasks/'+j['id'],headers=h).json()['rows']['xhs']['state']=='local'

def test_worker_rejects_external_destination():
    try:run_once('https://example.com','fake')
    except ValueError:pass
    else:raise AssertionError('external destination accepted')
