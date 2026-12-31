"""Customer registration and local storefront maintenance."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, StringConstraints
from sqlalchemy.exc import IntegrityError

from app.api.accounts import LoginInput
from app.auth import identity
from app.db import Session
from app.services import entry

router = APIRouter(prefix='/entry', tags=['顾客入口与项目资料'])
Shop = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r'^[a-zA-Z0-9]{2,32}$')]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Location(Input):
    shop: Shop


class Registration(LoginInput):
    shop: Shop
    name: str = Field(min_length=1, max_length=30)
    password: SecretStr = Field(min_length=12, max_length=128)


class Visibility(Input):
    current: Shop | None
    enabled: StrictBool


class Details(Input):
    steps: Description
    includes: Description
    extras: Description
    notes: Description


class Revision(Input):
    action: Literal['save', 'approve', 'withdraw']
    version: int = Field(ge=0, strict=True)
    profile: Details | None = None
    confirmed: StrictBool = False


@router.post('/store')
def store(body: Location):
    with Session() as s:
        return {'name': entry.public_store(s, body.shop).data['name']}


@router.post('/register')
def register(body: Registration):
    try:
        with Session.begin() as s:
            return entry.register(s, body)
    except IntegrityError as exc:
        if getattr(exc.orig, 'sqlstate', None) == '23505':
            entry.unavailable_account()
        raise


@router.get('/profiles')
def profiles(actor=Depends(identity)):
    with Session() as s:
        return entry.editor(s, actor)


@router.post('/access')
def access(body: Visibility, actor=Depends(identity)):
    with Session.begin() as s:
        return entry.set_access(s, actor, body)


@router.post('/profiles/{service_id}')
def edit(service_id: str, body: Revision, actor=Depends(identity)):
    with Session.begin() as s:
        return entry.edit(s, actor, service_id, body)
