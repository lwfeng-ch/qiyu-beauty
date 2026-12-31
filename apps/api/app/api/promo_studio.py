"""Authenticated and non-persistent media previews for the publishing editor."""
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth import identity
from app.services import promo_studio


router = APIRouter(prefix='/publishing/studio', tags=['栖屿推广制作'])


class DraftInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    serviceId: str = Field(min_length=1, max_length=180)
    theme: Literal['relax', 'intro'] = 'relax'


@router.get('/catalog')
def catalog(response: Response, actor=Depends(identity)):
    response.headers['Cache-Control'] = 'no-store'
    return promo_studio.catalog(actor)


@router.post('/generate')
def generate(body: DraftInput, response: Response, actor=Depends(identity)):
    response.headers['Cache-Control'] = 'no-store'
    return promo_studio.generate(actor, body.serviceId, body.theme)
