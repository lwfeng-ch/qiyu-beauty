"""Personal, resumable work sessions. Only verified service calls can change business facts."""
from datetime import datetime, timedelta
import os
from hashlib import sha256
import json
import re

from sqlalchemy import select

from app.agents import salon_planner as planner
from app.db import Session
from app.db.models import Appointment, Store, Task
from app.db.operations import OperationRecord as Record
from app.services import (ai_observability, booking, copilot_manager, copilot_tasks, copilot_visits, journey, publishing,
                          role_mapping, schedule)

THREAD, TURN, ACTION = 'assistant.thread', 'assistant.turn', 'assistant.action'
EXAMPLES = {
    'manager':['昨天两家店表现怎么样？把需要跟进的事交给员工',
               '给明天下午的空档做推广，语气轻松些', '最近七天哪个项目最受欢迎？渠道获客效果如何？'],
    'customer':['只有半小时，预算三百，帮我看看明天傍晚能约什么',
                '按上次的护理再查一次，明天下午有空吗？','我想先了解眼周护理的步骤和价格'],
    'staff':['下一位顾客做什么？需要准备哪些东西？','整理服务记录：完成基础清洁和补水，顾客希望下次安排在下午。']
}


def _scope(s,p):
    # A previous conversation must not preserve a revoked role, publish grant or store.
    allowed = sorted(role_mapping.permissions_for(p,s))
    if not allowed or (p.role in ('staff','customer') and 'appointment.view' not in allowed) or (
            p.role=='staff' and 'schedule.view' not in allowed):
        booking.fail('FORBIDDEN','当前岗位不能读取服务信息',403)
    stores = []
    if p.role=='manager' and 'analytics.manage' in allowed:
        home=s.get(Store,p.store)
        grants=[v for v in p.data.get('briefReadStores',[]) if isinstance(v,str)]
        stores=sorted(s.scalars(select(Store.id).where(Store.tenant==home.tenant,Store.id.in_(grants))))
    facts=[p.role,role_mapping.role_code(p),p.auth_epoch,p.can_book,p.can_manage_access,allowed,stores,
           publishing.can_publish(s,p) if p.role=='manager' else False]
    return sha256(json.dumps(facts,sort_keys=True).encode()).hexdigest()


def _owner(s,p,kind,rid,scope,lock=False):
    stmt=select(Record).where(Record.id==rid,Record.kind==kind,Record.store==p.store,Record.actor==p.id)
    row=s.scalar(stmt.with_for_update() if lock else stmt)
    if not row or row.data.get('scope')!=scope:
        booking.fail('ASSISTANT_UNAVAILABLE','未找到该会话或权限已变更，请重新发起。',404)
    return row


def _module(p):
    return copilot_manager if p.role=='manager' else copilot_visits


def _opportunities(s,p):
    if p.role=='manager':
        return copilot_manager.opportunities(s,p)
    now=booking.now()
    key=Appointment.staff if p.role=='staff' else Appointment.customer
    base=select(Appointment).where(Appointment.store==p.store,key==p.id)
    upcoming=s.scalar(base.where(Appointment.status.in_(('scheduled','arrived','in_service')),
                         Appointment.end>=now).order_by(Appointment.start))
    active=s.scalar(base.where(Appointment.status.in_(('arrived','in_service'))).order_by(
        Appointment.start.desc()))
    cards=[]
    if p.role=='staff':
        if active:
            cards.append({'title':'进行中的'+active.data['serviceName'],'detail':'整理刚才的服务内容，公开摘要和交接备注分开核对。',
                          'prompt':'为本次服务整理护理记录，我会补充实际过程'})
        if upcoming:
            time=upcoming.start.astimezone(schedule.ZONE).strftime('%m月%d日 %H:%M')
            cards.append({'title':time+'　'+upcoming.data['serviceName'],'detail':'核对本次预约需要的准备事项。',
                          'prompt':EXAMPLES['staff'][0]})
        if not cards:
            cards.append({'title':'核对今天和接下来的日程','detail':'只读取你本人负责的预约。','prompt':EXAMPLES['staff'][0]})
    else:
        last=s.scalar(base.where(Appointment.status=='completed').order_by(Appointment.start.desc()))
        if last:
            cards.append({'title':'再约'+last.data['serviceName'],'detail':'查下一次可用时间，重新核对次卡和预计另付。',
                          'prompt':EXAMPLES['customer'][1]})
        cards.append({'title':'按预算挑选护理','detail':'根据本店项目和本人可用次卡估算。','prompt':EXAMPLES['customer'][0]})
        cards.append({'title':'想先了解再决定','detail':'看时长、步骤和费用，不要求先选美容师。','prompt':EXAMPLES['customer'][2]})
    return cards


