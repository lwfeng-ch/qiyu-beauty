"""Optional, repeatable two-store examples for the isolated workbench dataset."""
from datetime import datetime, time, timedelta

from sqlalchemy import text

from app.db import Session
from app.db.demo import DATASET, STORE, tagged
from app.db.models import LedgerOrder, LedgerPayment, LedgerRefund, Person, Store
from app.services import analytics, booking

SECOND = 'DEMO_CX'


def _add_day(session, store_id, day, paid, refunded):
    key = f'BRIEF-{store_id}-{day.isoformat()}'
    order = session.get(LedgerOrder, key)
    if order is not None:
        if order.store != store_id or order.data.get('sampleDataset') != DATASET:
            raise ValueError('经营简报演示订单编号冲突')
        return
    stamp = datetime.combine(day, time(15), tzinfo=analytics.ZONE)
    common = {'store': store_id, 'created_at': stamp}
    session.add(LedgerOrder(id=key, amount_fen=paid,
                            data=tagged({'serviceName': '虚构体验套餐', 'note': '经营简报演示'}), **common))
    session.flush()
    session.add(LedgerPayment(id=key, order_id=key, amount_fen=paid, channel='cash',
                              voucher=key, data=tagged({'note': '经营简报演示'}), **common))
    session.flush()
    if refunded:
        session.add(LedgerRefund(id=key, order_id=key, payment_id=key, amount_fen=refunded,
                                 data=tagged({}), reason='虚构套餐部分退款', **common))


def seed_brief_demo():
    today = booking.now().astimezone(analytics.ZONE).date()
    with Session.begin() as session:
        session.execute(text('SELECT pg_advisory_xact_lock(48201329)'))
        home = session.get(Store, STORE)
        owner = session.get(Person, 'DEMO_M1')
        if (not home or home.tenant != 'DEMO_TENANT' or not owner or owner.store != STORE
                or owner.role != 'manager' or home.data.get('sampleDataset') != DATASET
                or owner.data.get('sampleDataset') != DATASET):
            raise ValueError('请先初始化隔离的虚构体验店')
        second = session.get(Store, SECOND)
        if second is None:
            session.add(Store(id=SECOND, tenant=home.tenant, data=tagged({
                'name': '栖屿·城西店', 'opens': '09:00', 'closes': '21:00', 'step': 30,
                'beds': ['体验床 1'], 'briefSample': True,
            })))
            session.flush()
            # Only grant on initial creation. Reruns must not undo a revocation.
            if 'briefReadStores' not in owner.data:
                owner.data = {**owner.data, 'briefReadStores': [SECOND]}
        elif (second.tenant != home.tenant or second.data.get('sampleDataset') != DATASET
              or second.data.get('briefSample') is not True):
            raise ValueError('经营简报演示门店编号冲突')
        branch = session.get(Person, 'DEMO_M3')
        if branch is None:
            session.add(Person(id='DEMO_M3',store=SECOND,name='吴店长',role='manager',role_code='store_manager',
                               can_book=True,can_manage_access=True,active=True,data=tagged({})))
        elif branch.store != SECOND or branch.data.get('sampleDataset') != DATASET:
            raise ValueError('演示分店账号已被占用')
        for store_id, previous, current, refund in ((STORE, 625000, 560000, 60000),
                                                     (SECOND, 400000, 400000, 0)):
            _add_day(session, store_id, today - timedelta(days=2), previous, 0)
            _add_day(session, store_id, today - timedelta(days=1), current, refund)


if __name__ == '__main__':
    seed_brief_demo()
    print('栖屿虚构经营简报样本已就绪，已有账本记录不覆盖。')

