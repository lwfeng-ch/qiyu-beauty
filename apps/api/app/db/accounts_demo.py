"""Explicit synthetic password accounts; reruns never replace existing credentials."""
from sqlalchemy import select
from app.db import Session
from app.db.models import Account, Person
from app.db.demo import DATASET, STORE
from app.services import accounts, booking

DEMO_PASSWORD='Qiyu-demo-2026!'


def seed_accounts():
    added=[]
    with Session.begin() as s:
        for username,pid in [('demo.manager','DEMO_M1'),('demo.frontdesk','DEMO_F1'),('demo.staff','DEMO_E1'),('demo.customer','DEMO_C1')]:
            person=s.get(Person,pid)
            if not person or person.store!=STORE or person.data.get('sampleDataset')!=DATASET:
                raise ValueError('Only the existing synthetic demo identities are supported')
            existing=s.scalar(select(Account).where(Account.username==username))
            if existing:
                if existing.actor!=pid:raise ValueError('Reserved demo username collision')
                continue
            if s.scalar(select(Account.id).where(Account.actor==pid)):continue
            s.add(Account(id=booking.uid(),username=username,actor=pid,password_hash=accounts.hash_password(DEMO_PASSWORD),
                          must_change_password=False,password_changed_at=booking.now()))
            added.append(username)
    return added


if __name__=='__main__':
    print('Synthetic password accounts added: '+', '.join(seed_accounts()))