def home(s,actor):
    p=booking.current_actor(s,actor)
    _scope(s,p)
    live=planner.enabled(s,p)
    return {'mode':'live' if live else 'local','model':os.getenv('MODEL_NAME') if live else '本地业务规则',
            'greeting':{'manager':'今天想先处理哪件事？','customer':'这次想怎么安排护理？',
                        'staff':'今天的服务，我来帮你准备。'}[p.role],
            'opportunities':_opportunities(s,p),'examples':EXAMPLES[p.role],
            'tasks':copilot_tasks.list_tasks(s,p)}


def _id(*parts):
    return sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()


def _save_actions(s,p,thread,scope,actions,now,group):
    ids=[]
    for data in actions:
        kind=data['kind']
        if kind!='navigate' and not kind.startswith('manager.' if p.role=='manager' else 'visit.'):
            booking.fail('UNSUPPORTED_TOOL','当前身份不支持此操作',403)
        action_id=booking.uid()
        life=5 if kind=='visit.book' else 15
        safe_data={k:data[k] for k in ('kind','title','detail','button','fields','target') if k in data}
        s.add(Record(id=action_id,store=p.store,actor=p.id,kind=ACTION,subject=thread.id,status='pending',
                     data={'scope':scope,'public':safe_data,'payload':data.get('payload',{}),'group':group,
                           'expires':(now+timedelta(minutes=life)).isoformat()},
                     created_at=now,updated_at=now))
        ids.append(action_id)
    s.flush()
    return ids


def _receipt(s,p,scope,receipt):
    result={k:v for k,v in receipt.items() if k in ('message','target','media','taskId')}
    result['actions']=[_public(s,p,scope,i) for i in receipt.get('children',[])]
    return result


def _public(s,p,scope,rid):
    row=_owner(s,p,ACTION,rid,scope)
    result={**row.data['public'],'id':row.id,'dismissed':row.status=='dismissed',
            'expired':row.status=='pending' and datetime.fromisoformat(row.data['expires'])<=booking.now()}
    if row.status=='done':
        result['receipt']=_receipt(s,p,scope,row.data['receipt'])
    return result


def _render(s,p,scope,row):
    data=row.data
    if p.role=='staff' and data.get('visits'):
        visits=data['visits']
        visible=set(s.scalars(select(Appointment.id).where(Appointment.staff==p.id,
                 Appointment.store==p.store,Appointment.id.in_(visits))))
        if visible!=set(visits):
            booking.fail('REASSIGNED','服务安排已调整，历史内容不可查看。请重新打开本人日程。',403)
    return {'threadId':row.subject,'text':data['text'],'mode':data['mode'],'answer':data['answer'],
            'tools':data['tools'],'evidence':data['evidence'],'suggestions':data['suggestions'],
            'actions':[_public(s,p,scope,i) for i in data['actions']]}


def threads(s,actor):
    p=booking.current_actor(s,actor)
    grant=_scope(s,p)
    return [{'id':r.id,'title':r.data['title']} for r in s.scalars(
        select(Record).where(Record.kind==THREAD,Record.actor==p.id,Record.store==p.store)
        .order_by(Record.updated_at.desc()).limit(40)) if r.data.get('scope')==grant]


def history(s,actor,tid):
    p=booking.current_actor(s,actor)
    grant=_scope(s,p)
    _owner(s,p,THREAD,tid,grant)
    rows=s.scalars(select(Record).where(Record.actor==p.id,Record.store==p.store,Record.kind==TURN,
                                         Record.subject==tid).order_by(Record.version.desc()).limit(30))
    return {'turns':list(reversed([_render(s,p,grant,r) for r in rows]))}


