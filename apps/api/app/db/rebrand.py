"""Rename only the known built-in demonstration store; preserve merchant edits."""
from sqlalchemy import select
from app.db import Session
from app.db.models import Store

LEGACY_NAMES = ('\u82b1\u5e8f\u00b7\u6e56\u6ee8\u4f53\u9a8c\u5e97', '\u6709\u89c9\u00b7\u6e56\u6ee8\u4f53\u9a8c\u5e97')
TARGET_NAME = '栖屿·湖滨体验店'

def rebrand():
    changed = 0
    with Session.begin() as s:
        for row in s.scalars(select(Store).with_for_update()):
            if (row.data.get('sampleDataset') == 'workbench-v1'
                    and row.data.get('name') in LEGACY_NAMES):
                row.data = {**row.data, 'name': TARGET_NAME}
                changed += 1
    return changed

if __name__ == '__main__':
    print(f'Updated {rebrand()} built-in demonstration store(s); custom values preserved.')
