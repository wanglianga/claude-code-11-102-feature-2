"""Supplement reviewer (补正复核员).

Compares the original page against the new scan side by side and decides
whether the new page is the same content (keep scores) or new content (force a
re-review of affected points).  Never sees candidate identity.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import ConfirmPageRequest
from ..security import require_roles
from ..services import supplement as supplement_service

router = APIRouter(prefix="/api/supplement", tags=["补正复核员"])


@router.get("/pending")
def pending(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPPLEMENT_REVIEWER")),
) -> dict:
    return {"pending": supplement_service.pending_scans(db)}


@router.get("/cases")
def cases(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPPLEMENT_REVIEWER")),
) -> dict:
    return {"cases": supplement_service.list_cases(db)}


@router.get("/cases/{case_id}")
def case_detail(
    case_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPPLEMENT_REVIEWER")),
) -> dict:
    return supplement_service.case_detail(db, case_id)


@router.post("/images/{image_id}/confirm")
def confirm(
    image_id: int,
    payload: ConfirmPageRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("SUPPLEMENT_REVIEWER")),
) -> dict:
    return supplement_service.confirm_page(
        db,
        actor=user,
        image_id=image_id,
        outcome=payload.outcome,
        link_outcome=payload.link_outcome,
        reason=payload.reason,
        page_complete=payload.page_complete,
    )