def _merged(s,p,text,slots,previous):
    module=_module(p)
    local=planner.local_intents(p.role,text,previous.get('intent'))
    intents=[slots['intent'],*slots.get('additional',[])] if slots else local
    if p.role=='manager':
        # Mixed requests can produce several independent review cards in one response.
        if len(local)>1:
            intents+=local
        elif local[0] in ('manager.trend','manager.channel','manager.popular'):
            explicit = planner.local_intents('manager',text,None)[0]
            if explicit!='manager.review' or re.search('周|月|天|累计|全部时间',text):
                intents=local
    elif p.role=='customer' and local[0]=='handoff':
        intents=['handoff']
    else:
        intents=intents[:1]
    output={key:[] for key in ('actions','suggestions','evidence','tools','visits')}
    answers=[]
    for intent in dict.fromkeys(intents):
        data={**slots,'intent':intent}
        if p.role=='manager' and intent in ('manager.trend','manager.channel','manager.popular'):
            from app.services import copilot_insights
            result=copilot_insights.plan(s,p,text,data,previous)
        else:
            result=module.plan(s,p,text,data,previous)
        if result.get('answer'):
            answers.append(result['answer'])
        for field in ('actions','suggestions','evidence','tools','visits'):
            output[field].extend(result.get(field,[]))
        if result.get('memory') is not None:
            output['memory']={**result['memory'],'intent':intent}
    for k in ('suggestions','evidence','tools'):
        output[k]=list(dict.fromkeys(output[k]))[:12]
    return {**output,'answer':'\n\n'.join(answers)}


def _replay(s,p,rid,body,scope):
    row=s.get(Record,rid)
    if not row:
        return None
    if (row.kind!=TURN or row.actor!=p.id or row.store!=p.store or row.data['scope']!=scope
            or row.data['text']!=body.text or (body.threadId and row.subject!=body.threadId)):
        booking.fail('KEY_REUSED','请求标识已被使用，请重新发送')
    return _render(s,p,scope,row)


def turn(actor,body):
    rid=_id('turn',actor.store,actor.id,body.requestKey)
    with Session() as s:
        p=booking.current_actor(s,actor)
        scope=_scope(s,p)
        if cached:=_replay(s,p,rid,body,scope):
            return cached
        thread=_owner(s,p,THREAD,body.threadId,scope) if body.threadId else None
        previous=thread.data.get('memory',{}) if thread else {}
        version=thread.version if thread else 0
        case = s.get(Task,thread.data['humanTask']) if thread and thread.data.get('humanTask') else None
        human = bool(case and case.human and case.actor==actor.id and case.store==actor.store)
        context=_module(p).context(s,p) if not human and planner.enabled(s,p) else {}
        prompt=None if human else planner.prepare(s,p,body.text,context,previous)
    # Never hold a booking or store lock while waiting for a language service.
    planner.reset_observation(prompt)
    slots = planner.infer(actor.role, prompt)
    observation = planner.last_observation()
    with Session.begin() as telemetry:
        ai_observability.record(telemetry, actor, observation)
    with Session.begin() as s:
        booking.lock_store(s,actor)
        p=booking.current_actor(s,actor)
        if _scope(s,p)!=scope:
            booking.fail('SCOPE_CHANGED','本次权限已变化，请重新提问')
        if cached:=_replay(s,p,rid,body,scope):
            return cached
        now=booking.now()
        if body.threadId:
            thread=_owner(s,p,THREAD,body.threadId,scope,True)
            if version!=thread.version:
                booking.fail('STALE_THREAD','会话已有新进度，请重新打开')
        else:
            thread=Record(id=booking.uid(),store=p.store,kind=THREAD,actor=p.id,status='active',
                          version=0,data={'scope':scope,'title':'本次服务记录' if p.role=='staff' else body.text[:32]},created_at=now)
            s.add(thread)
        result=_merged(s,p,body.text,{'intent':'handoff'} if human else slots,previous)
        if human:
            result['answer']='该会话由店员接待中。确认后将这条补充留言交给店员，或打开原会话。'
            for action in result['actions']:
                if action['kind']=='visit.handoff':
                    action['title']='补充人工留言'
                    action['button']='交给接待人'
                    action['payload']={'taskId':case.id}
        # New requests supersede unconfirmed proposals from the same conversation.
        if version:
            for pending in s.scalars(select(Record).where(Record.store==p.store,Record.actor==p.id,
                    Record.kind==ACTION,Record.subject==thread.id,Record.status=='pending')):
                pending.status='dismissed'
        ids=_save_actions(s,p,thread,scope,result['actions'],now,rid)
        thread.version=version+1
        thread.data={**thread.data,'memory':result.get('memory',{})}
        thread.updated_at=now
        row=Record(id=rid,store=p.store,actor=p.id,kind=TURN,subject=thread.id,version=thread.version,
                   status='ready',created_at=now,updated_at=now,
                   data={'scope':scope,'text':body.text,'visits':result['visits'],'answer':result['answer'],'mode':'live' if slots else 'local',
                         'actions':ids,'suggestions':result['suggestions'],'tools':result['tools'],'evidence':result['evidence']})
        s.add(row)
        s.flush()
        return _render(s,p,scope,row)


