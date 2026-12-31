from fastapi import APIRouter, Depends, Query

from app.auth import identity
from app.db import Session
from app.services import ai_observability

router = APIRouter(prefix='/ai-quality', tags=['AI 质量'])


@router.get('/summary')
def summary(days: int = Query(default=30, ge=1, le=90), actor=Depends(identity)):
    with Session() as s:
        return ai_observability.summary(s, actor, days)
