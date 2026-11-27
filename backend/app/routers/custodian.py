"""Custodian (保管员): owns the physical paper custody chain.

The custodian never sees candidate identity nor reviewer scores; they only move
the paper.  Probe checks (barcode + volume + seal + page count) happen here so a
wrong-volume or same-barcode sibling bundle is caught before any scan.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import MarkUnfoundRequest, OpenRequest, ResealRequest, ResolveAnomalyRequest, RetrieveRequest, ReturnRequest
from ..security import require_roles
from ..services import supplement as supplement_service

router = APIRouter(prefix="/api/custodian", tags=["保管员"])


@router.get("/scanners")
def scanners(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("CUSTODIAN")),
) -> list[dict]:
    """Active supply-scan operators the custodian may hand the paper to."""
    rows = db.execute(
        select(User).where(User.role == "SCANNER", User.is_active.is_(True)).order_by(User.id)
    ).scalars().all()
    return [{"id": u.id, "display_name": u.display_name} for u in rows]


@router.get("/cases")
def cases(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return {"cases": supplement_service.list_cases(db)}


@router.get("/cases/{case_id}")
def case_detail(
    case_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.case_detail(db, case_id)


@router.post("/cases/{case_id}/retrieve")
def retrieve(
    case_id: int,
    payload: RetrieveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.retrieve(
        db,
        actor=user,
        case_id=case_id,
        retrieved_barcode=payload.retrieved_barcode,
        retrieved_volume_no=payload.retrieved_volume_no,
        retrieved_seal_no=payload.retrieved_seal_no,
        retrieved_page_count=payload.retrieved_page_count,
        scanner_user_id=payload.scanner_user_id,
        place=payload.place,
    )


@router.post("/work-orders/{work_order_id}/open")
def open_package(
    work_order_id: int,
    payload: OpenRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.open_package(
        db, actor=user, work_order_id=work_order_id, seal_no=payload.seal_no, place=payload.place
    )


@router.post("/work-orders/{work_order_id}/handover")
def handover(
    work_order_id: int,
    payload: OpenRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.handover_to_scanner(
        db, actor=user, work_order_id=work_order_id, place=payload.place
    )


@router.post("/work-orders/{work_order_id}/return")
def receive_return(
    work_order_id: int,
    payload: ReturnRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.receive_return(
        db,
        actor=user,
        work_order_id=work_order_id,
        returned_page_count=payload.returned_page_count,
        returned_seal_no=payload.returned_seal_no,
        place=payload.place,
    )


@router.post("/work-orders/{work_order_id}/seal")
def reseal(
    work_order_id: int,
    payload: ResealRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.reseal(
        db, actor=user, work_order_id=work_order_id, new_seal_no=payload.new_seal_no, place=payload.place
    )


@router.post("/anomalies/{anomaly_id}/resolve")
def resolve_anomaly(
    anomaly_id: int,
    payload: ResolveAnomalyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.resolve_anomaly(db, actor=user, anomaly_id=anomaly_id, note=payload.note)


@router.post("/cases/{case_id}/mark-unfound")
def mark_unfound(
    case_id: int,
    payload: MarkUnfoundRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CUSTODIAN")),
) -> dict:
    return supplement_service.mark_missing_unfound(db, actor=user, case_id=case_id, note=payload.note)