def resolve(actor,rid,body,dismiss=False):
    with Session.begin() as s:
        # Media rendering uses the action lock only. Never hold the store lock across FFmpeg.
        p=booking.current_actor(s,actor)
        scope=_scope(s,p)
        preview=_owner(s,p,ACTION,rid,scope)
        media=preview.data['public']['kind']=='manager.promo'
        if not media:
            booking.lock_store(s,actor)
        row=_owner(s,p,ACTION,rid,scope,True)
        s.refresh(row,with_for_update=True)
        if dismiss:
            if row.status=='done':
                booking.fail('ALREADY_DONE','已执行操作不能作为草稿撤回')
            row.status='dismissed'
            return {'message':'已撤回未执行的草稿'}
        digest=_id(body.requestKey,body.fields)
        if row.status=='done' and row.data.get('digest')==digest:
            return _receipt(s,p,scope,row.data['receipt'])
        if row.status!='pending' or datetime.fromisoformat(row.data['expires'])<=booking.now():
            booking.fail('ACTION_EXPIRED','该建议已处理或失效，请重新查询')
        spec=row.data['public']
        if spec['kind']=='navigate':
            booking.fail('NO_ACTION','请直接打开相应页面',422)
        allowed={field['key'] for field in spec.get('fields',[])}
        if set(body.fields)-allowed:
            booking.fail('UNKNOWN_FIELD','包含未授权的修改字段',422)
        fields={f['key']:f.get('value','') for f in spec.get('fields',[])}
        fields.update(body.fields)
        thread=_owner(s,p,THREAD,row.subject,scope,True)
        if media:
            response=copilot_manager._media(s,p,set(role_mapping.permissions_for(p,s)),row.data['payload'],fields)
            if _scope(s,booking.current_actor(s,actor))!=scope:
                booking.fail('SCOPE_CHANGED','制作期间权限变化，未返回素材。')
        else:
            response=_module(p).confirm(s,p,spec['kind'],row.data['payload'],fields,'assist-'+rid)
        now=booking.now()
        children=_save_actions(s,p,thread,scope,response.pop('actions',[]),now,rid)
        if spec['kind'] in ('visit.select','visit.book','visit.waitlist'):
            for other in s.scalars(select(Record).where(Record.store==p.store,Record.actor==p.id,
                    Record.kind==ACTION,Record.subject==thread.id,Record.status=='pending')):
                if other.id!=rid and other.data.get('group')==row.data['group']:
                    other.status='dismissed'
        row.status='done'
        row.version+=1
        row.data={**row.data,'digest':digest,'receipt':{**response,'children':children}}
        if response.get('taskId') and spec['kind']=='visit.handoff':
            thread.data={**thread.data,'humanTask':response['taskId']}
        thread.version+=1
        thread.updated_at=now
        journey.audit(s,p,'assistant.confirmed',action=rid,tool=spec['kind'])
        s.flush()
        return _receipt(s,p,scope,row.data['receipt'])

