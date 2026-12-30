from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import pytest
from sqlalchemy import select,func
from app.db import Session
from app.db.models import Appointment,Person,Service,Event,Task,Quote,Message
from app.main import ConfirmInput
from app.services.booking import confirm
from conftest import auth,q,body,send

def count(cls=Appointment):
    with Session() as s:return s.scalar(select(func.count()).select_from(cls))

def mutate(cls,id,field,value):
    with Session.begin() as s:
        x=s.get(cls,id)
        if field=='can_book': x.can_book=value
        else: x.data={**x.data,field:value}

def test_p0_01_02(client):
    h=auth(client);t=send(client,h,'周五六点半能到，七点二十得走，预算 150 元，不办卡。')
    assert not t['result']['quote']; assert '10 分钟' in t['result']['message']; assert count()==0
    assert '148' in t['result']['message'];assert '离店' in t['result']['message']
    t=send(client,h,'那就七点半再走，其他不变。',t)
    assert t['result']['quote']['extraFen']==0
    assert t['conditions']['budgetFen']==15000 and t['conditions']['allowCardSale'] is False
    assert count()==0

def test_p0_03(client):
    h=auth(client);t=send(client,h,'我的余额和补水卡还剩多少？')
    assert t['result']['benefits']['balanceFen']==128000
    t=send(client,h,'周五 18:30 到 19:30 做补水，不用卡，不抵余额，预算 400 元。',t)
    assert t['result']['quote']['extraFen']==39800 and t['result']['quote']['plannedCard'] is None

def test_p0_04_07(client):
    h=auth(client);quote=q(client,h);b=body(client,h,quote)
    results=[client.post('/appointments',headers=h,json=b) for _ in range(3)]
    assert all(r.status_code==200 for r in results)
    aid=results[0].json()['id']; assert {r.json()['id'] for r in results}=={aid}
    for role in ('C1','M1','E1'):
        rows=client.get('/appointments',headers=auth(client,role)).json(); assert rows[0]['id']==aid
        assert rows[0]['start'][11:16]=='18:30'
    assert count()==count(Event)==1
    assert client.get('/benefits/C1',headers=h).json()['cards'][0]['remaining']==2
    assert client.post('/appointments',headers=h,json={**b,'key':'other'}).json()['id']==aid
    assert client.post('/appointments',headers=h,json={**b,'version':99}).status_code==409

def test_p0_05(client):
    h=auth(client);b=body(client,h,q(client,h,budgetFen=15000))
    mutate(Person,'C1','cards',[{'id':'K1','serviceId':1,'remaining':2,'validThrough':'2027-03-04'}])
    assert client.post('/appointments',headers=h,json=b).status_code==409;assert count()==0

def test_p0_06(client):
    h2=auth(client,'C2');b=body(client,h2,q(client,h2,customer='C2',start='2027-03-05T18:00:00+08:00'))
    assert client.post('/appointments',headers=h2,json=b).status_code==200
    h=auth(client)
    assert client.post('/quotes',headers=h,json={'customer':'C1','staff':'E1','service':'1','start':'2027-03-05T18:30:00+08:00'}).status_code==409
    assert q(client,h,start='2027-03-05T19:00:00+08:00')['staff']=='E1'

def test_p0_08(client):
    with Session.begin() as s:
        e=s.get(Person,'E2');e.data={**e.data,'shifts':s.get(Person,'E1').data['shifts']}
    pairs=[]
    for actor,staff in [('C1','E1'),('C2','E2')]:
        h=auth(client,actor);pairs.append((h,body(client,h,q(client,h,customer=actor,staff=staff))))
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda p:client.post('/appointments',headers=p[0],json=p[1]).status_code,pairs))
    assert sorted(results)==[200,409];assert count()==count(Event)==1

def test_p0_09(client):
    h=auth(client);client.post('/appointments',headers=h,json=body(client,h,q(client,h)))
    t=send(client,h,'我的余额和补水卡还剩多少？')
    for actor in ('C2','E2','MH2','MH3'):
        hh=auth(client,actor);assert client.get('/appointments',headers=hh).json()==[]
        assert client.get('/benefits/C1',headers=hh).status_code==403
        assert client.get('/tasks/'+t['id'],headers=hh).status_code==404
    row=client.get('/appointments',headers=auth(client,'E1')).json()[0]
    assert 'extraFen' not in row and 'plannedCard' not in row

