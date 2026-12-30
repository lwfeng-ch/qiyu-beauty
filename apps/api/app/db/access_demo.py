"""Explicit one-time access admin bootstrap, restricted to the synthetic demo store."""
from sqlalchemy import select
from app.db import Session
from app.db.models import Store, Person, Event
from app.db.demo import DATASET, STORE
from app.services.booking import uid


def bootstrap():
    with Session.begin() as s:
        store=s.scalar(select(Store).where(Store.id==STORE).with_for_update())
        owner=s.get(Person,'DEMO_M1')
        if (not store or store.data.get('sampleDataset')!=DATASET or not owner or owner.store!=STORE
            or owner.role!='manager' or owner.data.get('sampleDataset')!=DATASET):
            raise ValueError('Only the known synthetic demo administrator can be initialized')
        if store.data.get('accessDemoInitializedV1'):return False
        owner.can_manage_access=True
        store.data={**store.data,'accessDemoInitializedV1':True}
        s.add(Event(id=uid(),actor=owner.id,kind='access.demo_bootstrapped',data={'store':STORE,'synthetic':True}))
        return True


if __name__=='__main__':
    print('Demo access administrator initialized' if bootstrap() else 'Already initialized; permissions preserved')
