from typing import TypedDict
from datetime import datetime,timedelta,timezone
import os
from sqlalchemy import select
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.postgres import PostgresSaver
from app.db import Session, URL
from app.db.models import Person, Task, Message, Quote, Appointment
from app.services.booking import uid, task_owned, quote, benefits, fail, view, lock_store
from .adapter import extract

class State(TypedDict,total=False):
    task: str
    actor: str
    text: str
    version: int
    result: dict
    waiting: bool
    authEpoch: int

def clock(): return datetime.now(timezone(timedelta(hours=8)))
def parse_time(raw):
    if ':' in raw: return raw
    digits={'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'十':10}
    value=raw.replace('晚上','').replace('下午','').split('点')[0]
    hour=digits.get(value)
    if hour is None: raise ValueError('时间不明确')
    # Evening interpretation is displayed for review and never silently submitted.
    if hour<9: hour+=12
    return f'{hour:02d}:'+('30' if '半' in raw else '20' if '二十' in raw else '00')

def state_actor(s,state):
    actor=s.get(Person,state['actor'])
    if not actor or not actor.active or actor.auth_epoch!=state.get('authEpoch',actor.auth_epoch):
        fail('UNAUTHORIZED','身份已失效，请重新登录',401)
    return actor


def plan(state):
    with Session() as s:
        actor=state_actor(s,state); t=task_owned(s,actor,state['task'])
        if t.human: return {'result':{'message':'已转人工，等待店长回复。'},'waiting':False}
    try: intent=extract(state['text'],actor.role)
    except Exception:
        return {'result':{'message':'暂时无法理解，请重试、手动查档或联系店长。','fallback':True},'waiting':False}
    with Session.begin() as s:
        actor=state_actor(s,state); lock_store(s,actor); t=task_owned(s,actor,state['task'])
        if t.human or t.version!=state['version']: return {'result':{'message':'会话已更新，请刷新。'},'waiting':False}
        if t.status in ('已取消','已完成'): return {'result':t.result or {'message':t.status},'waiting':False}
        c=dict(t.conditions); changes=intent['changes']; action=intent['intent']
        if action=='cancel_task':
            t.status='已取消'; t.result={'message':'任务已取消'}; return {'result':t.result,'waiting':False}
        if action=='request_review':
            previous=t.result.get('quote')
            if previous:
                try:
                    fresh=quote(s,actor,previous['conditions'],t)
                    t.result={**t.result,'quote':fresh,'options':[fresh]}
                except __import__('fastapi').HTTPException as exc:
                    t.result={'message':exc.detail['message']}; t.status='待补充'
            return {'result':t.result,'waiting':bool(t.result.get('quote'))}
        if 'customerText' in changes:
            matches=list(s.scalars(select(Person).where(Person.store==actor.store,Person.role=='customer',Person.active.is_(True),Person.name==changes['customerText'])))
            if len(matches)!=1:
                t.conditions={}; t.result={'message':'请明确选择本店顾客，姓名未唯一匹配。'}
                return {'result':t.result,'waiting':False}
            if c.get('customer')!=matches[0].id: c={}
            c['customer']=matches[0].id
        if actor.role=='customer': c['customer']=actor.id
        if not c.get('customer'):
            t.result={'message':'请先指定本店顾客。'}; return {'result':t.result,'waiting':False}
        if action in ('benefits','profile'):
            t.conditions=c; t.result={'benefits':benefits(s,actor,c['customer']),'message':'已查询本店权益。'}
            return {'result':t.result,'waiting':False}
        if action in ('unsupported','clarify') or 'no_booking' in intent['flags']:
            t.result={'message':'当前无法办理该请求，请补充条件或联系门店。'}; return {'result':t.result,'waiting':False}
        if 'dateText' in changes:
            raw=changes['dateText']
            if raw=='周五':
                day=clock().date(); day+=timedelta(days=(4-day.weekday())%7); c['date']=day.isoformat()
            else: c['date']=raw
        for key in ('serviceText','staffText','arrivalText','leaveText','budgetFen','allowExistingCard','allowCardSale'):
            if key in changes: c[key]=changes[key]
        if 'existingCardText' in changes: c['allowExistingCard']='不用' not in changes['existingCardText']
        t.conditions=c; t.result={}; t.status='待补充'
        if not c.get('date') or not c.get('arrivalText'):
            t.result={'message':'请补充预约日期和到店时间。'}; return {'result':t.result,'waiting':False}
        services=list(s.scalars(select(__import__('app.db.models',fromlist=['Service']).Service).where(__import__('app.db.models',fromlist=['Service']).Service.store==actor.store)))
        wanted=c.get('serviceText')
        candidates=[v for v in services if not wanted or wanted in v.data['name']]
        staff=list(s.scalars(select(Person).where(Person.store==actor.store,Person.role=='staff',Person.active.is_(True))))
        staff=[p for p in staff if not c.get('staffText') or c['staffText']==p.name]
        errors=[]; options=[]
        try:
            start=c['date']+'T'+parse_time(c['arrivalText'])+':00+08:00'
            end=c['date']+'T'+parse_time(c['leaveText'])+':00+08:00' if c.get('leaveText') else None
            for v in candidates:
                for p in staff:
                    try:
                        options.append(quote(s,actor,{'customer':c['customer'],'service':v.id,'staff':p.id,'start':start,'latestEnd':end,'budgetFen':c.get('budgetFen'),'allowExistingCard':c.get('allowExistingCard',True)},t))
                    except __import__('fastapi').HTTPException as exc: errors.append(exc.detail['message'])
                    if options: break
        except ValueError: errors.append('时间不明确，请填写日期与 24 小时时间。')
        t.status='待确认' if options else '待补充'
        t.result={'message':'请核对方案，预约不扣款、不扣次。' if options else '；'.join(dict.fromkeys(errors)) or '没有匹配的在售项目或人员。','quote':options[0] if options else None,'options':options,'mode':os.getenv('MODEL_MODE','stub')}
        return {'result':t.result,'waiting':bool(options)}

def wait_review(state):
    interrupt({'task':state['task'],'version':state['version'],'action':'请在界面核对后明确确认'})
    return {}

def read_receipt(state):
    with Session() as s:
        actor=state_actor(s,state); t=task_owned(s,actor,state['task'])
        # Resume never performs a write, even if a caller supplies an approval-like payload.
        if t.result.get('appointment'):
            from app.services.schedule import scoped
            _, _, query = scoped(s, actor)
            current = s.scalar(query.where(Appointment.id == t.result['appointment']['id']))
            if not current: fail('NOT_FOUND','预约不存在或无权查看',404)
            return {'result': {**t.result, 'appointment': view(current, actor.role)}}
        return {'result':t.result}

def build(saver):
    g=StateGraph(State); g.add_node('plan',plan); g.add_node('review',wait_review); g.add_node('read_receipt',read_receipt)
    g.add_edge(START,'plan'); g.add_conditional_edges('plan',lambda s:'review' if s.get('waiting') else END)
    g.add_edge('review','read_receipt'); g.add_edge('read_receipt',END)
    return g.compile(checkpointer=saver)

def run(task,actor,text,version,auth_epoch=None):
    # Separate per-version threads prevent an obsolete review from resuming a new draft.
    if auth_epoch is None:
        with Session() as s:auth_epoch=s.get(Person,actor).auth_epoch
    config={'configurable':{'thread_id':f'{actor}:{task}:{version}'}}
    with PostgresSaver.from_conn_string(URL.replace('postgresql+psycopg://','postgresql://')) as saver:
        result=build(saver).invoke({'task':task,'actor':actor,'text':text,'version':version,'authEpoch':auth_epoch},config)
    return result['result']

def resume(task,actor,version,auth_epoch=None):
    if auth_epoch is None:
        with Session() as s:auth_epoch=s.get(Person,actor).auth_epoch
    with PostgresSaver.from_conn_string(URL.replace('postgresql+psycopg://','postgresql://')) as saver:
        graph=build(saver); config={'configurable':{'thread_id':f'{actor}:{task}:{version}'}}
        snap=graph.get_state(config)
        if snap.next: return graph.invoke(Command(resume=True,update={'authEpoch':auth_epoch}),config)['result']
        return read_receipt({'actor':actor,'task':task,'authEpoch':auth_epoch})['result']
