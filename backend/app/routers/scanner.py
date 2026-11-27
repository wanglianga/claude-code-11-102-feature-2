"""Supply-scan operator (补扫操作员).

Sees ONLY the one package and the pages this order needs; no candidate identity
and no scoring data.  Any page outside the order's page set is rejected.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import ScanUploadRequest
from ..security import require_roles
from ..services import supplement as supplement_service

router = APIRouter(prefix="/api/scanner", tags=["补扫操作员"])


@router.get("/assignments")
def assignments(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("SCANNER")),
) -> dict:
    return {"orders": supplement_service.scanner_scope(db, actor=user)}


@router.post("/scans")
def upload(
    payload: ScanUploadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("SCANNER")),
) -> dict:
    return supplement_service.scanner_upload(
        db,
        actor=user,
        package_id=payload.package_id,
        physical_page_no=payload.physical_page_no,
        scan_image_ref=payload.scan_image_ref,
        scan_barcode=payload.scan_barcode,
        scan_volume_no=payload.scan_volume_no,
        content_excerpt=payload.content_excerpt,
        content_hash=payload.content_hash,
    )
