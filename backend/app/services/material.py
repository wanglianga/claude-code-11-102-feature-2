"""Material availability: which pages a scoring point needs, and whether they
are actually scanned, accepted and confirmed.

A point is scorable only when every physical page in its cited range has an
ACCEPTED image.  A page with only a QUARANTINED re-scan is *not* scorable yet
and a page with no image at all is missing — a missing page is NEVER treated
as a blank answer worth zero.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    BLOCK_MATERIAL_MISSING,
    BLOCK_MATERIAL_UNCONFIRMED,
    IMAGE_ACCEPTED,
    IMAGE_QUARANTINED,
    MATERIAL_BLOCKED,
    MATERIAL_COMPLETE,
    PAGE_MISSING,
    PAGE_PRESENT,
    PAGE_QUARANTINED,
)
from ..models import (
    PackagePage,
    PageImage,
    PointMaterial,
    PointPageRange,
    ScriptPackage,
)


def package_for_script(db: Session, script_id: int) -> ScriptPackage | None:
    return db.execute(
        select(ScriptPackage).where(ScriptPackage.script_id == script_id)
    ).scalar_one_or_none()


def page_records(db: Session, package_id: int) -> list[PackagePage]:
    return list(
        db.execute(
            select(PackagePage)
            .where(PackagePage.package_id == package_id)
            .order_by(PackagePage.physical_page_no)
        ).scalars()
    )


def accepted_image(db: Session, page: PackagePage) -> PageImage | None:
    return db.execute(
        select(PageImage).where(
            PageImage.page_id == page.id, PageImage.status == IMAGE_ACCEPTED
        )
    ).scalar_one_or_none()


def latest_image(db: Session, page: PackagePage) -> PageImage | None:
    return db.execute(
        select(PageImage).where(PageImage.page_id == page.id).order_by(PageImage.id.desc())
    ).scalars().first()


def quarantined_image(db: Session, page: PackagePage) -> PageImage | None:
    return db.execute(
        select(PageImage).where(
            PageImage.page_id == page.id, PageImage.status == IMAGE_QUARANTINED
        ).order_by(PageImage.id.desc())
    ).scalars().first()


def point_ranges(db: Session, package_id: int) -> dict[str, PointPageRange]:
    rows = db.execute(
        select(PointPageRange).where(PointPageRange.package_id == package_id)
    ).scalars()
    return {r.point_key: r for r in rows}


def point_material(db: Session, package_id: int, point_key: str) -> PointMaterial | None:
    return db.execute(
        select(PointMaterial).where(
            PointMaterial.package_id == package_id, PointMaterial.point_key == point_key
        )
    ).scalar_one_or_none()


def _block_for_page(db: Session, page: PackagePage) -> str | None:
    """None if the page has accepted material; otherwise the block reason."""
    if accepted_image(db, page) is not None:
        return None
    if quarantined_image(db, page) is not None:
        return BLOCK_MATERIAL_UNCONFIRMED
    return BLOCK_MATERIAL_MISSING


def point_pages(package_id: int, rng: PointPageRange | None) -> list[int]:
    if rng is None:
        return []
    return list(range(rng.start_page, rng.end_page + 1))


def summarize_package(db: Session, package_id: int | None) -> dict:
    """A reviewer-safe structural summary of the package (no candidate data)."""
    if package_id is None:
        return {
            "package_id": None,
            "barcode": None,
            "volume_no": None,
            "page_count": 0,
            "pages": [],
            "digitally_complete": False,
            "paper_returned": False,
            "current_seal_no": None,
        }
    package = db.get(ScriptPackage, package_id)
    pages = page_records(db, package_id)
    page_rows = []
    for p in pages:
        img = accepted_image(db, p)
        page_rows.append(
            {
                "physical_page_no": p.physical_page_no,
                "status": p.status,
                "has_accepted_image": img is not None,
                "scan_image_ref": img.scan_image_ref if img else None,
                "sequence_no": img.sequence_no if img else None,
            }
        )
    return {
        "package_id": package.id,
        "barcode": package.barcode,
        "volume_no": package.volume_no,
        "page_count": len(pages),
        "pages": page_rows,
        "digitally_complete": all(p["has_accepted_image"] for p in page_rows) if page_rows else False,
        "current_seal_no": package.current_seal_no,
    }


def point_material_status(db: Session, script_id: int, point_key: str) -> dict:
    """Evaluability of one point: complete, or blocked by missing/unconfirmed pages."""
    package = package_for_script(db, script_id)
    if package is None:
        # No physical package recorded (legacy text-only script): treat as complete.
        return {
            "point_key": point_key,
            "material_status": MATERIAL_COMPLETE,
            "block_reason": None,
            "block_label": None,
            "page_refs": [],
            "missing_pages": [],
            "unconfirmed_pages": [],
            "material_revision": 0,
        }
    rng = point_ranges(db, package.id).get(point_key)
    pages = point_pages(package.id, rng)
    by_no = {p.physical_page_no: p for p in page_records(db, package.id)}
    missing: list[int] = []
    unconfirmed: list[int] = []
    for no in pages:
        page = by_no.get(no)
        if page is None:
            # No physical page record for a cited page: genuinely missing.
            missing.append(no)
            continue
        block = _block_for_page(db, page)
        if block == BLOCK_MATERIAL_MISSING:
            missing.append(no)
        elif block == BLOCK_MATERIAL_UNCONFIRMED:
            unconfirmed.append(no)
    mat = point_material(db, package.id, point_key)
    if missing:
        status, reason = MATERIAL_BLOCKED, BLOCK_MATERIAL_MISSING
    elif unconfirmed:
        status, reason = MATERIAL_BLOCKED, BLOCK_MATERIAL_UNCONFIRMED
    else:
        status, reason = MATERIAL_COMPLETE, None
    return {
        "point_key": point_key,
        "material_status": status,
        "block_reason": reason,
        "page_refs": pages,
        "missing_pages": missing,
        "unconfirmed_pages": unconfirmed,
        "material_revision": mat.revision if mat else 0,
        "start_page": rng.start_page if rng else None,
        "end_page": rng.end_page if rng else None,
        "requires_continuity": bool(rng.requires_continuity) if rng else False,
    }


def script_material_status(db: Session, script_id: int, point_keys: list[str]) -> dict[str, dict]:
    return {key: point_material_status(db, script_id, key) for key in point_keys}


def blocked_points(db: Session, script_id: int, point_keys: list[str]) -> dict[str, dict]:
    """Points that cannot currently be scored from the material basis."""
    out = {}
    for key, status in script_material_status(db, script_id, point_keys).items():
        if status["material_status"] != MATERIAL_COMPLETE:
            out[key] = status
    return out


def page_status_summary(db: Session, package_id: int | None) -> dict:
    if package_id is None:
        return {"total": 0, "present": 0, "missing": 0, "quarantined": 0}
    pages = page_records(db, package_id)
    counts = {PAGE_PRESENT: 0, PAGE_MISSING: 0, PAGE_QUARANTINED: 0}
    for p in pages:
        counts[p.status] = counts.get(p.status, 0) + 1
    return {
        "total": len(pages),
        "present": counts.get(PAGE_PRESENT, 0),
        "missing": counts.get(PAGE_MISSING, 0),
        "quarantined": counts.get(PAGE_QUARANTINED, 0),
    }
