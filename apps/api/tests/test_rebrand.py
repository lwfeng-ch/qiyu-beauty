from app.db import Session
from app.db.models import Store
from app.db.rebrand import rebrand

LEGACY_1 = '\u82b1\u5e8f\u00b7\u6e56\u6ee8\u4f53\u9a8c\u5e97'
LEGACY_2 = '\u6709\u89c9\u00b7\u6e56\u6ee8\u4f53\u9a8c\u5e97'
TARGET = '栖屿·湖滨体验店'

def test_rebrand_only_exact_builtin_demo_name():
    with Session.begin() as s:
        for key,name,tag in [('BRAND_A',LEGACY_1,'workbench-v1'),
                              ('BRAND_B','用户手动命名','workbench-v1'),
                              ('BRAND_C',LEGACY_1,'user-import')]:
            s.add(Store(id=key,tenant='TEST',data={'name':name,'sampleDataset':tag}))
    assert rebrand()==1 and rebrand()==0
    with Session() as s:
        assert s.get(Store,'BRAND_A').data['name']==TARGET
        assert s.get(Store,'BRAND_B').data['name']=='用户手动命名'
        assert s.get(Store,'BRAND_C').data['name']==LEGACY_1