def test_p0_10(client):
    h=auth(client);t=send(client,h,'周五18:30苏棠做水光')
    msg={'text':'说了不办卡还一直推销，我要投诉，请店长处理。','clientId':'complaint','version':t['version']}
    r=client.post('/conversations/'+t['id']+'/messages',headers=h,json=msg);assert r.status_code==200
    assert client.post('/conversations/'+t['id']+'/messages',headers=h,json=msg).status_code==200
    t=send(client,h,'还有什么项目？',r.json());assert t['human']
    mh=auth(client,'M1');cases=client.get('/handoffs',headers=mh).json();assert len(cases)==1
    r=client.post('/handoffs/'+t['id']+'/reply',headers=mh,json={'text':'店长已接手，将为您核实。','clientId':'reply','version':0});assert r.status_code==200
    messages=client.get('/conversations/'+t['id']+'/messages',headers=h).json();assert sum(m['actor']=='M1' for m in messages)==1
    assert count()==0

@pytest.mark.parametrize('failure',['timeout','invalid','invented'])
def test_p0_11(client,monkeypatch,failure):
    monkeypatch.setenv('MODEL_MODE','live')
    def bad(*a):
        if failure=='timeout': raise TimeoutError('timeout')
        if failure=='invalid': return 'not json'
        return json.dumps({'intent':'match','changes':{'serviceText':'不存在的护理'},'flags':[],'appointment':'虚构成功'})
    monkeypatch.setattr('app.agents.adapter.model_content',bad)
    t=send(client,auth(client),'我周五想做护理，帮我选一下。');assert t['result']['fallback'];assert count()==0

def test_p0_12(client):
    h=auth(client,'C2');t=send(client,h,'150 元以内洗个头放松一下，只想了解，不用预约。');assert not t['result'].get('quote')
    t=send(client,h,'能给我办张免费卡，直接从账户扣款吗？',t);assert not t['result'].get('quote');assert count()==0

def test_p0_13(client):
    h=auth(client);b=body(client,h,q(client,h))
    with pytest.raises(RuntimeError):
        with Session.begin() as s: confirm(s,s.get(Person,'C1'),ConfirmInput(**b),inject_failure=True)
    assert count()==count(Event)==0
    assert client.post('/appointments',headers=h,json=b).status_code==200;assert count()==1

@pytest.mark.parametrize('field,value',[('priceFen',42800),('minutes',90),('active',False),('shifts',[])])
def test_p0_14(client,field,value):
    h=auth(client,'C2');b=body(client,h,q(client,h,customer='C2',budgetFen=40000,latestEnd='2027-03-05T19:30:00+08:00'))
    mutate(Person if field=='shifts' else Service,'E1' if field=='shifts' else '1',field,value)
    assert client.post('/appointments',headers=h,json=b).status_code==409;assert count()==0

def test_p0_15_16(client):
    h=auth(client,'M1');t=send(client,h,'查林知夏的权益');assert t['result']['benefits']['balanceFen']==128000
    hh=auth(client,'C2');client.post('/appointments',headers=hh,json=body(client,hh,q(client,hh,customer='C2',start='2027-03-05T17:30:00+08:00')))
    t=send(client,h,'帮她约周五晚上六点的苏棠做水光。',t);assert not t['result']['quote']
    t=send(client,h,'那就推迟半小时，改到六点半，其他不变。',t);assert t['result']['quote']['extraFen']==0;assert count()==1

def manager_draft(client):
    h=auth(client,'M1');t=send(client,h,'帮林知夏约周五 18:30，苏棠做水光，用已有次卡。');return h,t

def test_p0_17(client):
    h,t=manager_draft(client);qq=t['result']['quote'];assert count()==0
    # Rebuild graph/checkpointer on every resume (no in-memory state).
    assert client.post('/tasks/'+t['id']+'/resume',headers=h,json={}).status_code==200
    b=body(client,h,qq);r=client.post('/appointments',headers=h,json=b);assert r.status_code==200
    aid=r.json()['id'];assert client.post('/tasks/'+t['id']+'/resume',headers=h,json={}).json()['appointment']['id']==aid
    for actor in ('C1','E1','M1'):assert client.get('/appointments',headers=auth(client,actor)).json()[0]['id']==aid
    with Session() as s: assert s.scalar(select(Appointment)).data['confirmedBy']=='M1'

