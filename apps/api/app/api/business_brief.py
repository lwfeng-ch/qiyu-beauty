"""Read-only store brief. Neither the question nor the client determines grants."""
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.auth import identity
from app.db import Session
from app.services.business_brief import build_brief

router = APIRouter(tags=['经营简报'])


class BriefRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(default='', max_length=160)
    scope: Literal['home', 'all'] = 'all'
    kind: Literal['morning', 'handover'] = 'morning'


@router.post('/business-brief')
def brief(body: BriefRequest, response: Response, actor=Depends(identity)):
    response.headers['Cache-Control'] = 'private, no-store'
    with Session() as session:
        # The two ledger days and the reservation queue must describe one snapshot.
        session.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
        return build_brief(session, actor, body.question, body.scope, body.kind)

