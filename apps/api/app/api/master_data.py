from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import master_data, role_mapping

router = APIRouter(prefix='/master-data', tags=['主数据'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class RoomInput(Input):
    id: str = Field(min_length=1, max_length=32)
    name: str = Field(max_length=60)
    bedIds: list[str] = Field(default_factory=list, max_length=50)


class SkillInput(Input):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(max_length=60)


class StoreInput(Input):
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=200)
    status: Literal['active', 'paused'] | None = None
    rooms: list[RoomInput] | None = Field(default=None, max_length=50)
    skillTags: list[SkillInput] | None = Field(default=None, max_length=50)


class PersonInput(Input):
    id: str = Field(min_length=1, max_length=64)
    roleCode: str | None = Field(default=None, max_length=64)
    jobTitle: str | None = Field(default=None, max_length=40)
    skills: list[str] | None = Field(default=None, max_length=50)
    services: list[str] | None = Field(default=None, max_length=100)


class ServiceInput(Input):
    id: str = Field(min_length=1, max_length=40)
    name: str | None = Field(default=None, max_length=80)
    priceFen: int | None = Field(default=None, ge=0, le=100_000_000)
    minutes: int | None = Field(default=None, ge=1, le=600)
    active: bool | None = None
    code: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, max_length=40)
    skillTags: list[str] | None = Field(default=None, max_length=50)


class BundleInput(Input):
    store: StoreInput | None = None
    people: list[PersonInput] | None = Field(default=None, max_length=200)
    services: list[ServiceInput] | None = Field(default=None, max_length=200)


@router.get('/role-mappings')
def role_mappings(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return role_mapping.all_mappings(s)


@router.get('/store')
def store(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return master_data.store_view(master_data.store_row(s, actor.store))


@router.get('/people')
def people(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return master_data.people_view(s, actor.store)


@router.get('/services')
def services(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return master_data.services_view(s, actor.store)


@router.get('/rooms')
def rooms(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return master_data.rooms_view(master_data.store_row(s, actor.store))


@router.get('/skills')
def skills(actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        return master_data.skills_view(master_data.store_row(s, actor.store))


@router.post('/validate')
def validate(body: BundleInput, actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'masterdata.view')
        row = master_data.store_row(s, actor.store)
        errors, warnings = master_data.validate_bundle(s, row, body.model_dump())
        return {'valid': not errors, 'errors': errors, 'warnings': warnings}


@router.post('/import')
def import_data(body: BundleInput, actor=Depends(identity)):
    with Session.begin() as s:
        role_mapping.require_permission(s, actor, 'masterdata.manage')
        return master_data.apply_bundle(s, actor, body.model_dump())
