from fastapi import APIRouter, Depends
from app.auth import identity
from app.db import Session
from app.services import customer_profile

router = APIRouter(prefix='/customers', tags=['客户经营'])


@router.get('')
def customers(actor=Depends(identity)):
    with Session() as s:
        return customer_profile.list_customers(s, actor)


@router.get('/{cid}/profile')
def profile(cid: str, actor=Depends(identity)):
    with Session() as s:
        _, target = customer_profile.resolve(s, actor, cid)
        return customer_profile.profile(s, target)


@router.get('/{cid}/history')
def history(cid: str, actor=Depends(identity)):
    with Session() as s:
        _, target = customer_profile.resolve(s, actor, cid)
        return customer_profile.history(s, target)
