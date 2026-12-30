import base64,io
from datetime import timedelta
import pytest
from PIL import Image
from app.db import Session
from app.db.account_checks import AccountCheck
from app.db.publishing import PublishGrant
from app.db.publisher_queue import PublisherExecutor
from app.services.booking import now
from app.services.publish_storage import audit_orphans
from app.workers.account_browser import capture,local_api
from test_publisher_queue import setup
from test_publishing import draft
from conftest import auth

def begin(client,h,a,kind='stable_id'):
    r=client.post('/publishing/accounts/'+a['id']+'/checks',headers=h,json={'version':a['version'],'expectedIdentity':'sample-123','identityKind':kind,'evidenceConsent':True})
    assert r.status_code==200,r.text
    return r.json()

def claim(client,e,c):
    r=client.post('/publishing/worker/account-checks/'+c['id']+'/claim',headers={'Authorization':'Bearer '+e['token']})
    assert r.status_code==200,r.text
    return r.json()

def payload(c,**changes):
    b=io.BytesIO();Image.new('RGB',(1200,300),'white').save(b,format='PNG')
    return {'leaseId':c['leaseId'],'pageUrl':'https://creator.xiaohongshu.com/account?private=omit','pageTitle':'sample account','observedIdentity':'sample-123','identityKind':c['identityKind'],'loggedIn':True,'evidenceConsent':True,'screenshot':base64.b64encode(b.getvalue()).decode(),**changes}

def observed(client,h,e,a,kind='stable_id'):
    c=begin(client,h,a,kind);c=claim(client,e,c)
    r=client.post('/publishing/worker/account-checks/'+c['id']+'/observe',headers={'Authorization':'Bearer '+e['token']},json=payload(c))
    assert r.status_code==200,r.text
    return c,r.json()

def confirm(client,h,c,value='sample-123'):
    return client.post('/publishing/account-checks/'+c['id']+'/confirm',headers=h,json={'confirmed':True,'observedIdentity':value})

def test_account_observation_then_manual_confirmation(client):
    h,e,a=setup(client);c,o=observed(client,h,e,a)
    assert o['state']=='awaiting_review'
    audit=client.get('/audit-events?category=publishing',headers=h)
    assert audit.status_code==200 and any(row['kind']=='account.observed' for row in audit.json()['items'])
    assert '?' not in o['observations']['pageUrl']
    assert client.get('/publishing/accounts',headers=h).json()[0]['status']=='unverified'
    assert client.get('/publishing/account-checks/'+c['id']+'/evidence',headers=h).status_code==200
    r=confirm(client,h,c);assert r.status_code==200,r.text
    assert r.json()['validUntil']!=r.json()['expires']
    assert client.get('/publishing/accounts',headers=h).json()[0]['status']=='manually_checked'
    assert confirm(client,h,c).status_code==409

def test_display_name_is_not_unique_account_verification(client):
    h,e,a=setup(client);c,o=observed(client,h,e,a,'display_name')
    assert confirm(client,h,c).status_code==200
    assert client.get('/publishing/accounts',headers=h).json()[0]['status']=='name_reviewed'

@pytest.mark.parametrize('url',['https://creator.xiaohongshu.com.evil.example/','http://creator.xiaohongshu.com/','https://creator.douyin.com/','https://user:pass@creator.xiaohongshu.com/','https://creator.xiaohongshu.com:444/','https://creator.xiaohongshu.com/login'])
def test_wrong_origin_or_login_page_rejected(client,url):
    h,e,a=setup(client);c=claim(client,e,begin(client,h,a))
    r=client.post('/publishing/worker/account-checks/'+c['id']+'/observe',headers={'Authorization':'Bearer '+e['token']},json=payload(c,pageUrl=url))
    assert r.status_code==422

def test_expiry_and_binding_changes_invalidate_observation(client):
    h,e,a=setup(client);c=claim(client,e,begin(client,h,a))
    with Session.begin() as s:s.get(AccountCheck,c['id']).expires=now()-timedelta(seconds=1)
    r=client.post('/publishing/worker/account-checks/'+c['id']+'/observe',headers={'Authorization':'Bearer '+e['token']},json=payload(c))
    assert r.status_code==409

def test_confirmation_rechecks_grant_and_evidence(client):
    h,e,a=setup(client);c,_=observed(client,h,e,a)
    assert confirm(client,h,c,'wrong').status_code==422
    with Session.begin() as s:s.get(PublishGrant,('H1','M1')).allowed=False
    assert confirm(client,h,c).status_code==403

