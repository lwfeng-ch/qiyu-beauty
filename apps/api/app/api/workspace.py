from fastapi import APIRouter, Depends
from app.auth import identity
from app.db import Session
from app.services.workspace import snapshot

router = APIRouter(tags=['工作台'])


@router.get('/workspace')
def workspace(actor=Depends(identity)):
    with Session() as s:
        return snapshot(s, actor)
