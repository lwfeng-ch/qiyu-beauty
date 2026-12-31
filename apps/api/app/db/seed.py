"""Idempotent synthetic seed. Never modifies existing rows."""
import json
from pathlib import Path
from . import Session
from .models import Store, Person, Service
from .publishing import PublishGrant, PublishScope
from app.services.role_mapping import seed_defaults as seed_role_mappings

def seed():
    fixture = json.loads((Path(__file__).resolve().parents[4] / 'acceptance/cases.json').read_text(encoding='utf-8-sig'))['fixtures']
    with Session.begin() as s:
        seed_role_mappings(s)
        for sid, tenant in [('H1','T1'),('H2','T1'),('H3','T2')]:
            if not s.get(Store, sid):
                s.add(Store(id=sid, tenant=tenant, data={'name': '杭州湖滨店' if sid=='H1' else '隔离测试店', 'opens':'09:00', 'closes':'21:00','step':30,'beds':['B1']}))
        s.flush()
        people = [(c['id'],c['name'],'customer',False,c) for c in fixture['customers']]
        people += [('M1','林店长','manager',True,{}),('M2','只读同事','manager',False,{})]
        for e in fixture['staff']:
            people.append((e['id'],e['name'],'staff',False,{'services':[str(x) for x in e['serviceIds']], 'shifts':[x for x in fixture['shifts'] if x['staffId']==e['id']]}))
        for pid,name,role,book,data in people:
            if not s.get(Person,pid): s.add(Person(id=pid,store='H1',name=name,role=role,can_book=book,data=data,can_manage_access=(pid=='M1')))
        for sid in ('H2','H3'):
            for prefix,role in [('M','manager'),('C','customer')]:
                pid=prefix+sid
                if not s.get(Person,pid): s.add(Person(id=pid,store=sid,name='隔离账号',role=role,role_code='store_manager' if role=='manager' else 'customer',can_book=False,data={}))
        for v in fixture['services']:
            if not s.get(Service,str(v['id'])): s.add(Service(id=str(v['id']),store='H1',data=v))
        s.flush()
        for sid in ('H1','H2','H3'):
            if not s.get(PublishScope,sid): s.add(PublishScope(store=sid))
        if not s.get(PublishGrant,('H1','M1')):
            s.add(PublishGrant(store='H1',actor='M1',allowed=True))
    print('虚构种子已就绪；已有数据保留。')

if __name__ == '__main__': seed()