def test_evidence_immutable_and_private(client):
    h,e,a=setup(client);c,o=observed(client,h,e,a)
    path='/publishing/worker/account-checks/'+c['id']+'/observe';hh={'Authorization':'Bearer '+e['token']}
    assert client.post(path,headers=hh,json=payload(c)).status_code==200
    assert client.post(path,headers=hh,json=payload(c,observedIdentity='other')).status_code==409
    for who in ('C1','M2','MH2'):
        assert client.get('/publishing/account-checks/'+c['id']+'/evidence',headers=auth(client,who)).status_code in (403,404)

def test_verified_status_expires_or_is_revoked(client):
    h,e,a=setup(client);c,_=observed(client,h,e,a);assert confirm(client,h,c).status_code==200
    with Session.begin() as s:s.get(AccountCheck,c['id']).valid_until=now()-timedelta(seconds=1)
    assert client.get('/publishing/accounts',headers=h).json()[0]['status']=='unverified'

def test_preflight_never_says_ready_to_publish(client):
    h,e,a=setup(client);w=draft(client,h,channels=['xhs'],destinations={'xhs':a['id']})
    r=client.post('/publishing/works/'+w['id']+'/preflight',headers=h,json={'version':w['version']}).json()
    assert not r['readyToPublish'] and not r['readyForAdapter']

def test_capture_requires_specific_evidence_consent_and_local_api():
    class Page:
        url='https://creator.xiaohongshu.com/account'
        def screenshot(self,**kwargs):raise AssertionError('must not capture without consent')
    answers=iter(['','sample-123','NO'])
    with pytest.raises(ValueError):capture(Page(),{'channel':'xhs','identityKind':'stable_id','leaseId':'x'},lambda _:next(answers))
    with pytest.raises(ValueError):local_api('https://outside.example/')

def test_wrong_worker_cannot_claim(client):
    h,e,a=setup(client);c=begin(client,h,a)
    other=client.post('/publishing/executors',headers=h,json={'name':'other'}).json()
    assert client.post('/publishing/worker/account-checks/'+c['id']+'/claim',headers={'Authorization':'Bearer '+other['token']}).status_code==404

def test_login_window_context_is_scoped_and_does_not_verify(client):
    h,e,a=setup(client)
    r=client.get('/publishing/worker/accounts/'+a['id']+'/login-context',headers={'Authorization':'Bearer '+e['token']})
    assert r.status_code==200 and r.json()['verified'] is False
    assert r.json()['startUrl']=='https://creator.xiaohongshu.com/'
    assert client.get('/publishing/accounts',headers=h).json()[0]['status']=='unverified'
    other=client.post('/publishing/executors',headers=h,json={'name':'wrong'}).json()
    assert client.get('/publishing/worker/accounts/'+a['id']+'/login-context',headers={'Authorization':'Bearer '+other['token']}).status_code==404

def test_manual_login_uses_owned_profile_without_automation(tmp_path,monkeypatch):
    from app.workers.account_browser import open_manual_login
    root=tmp_path/'programs';exe=root/'Microsoft'/'Edge'/'Application'/'msedge.exe'
    exe.parent.mkdir(parents=True);exe.touch()
    monkeypatch.setenv('PROGRAMFILES(X86)',str(root))
    launched=[];prompts=[]
    monkeypatch.setattr('app.workers.account_browser.subprocess.Popen',lambda args,**kw:launched.append(args))
    profile=tmp_path/'owned-profile'
    result=open_manual_login({'accountId':'account','channel':'xhs','startUrl':'https://creator.xiaohongshu.com/'},profile,prompts.append)
    assert launched==[[str(exe),'--user-data-dir='+str(profile),'--no-first-run','--new-window','https://creator.xiaohongshu.com/']]
    assert result['verified'] is False and result['externalSubmission'] is False
    assert prompts
    with pytest.raises(ValueError):open_manual_login({'channel':'xhs','startUrl':'https://other.example/'},profile,prompts.append)
    assert len(launched)==1

def test_manual_login_cannot_capture_or_use_check_mode():
    from app.workers.account_browser import run
    with pytest.raises(ValueError):run('check','http://127.0.0.1:8000','unused',manual_browser=True)

def test_failed_observation_commit_is_auditable(client,monkeypatch):
    h,e,a=setup(client);c=claim(client,e,begin(client,h,a))
    def fail():raise RuntimeError('injected rollback after file write')
    monkeypatch.setattr('app.services.account_checks._after_observation_flush',fail)
    with pytest.raises(RuntimeError):
        client.post('/publishing/worker/account-checks/'+c['id']+'/observe',headers={'Authorization':'Bearer '+e['token']},json=payload(c))
    assert len(audit_orphans()['account_evidence_without_record'])==1
    monkeypatch.setattr('app.services.account_checks._after_observation_flush',lambda:None)
    assert client.post('/publishing/worker/account-checks/'+c['id']+'/observe',headers={'Authorization':'Bearer '+e['token']},json=payload(c)).status_code==200
    assert audit_orphans()['account_evidence_without_record']==[]