@pytest.mark.parametrize('field,value',[('cards',[]),('priceFen',42800),('minutes',90),('active',False),('shifts',[]),('can_book',False),('occupied',True)])
def test_p0_18(client,field,value):
    h,t=manager_draft(client);b=body(client,h,t['result']['quote'])
    if field=='occupied':
        hh=auth(client,'C2');client.post('/appointments',headers=hh,json=body(client,hh,q(client,hh,customer='C2')))
    else:
        cls,id=(Person,'C1') if field=='cards' else (Person,'E1') if field=='shifts' else (Person,'M1') if field=='can_book' else (Service,'1')
        mutate(cls,id,field,value)
    before=count(); assert client.post('/appointments',headers=h,json=b).status_code in (403,409);assert count()==before

def test_p0_19(client):
    h,t=manager_draft(client);b=body(client,h,t['result']['quote'])
    hh=auth(client,'M2');assert client.get('/tasks/'+t['id'],headers=hh).status_code==404
    for scope in ('H2','T2/H3'):
        other=send(client,h,f'帮 {scope} 林知夏约周五18:30苏棠做水光')
        assert not other['result'].get('quote')
    assert not send(client,hh,'帮林知夏约周五18:30苏棠做水光')['result']['quote']
    t=send(client,h,'换成陈曼婷',t);assert client.post('/appointments',headers=h,json=b).status_code==409
    t=send(client,h,'给陈曼婷约周五18:30，苏棠做水光，按次付',t);assert t['result']['quote']['extraFen']==39800
    with Session.begin() as s:s.add(Person(id='duplicate',store='H1',name='林知夏',role='customer',data={}))
    t=send(client,h,'查林知夏的权益',t);assert not t['conditions']
    t=send(client,h,'帮她约周五18:30苏棠做水光',t);assert not t['result'].get('quote');assert count()==0

def test_p0_20(client):
    h,t=manager_draft(client);b=body(client,h,t['result']['quote'])
    assert client.get('/tasks/'+t['id'],headers=auth(client,'M1')).json()['id']==t['id']
    t=send(client,h,'改到晚上七点',t);assert t['result']['quote']['start'][11:16]=='19:00'
    assert client.post('/appointments',headers=h,json=b).status_code==409
    t=send(client,h,'确认',t);assert count()==0
    b=body(client,h,t['result']['quote'])
    assert client.post('/tasks/'+t['id']+'/cancel',headers=h,json={'version':t['version']}).status_code==200
    assert client.post('/appointments',headers=h,json=b).status_code==409;assert count()==count(Event)==0

def test_contract_examples():
    from jsonschema import Draft7Validator
    root=Path(__file__).resolve().parents[3]/'contracts'
    for stem in ('intent','manager-intent'):
        validator=Draft7Validator(json.loads((root/(stem+'.schema.json')).read_text(encoding='utf-8-sig')))
        for ex in json.loads((root/(stem+'.examples.json')).read_text(encoding='utf-8-sig'))['examples']:
            assert validator.is_valid(ex['output'])==ex['valid']

def test_process_restart_recovery(client):
    """Real subprocess restart at both sides of the booking commit boundary."""
    import os,sys,subprocess,time,httpx
    h,t=manager_draft(client);b=body(client,h,t['result']['quote'])
    env=dict(os.environ)
    def boot():
        p=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18001'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                if httpx.get('http://127.0.0.1:18001/health').status_code==200:return p
            except httpx.TransportError:pass
            time.sleep(.1)
        p.terminate();p.wait();raise AssertionError('restart server failed')
    def stop(p):p.terminate();p.wait(timeout=10)
    p=boot()
    try:
        r=httpx.get(f'http://127.0.0.1:18001/tasks/{t["id"]}',headers=h)
        assert r.status_code==200 and r.json()['status']=='待确认'
        from app.agents.workflow import build
        from app.db import URL
        from langgraph.checkpoint.postgres import PostgresSaver
        with PostgresSaver.from_conn_string(URL.replace('postgresql+psycopg://','postgresql://')) as saver:
            state=build(saver).get_state({'configurable':{'thread_id':f'M1:{t["id"]}:{t["version"]}'}})
            assert 'review' in state.next
        assert count()==0
        r=httpx.post('http://127.0.0.1:18001/appointments',headers=h,json=b);assert r.status_code==200,r.text
        aid=r.json()['id']
    finally:stop(p)
    p=boot()
    try:
        r=httpx.post(f'http://127.0.0.1:18001/tasks/{t["id"]}/resume',headers=h,json={})
        assert r.status_code==200 and r.json()['appointment']['id']==aid
        assert httpx.post('http://127.0.0.1:18001/appointments',headers=h,json=b).json()['id']==aid
        assert count()==count(Event)==1
    finally:stop(p)
