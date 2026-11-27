"""Missing-page supplement & physical custody workflow.

Roles (each only sees what its job needs):

* REVIEWER raises a supplement case citing the missing physical page(s), but
  never learns candidate identity or receives the raw new scan.
* CUSTODIAN owns the paper: retrieve → open → hand paper to scanner → receive
  paper back → verify seal/count → reseal.  Scanning success is NOT proof the
  paper came back; the two are settled separately.
* SCANNER (补扫操作员) only ever receives the one package + the pages this order
  needs.  It uploads scans scoped to those pages.
* SUPPLEMENT_REVIEWER compares original vs new image side by side, decides
  whether the new page is the *same content* or *new content*, confirms the
  page, and triggers re-review when content materially changes.

Hard rules enforced here:

* A missing page is never treated as a blank answer (no zero fill).
* A new upload never deletes an unrelated original page's accepted image.
* A same-barcode sibling package cannot overwrite this package by barcode alone.
* A submission filed under an older material revision is rejected (STALE_MATERIAL).
* "Pages confirmed" and "paper returned" are separate settlements; the case is
  restored only when BOTH are cleared.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    ANOMALY_PAGE_COUNT_MISMATCH,
    ANOMALY_SEAL_MISMATCH,
    ANOMALY_UNRESOLVED_MISSING,
    CASE_AWAITING_CUSTODY,
    CASE_CLOSED_UNRESOLVED,
    CASE_OPEN,
    CASE_RESTORED,
    IMAGE_ACCEPTED,
    IMAGE_QUARANTINED,
    IMAGE_REJECTED,
    IMAGE_SUPERSEDED,
    LINK_DIFFERENT_VOLUME,
    LINK_OTHER_PAGE,
    LINK_SAME_PAGE_NEW_IMAGE,
    LINK_SAME_PAGE_REPLACEMENT,
    OUTCOME_NEW_CONTENT,
    OUTCOME_REJECTED,
    OUTCOME_SAME_CONTENT,
    PAGE_MISSING,
    PAGE_PRESENT,
    PAGE_QUARANTINED,
    SCOPE_FULL,
    SCOPE_TARGETED,
    TASK_CANCELLED,
    TASK_OPEN,
    WO_OPENED,
    WO_REQUESTED,
    WO_RETRIEVED,
    WO_RETURNED,
    WO_SCANNING,
    WO_SEALED,
)
from ..errors import bad_request, conflict, forbidden, not_found, precondition
from ..models import (
    CustodyAnomaly,
    CustodyEvent,
    DispatchPlan,
    PackagePage,
    PageConfirmation,
    PageImage,
    PointMaterial,
    PointPageRange,
    RetrievalWorkOrder,
    Script,
    ScriptPackage,
    SupplementCase,
    Task,
    TaskCoverage,
    User,
)
from .common import audit, lock_script, now_utc, point_keys_of, rubric_points
from .material import (
    accepted_image,
    page_records,
    point_material_status,
    point_ranges,
    quarantined_image,
)


# ---------------------------------------------------------------------------
# lookups & serialisation
# ---------------------------------------------------------------------------
def _case_or_404(db: Session, case_id: int) -> SupplementCase:
    case = db.get(SupplementCase, case_id)
    if case is None:
        raise not_found("补正案件不存在")
    return case


def _work_order_for_case(db: Session, case_id: int) -> RetrievalWorkOrder | None:
    return db.execute(
        select(RetrievalWorkOrder)
        .where(RetrievalWorkOrder.case_id == case_id)
        .order_by(RetrievalWorkOrder.id.desc())
    ).scalars().first()


def _work_order_or_404(db: Session, wo_id: int) -> RetrievalWorkOrder:
    wo = db.get(RetrievalWorkOrder, wo_id)
    if wo is None:
        raise not_found("纸卷调阅工单不存在")
    return wo


def _package_or_404(db: Session, package_id: int) -> ScriptPackage:
    pkg = db.get(ScriptPackage, package_id)
    if pkg is None:
        raise not_found("试卷包不存在")
    return pkg


def _case_points(case: SupplementCase) -> list[str]:
    return list(case.affected_point_keys or [])


def _log_event(
    db: Session,
    *,
    wo: RetrievalWorkOrder,
    action: str,
    actor: User | None,
    place: str | None = None,
    detail: dict | None = None,
) -> None:
    db.add(
        CustodyEvent(
            work_order_id=wo.id,
            action=action,
            actor_user_id=actor.id if actor else None,
            place=place,
            detail=detail or {},
        )
    )


def _raise_anomaly(db: Session, *, wo: RetrievalWorkOrder, kind: str, detail: dict, actor: User | None) -> CustodyAnomaly:
    anomaly = CustodyAnomaly(
        work_order_id=wo.id, kind=kind, detail=detail, status="OPEN",
        raised_by=actor.id if actor else None,
    )
    db.add(anomaly)
    return anomaly


def _image_detail(db: Session, image: PageImage | None) -> dict | None:
    if image is None:
        return None
    return {
        "image_id": image.id,
        "scan_image_ref": image.scan_image_ref,
        "scan_barcode": image.scan_barcode,
        "volume_no": image.volume_no,
        "content_hash": image.content_hash,
        "content_excerpt": image.content_excerpt,
        "status": image.status,
        "sequence_no": image.sequence_no,
        "scanned_at": image.scanned_at.isoformat() if image.scanned_at else None,
    }


def case_payload(db: Session, case: SupplementCase) -> dict:
    package = db.get(ScriptPackage, case.package_id)
    script = db.get(Script, case.script_id)
    pages = []
    for page in page_records(db, case.package_id):
        pages.append(
            {
                "page_id": page.id,
                "physical_page_no": page.physical_page_no,
                "status": page.status,
                "accepted_image": _image_detail(db, accepted_image(db, page)),
                "quarantined_image": _image_detail(db, quarantined_image(db, page)),
            }
        )
    wo = _work_order_for_case(db, case.id)
    confirmations = db.execute(
        select(PageConfirmation).where(PageConfirmation.case_id == case.id).order_by(PageConfirmation.id)
    ).scalars().all()
    anomalies = []
    if wo is not None:
        anomalies = db.execute(
            select(CustodyAnomaly).where(CustodyAnomaly.work_order_id == wo.id).order_by(CustodyAnomaly.id)
        ).scalars().all()
    return {
        "case_id": case.id,
        "script_id": case.script_id,
        "script_code": script.script_code if script else None,
        "package_id": case.package_id,
        "package_no": package.id if package else None,
        "barcode": package.barcode if package else None,
        "volume_no": package.volume_no if package else None,
        "current_seal_no": package.current_seal_no if package else None,
        "scope": case.scope,
        "status": case.status,
        "reason": case.reason,
        "missing_page_nos": list(case.missing_page_nos or []),
        "affected_point_keys": _case_points(case),
        "opened_at": case.opened_at.isoformat() if case.opened_at else None,
        "closed_at": case.closed_at.isoformat() if case.closed_at else None,
        "close_note": case.close_note,
        "pages": pages,
        "work_order": work_order_payload(db, wo) if wo else None,
        "confirmations": [_confirmation_payload(c) for c in confirmations],
        "anomalies": [_anomaly_payload(a) for a in anomalies],
    }


def _confirmation_payload(c: PageConfirmation) -> dict:
    return {
        "confirmation_id": c.id,
        "page_id": c.page_id,
        "image_id": c.image_id,
        "outcome": c.outcome,
        "link_outcome": c.link_outcome,
        "reason": c.reason,
        "affects_points": list(c.affects_points or []),
        "confirmed_by": c.confirmed_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


def _anomaly_payload(a: CustodyAnomaly) -> dict:
    return {
        "anomaly_id": a.id,
        "kind": a.kind,
        "detail": a.detail,
        "status": a.status,
        "raised_at": a.raised_at.isoformat() if a.raised_at else None,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "resolution_note": a.resolution_note,
    }


def work_order_payload(db: Session, wo: RetrievalWorkOrder) -> dict:
    case = db.get(SupplementCase, wo.case_id)
    package = db.get(ScriptPackage, wo.package_id)
    scanner = db.get(User, wo.scanner_user_id) if wo.scanner_user_id else None
    events = db.execute(
        select(CustodyEvent).where(CustodyEvent.work_order_id == wo.id).order_by(CustodyEvent.id)
    ).scalars().all()
    anomalies = db.execute(
        select(CustodyAnomaly).where(CustodyAnomaly.work_order_id == wo.id).order_by(CustodyAnomaly.id)
    ).scalars().all()
    return {
        "work_order_id": wo.id,
        "case_id": wo.case_id,
        "package_id": wo.package_id,
        "status": wo.status,
        "scope": case.scope if case else None,
        "barcode": wo.barcode,
        "package_barcode": package.barcode if package else None,
        "volume_no": wo.volume_no,
        "package_volume_no": package.volume_no if package else None,
        "page_count": wo.page_count,
        "prior_seal_no": wo.prior_seal_no,
        "reissued_seal_no": wo.reissued_seal_no,
        "retrieved_barcode": wo.retrieved_barcode,
        "retrieved_volume_no": wo.retrieved_volume_no,
        "retrieved_seal_no": wo.retrieved_seal_no,
        "retrieved_page_count": wo.retrieved_page_count,
        "pages_confirmed": wo.pages_confirmed_at is not None,
        "paper_returned": wo.paper_returned_at is not None,
        "sealed": wo.sealed_at is not None,
        "cap_granted": wo.cap_granted,
        "scanner_user_id": wo.scanner_user_id,
        "scanner_name": scanner.display_name if scanner else None,
        "missing_page_nos": list(case.missing_page_nos or []) if case else [],
        "events": [
            {
                "event_id": e.id,
                "action": e.action,
                "actor_user_id": e.actor_user_id,
                "place": e.place,
                "detail": e.detail,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
        "anomalies": [_anomaly_payload(a) for a in anomalies],
    }


# ---------------------------------------------------------------------------
# raising a supplement case (reviewer)
# ---------------------------------------------------------------------------
def material_view_for_task(db: Session, task: Task) -> dict:
    """Reviewer-safe material status of a task's covered points (no identity)."""
    script = task.script
    keys = list(task.covered_point_keys or []) if task.mode == "WHOLE_SCRIPT" else [task.point_key]
    points = []
    for key in keys:
        status = point_material_status(db, script.id, key)
        rng = None
        package = db.execute(
            select(ScriptPackage).where(ScriptPackage.script_id == script.id)
        ).scalar_one_or_none()
        if package is not None:
            rng = point_ranges(db, package.id).get(key)
        points.append(
            {
                "point_key": key,
                "material_status": status["material_status"],
                "block_reason": status["block_reason"],
                "page_refs": status["page_refs"],
                "missing_pages": status["missing_pages"],
                "unconfirmed_pages": status["unconfirmed_pages"],
                "start_page": rng.start_page if rng else None,
                "end_page": rng.end_page if rng else None,
                "requires_continuity": bool(rng.requires_continuity) if rng else False,
            }
        )
    cases = db.execute(
        select(SupplementCase).where(SupplementCase.script_id == script.id).order_by(SupplementCase.id.desc())
    ).scalars().all()
    return {
        "points": points,
        "open_cases": [
            {
                "case_id": c.id,
                "status": c.status,
                "scope": c.scope,
                "missing_page_nos": list(c.missing_page_nos or []),
                "affected_point_keys": list(c.affected_point_keys or []),
                "opened_at": c.opened_at.isoformat() if c.opened_at else None,
            }
            for c in cases
            if c.status != CASE_RESTORED
        ],
    }


def raise_case(
    db: Session,
    *,
    actor: User,
    task: Task,
    missing_page_nos: list[int],
    reason: str,
    scope: str = SCOPE_TARGETED,
) -> dict:
    if task.reviewer_user_id != actor.id:
        raise forbidden("只有该任务的评阅人可以发起补正")
    if scope not in (SCOPE_TARGETED, SCOPE_FULL):
        raise bad_request("补正范围只能是定点补扫或整包补扫", "INVALID_SCOPE")
    if not missing_page_nos:
        raise bad_request("请指明缺失的物理页码", "MISSING_PAGE_NUMBERS")
    script = lock_script(db, task.script_id)
    package = db.execute(
        select(ScriptPackage).where(ScriptPackage.script_id == script.id)
    ).scalar_one_or_none()
    if package is None:
        raise precondition("该答卷没有可补正的纸质试卷包", "NO_PACKAGE")
    existing = db.execute(
        select(SupplementCase).where(
            SupplementCase.package_id == package.id,
            SupplementCase.status.in_((CASE_OPEN, CASE_AWAITING_CUSTODY)),
        )
    ).scalars().first()
    if existing is not None:
        raise conflict(
            "该试卷包已有进行中的补正案件，请勿重复发起",
            "CASE_EXISTS",
            case_id=existing.id,
        )

    pages_by_no = {p.physical_page_no: p for p in page_records(db, package.id)}
    unknown = [n for n in missing_page_nos if n not in pages_by_no]
    if unknown:
        raise bad_request(f"试卷包不存在页码：{unknown}", "UNKNOWN_PAGE")
    # For a *targeted* case, only pages that genuinely lack an accepted image may
    # be raised (you don't re-scan a page that is fine).  A *full* package re-scan
    # legitimately re-scans already-present pages for a page-order/binding check.
    if scope == SCOPE_TARGETED:
        already = [
            n for n in missing_page_nos
            if pages_by_no[n].status == PAGE_PRESENT and accepted_image(db, pages_by_no[n]) is not None
        ]
        if already:
            raise bad_request(f"页码 {already} 已有确认扫描，无需定点补扫；如需整包复核请选择整包补扫", "PAGE_NOT_MISSING")

    # Which points cite any of these pages (and thus cannot be scored now).
    ranges = point_ranges(db, package.id)
    affected = []
    for key in point_keys_of(script):
        rng = ranges.get(key)
        if rng is None:
            continue
        span = range(rng.start_page, rng.end_page + 1)
        if any(n in span for n in missing_page_nos):
            affected.append(key)
    if not affected:
        raise bad_request("所列页码不在任何评分点的页码范围中", "PAGES_NOT_REFERENCED")

    for n in missing_page_nos:
        pages_by_no[n].status = PAGE_MISSING
    case = SupplementCase(
        script_id=script.id,
        package_id=package.id,
        scope=scope,
        status=CASE_OPEN,
        reason=reason.strip(),
        missing_page_nos=sorted(set(missing_page_nos)),
        affected_point_keys=affected,
        opened_by=actor.id,
    )
    db.add(case)
    db.flush()

    audit(
        db, actor_user_id=actor.id, action="supplement_case_raised", entity_type="supplement_case",
        entity_id=case.id,
        detail={
            "package_id": package.id,
            "missing_page_nos": sorted(set(missing_page_nos)),
            "affected_point_keys": affected,
            "scope": scope,
        },
    )
    db.commit()
    return case_payload(db, case)


# ---------------------------------------------------------------------------
# custody chain (custodian)
# ---------------------------------------------------------------------------
def _expected_pages(case: SupplementCase, wo: RetrievalWorkOrder) -> list[int]:
    if case.scope == SCOPE_FULL:
        return list(range(1, wo.page_count + 1))
    return sorted(set(case.missing_page_nos or []))


def retrieve(
    db: Session,
    *,
    actor: User,
    case_id: int,
    retrieved_barcode: str,
    retrieved_volume_no: str,
    retrieved_seal_no: str | None,
    retrieved_page_count: int,
    scanner_user_id: int,
    place: str | None = None,
) -> dict:
    case = _case_or_404(db, case_id)
    if case.status != CASE_OPEN:
        raise conflict("该补正案件当前不可调阅", "CASE_NOT_OPEN", status=case.status)
    package = _package_or_404(db, case.package_id)
    wo = _work_order_for_case(db, case.id)
    if wo is None:
        wo = RetrievalWorkOrder(
            case_id=case.id,
            package_id=package.id,
            status=WO_REQUESTED,
            barcode=package.barcode,
            volume_no=package.volume_no,
            page_count=len(page_records(db, package.id)),
            prior_seal_no=package.current_seal_no,
            requested_by=actor.id,
        )
        db.add(wo)
        db.flush()
        _log_event(db, wo=wo, action="RETRIEVAL_REQUESTED", actor=actor, place=place)

    if wo.status != WO_REQUESTED:
        raise conflict("调阅工单已调出或已推进，不能重复调出", "WO_ALREADY_RETRIEVED", status=wo.status)

    anomalies: list[CustodyAnomaly] = []
    # Wrong-volume guard: the retrieved probe must match this package's barcode
    # AND the barcode alone is insufficient — volume_no must match too, so a
    # same-barcode sibling package is never mistaken for this one.
    if retrieved_barcode != package.barcode:
        anomalies.append(
            _raise_anomaly(db, wo=wo, kind="WRONG_BARCODE", actor=actor,
                           detail={"expected": package.barcode, "found": retrieved_barcode})
        )
    if retrieved_volume_no != package.volume_no:
        anomalies.append(
            _raise_anomaly(db, wo=wo, kind="WRONG_VOLUME", actor=actor,
                           detail={"expected": package.volume_no, "found": retrieved_volume_no,
                                   "reason": "同条码不同卷本，条码相同不能覆盖"})
        )
    if anomalies:
        db.flush()
        db.commit()
        raise conflict(
            "调出的纸包与调阅清单不符：请核对卷本后重新调出",
            "WRONG_VOLUME",
            case_id=case.id,
            work_order_id=wo.id,
            anomalies=[a.kind for a in anomalies],
        )

    wo.retrieved_barcode = retrieved_barcode
    wo.retrieved_volume_no = retrieved_volume_no
    wo.retrieved_seal_no = retrieved_seal_no
    wo.retrieved_page_count = retrieved_page_count
    wo.status = WO_RETRIEVED
    wo.retrieved_by = actor.id
    scanner = db.get(User, scanner_user_id)
    if scanner is None or not scanner.is_active or scanner.role != "SCANNER":
        raise bad_request("补扫操作员账号无效", "SCANNER_INVALID")
    wo.scanner_user_id = scanner.id
    _log_event(db, wo=wo, action="RETRIEVED", actor=actor, place=place,
               detail={"barcode": retrieved_barcode, "volume_no": retrieved_volume_no,
                       "seal_no": retrieved_seal_no})
    audit(db, actor_user_id=actor.id, action="package_retrieved", entity_type="work_order",
          entity_id=wo.id, detail={"case_id": case.id})
    db.commit()
    return work_order_payload(db, wo)


def open_package(
    db: Session,
    *,
    actor: User,
    work_order_id: int,
    seal_no: str | None,
    place: str | None = None,
) -> dict:
    wo = _work_order_or_404(db, work_order_id)
    if wo.status != WO_RETRIEVED:
        raise conflict("只有已调出的纸包可以开封", "WO_NOT_RETRIEVED", status=wo.status)
    case = db.get(SupplementCase, wo.case_id)
    # Seal must match the recorded prior seal (if one is recorded) before opening.
    if wo.prior_seal_no and seal_no and seal_no != wo.prior_seal_no:
        _raise_anomaly(db, wo=wo, kind=ANOMALY_SEAL_MISMATCH, actor=actor,
                       detail={"expected": wo.prior_seal_no, "found": seal_no})
        db.commit()
        raise conflict("封条号与登记不符，不能开封；已记录保管异常", "SEAL_MISMATCH",
                       work_order_id=wo.id)
    # Physical count check against the retrieval manifest.
    expected = wo.page_count
    if wo.retrieved_page_count is not None and wo.retrieved_page_count != expected:
        _raise_anomaly(db, wo=wo, kind=ANOMALY_PAGE_COUNT_MISMATCH, actor=actor,
                       detail={"expected": expected, "found": wo.retrieved_page_count})
        db.commit()
        raise conflict("实物页数与调阅清单不符，不能开封；已记录保管异常",
                       "PAGE_COUNT_MISMATCH", work_order_id=wo.id)

    wo.status = WO_OPENED
    wo.opened_by = actor.id
    _log_event(db, wo=wo, action="OPENED", actor=actor, place=place, detail={"seal_no": seal_no})
    audit(db, actor_user_id=actor.id, action="package_opened", entity_type="work_order",
          entity_id=wo.id, detail={"case_id": wo.case_id})
    db.commit()
    return work_order_payload(db, wo)


def handover_to_scanner(db: Session, *, actor: User, work_order_id: int, place: str | None = None) -> dict:
    wo = _work_order_or_404(db, work_order_id)
    if wo.status != WO_OPENED:
        raise conflict("只有已开封的纸包可以交接补扫", "WO_NOT_OPENED", status=wo.status)
    if wo.scanner_user_id is None:
        raise precondition("调阅工单未指定补扫操作员", "NO_SCANNER")
    case = db.get(SupplementCase, wo.case_id)
    wo.status = WO_SCANNING
    # Issue a narrowly scoped access capability: just this package, only the
    # pages this order needs.  Enforced by the scanner endpoints via this flag.
    wo.cap_granted = True
    wo.cap_granted_at = now_utc()
    _log_event(db, wo=wo, action="HANDOVER_TO_SCANNER", actor=actor, place=place,
               detail={
                   "scanner_user_id": wo.scanner_user_id,
                   "granted_package_id": wo.package_id,
                   "granted_page_nos": _expected_pages(case, wo) if case else [],
               })
    audit(db, actor_user_id=actor.id, action="paper_handed_to_scanner", entity_type="work_order",
          entity_id=wo.id, detail={"scanner_user_id": wo.scanner_user_id})
    db.commit()
    return work_order_payload(db, wo)


def receive_return(
    db: Session,
    *,
    actor: User,
    work_order_id: int,
    returned_page_count: int,
    returned_seal_no: str | None,
    place: str | None = None,
) -> dict:
    """Paper physically returned by the scanner.  This is settled SEPARATELY
    from "pages confirmed"; scanning success is never accepted as return proof.
    """
    wo = _work_order_or_404(db, work_order_id)
    if wo.status not in (WO_SCANNING, WO_OPENED):
        raise conflict("当前工单状态不能登记归还", "WO_NOT_SCANNED", status=wo.status)
    case = db.get(SupplementCase, wo.case_id)
    expected = wo.page_count
    anomalies = []
    if returned_page_count != expected:
        anomalies.append(
            _raise_anomaly(db, wo=wo, kind=ANOMALY_PAGE_COUNT_MISMATCH, actor=actor,
                           detail={"expected": expected, "found": returned_page_count,
                                   "stage": "return"})
        )
    # A reissue seal must be presented; if the old seal is re-presented it must
    # match what was broken, otherwise flag a seal anomaly.
    if returned_seal_no and wo.prior_seal_no and returned_seal_no == wo.prior_seal_no:
        # Re-using the broken seal is allowed only if a reissued seal was set;
        # otherwise flag it for the custodian to re-check.
        if not wo.reissued_seal_no:
            anomalies.append(
                _raise_anomaly(db, wo=wo, kind=ANOMALY_SEAL_MISMATCH, actor=actor,
                               detail={"expected_new_seal": True, "found": returned_seal_no,
                                       "stage": "return"})
            )
    wo.retrieved_page_count = returned_page_count
    wo.paper_returned_at = now_utc()
    wo.returned_by = actor.id
    wo.status = WO_RETURNED
    _log_event(db, wo=wo, action="PAPER_RETURNED", actor=actor, place=place,
               detail={"returned_page_count": returned_page_count,
                       "returned_seal_no": returned_seal_no,
                       "expected_page_count": expected})
    audit(db, actor_user_id=actor.id, action="paper_returned", entity_type="work_order",
          entity_id=wo.id, detail={"case_id": wo.case_id, "anomalies": [a.kind for a in anomalies]})
    db.flush()
    # Settle the digital side too: if pages are already confirmed, the case can
    # move to restored once the seal is applied.
    _maybe_progress_case(db, case)
    db.commit()
    return {
        "work_order": work_order_payload(db, wo),
        "anomalies": [_anomaly_payload(a) for a in anomalies],
    }


def reseal(
    db: Session,
    *,
    actor: User,
    work_order_id: int,
    new_seal_no: str,
    place: str | None = None,
) -> dict:
    wo = _work_order_or_404(db, work_order_id)
    if wo.paper_returned_at is None:
        raise precondition("纸包尚未登记归还，不能封存（扫描成功不等于纸包回库）", "PAPER_NOT_RETURNED")
    # Refuse to seal while an OPEN custody anomaly exists on this order.
    open_anomalies = db.execute(
        select(CustodyAnomaly).where(
            CustodyAnomaly.work_order_id == wo.id, CustodyAnomaly.status == "OPEN"
        )
    ).scalars().all()
    if open_anomalies:
        raise conflict(
            "存在未处理的保管异常，封存前须由保管员补核",
            "OPEN_CUSTODY_ANOMALY",
            anomalies=[a.kind for a in open_anomalies],
        )
    if not new_seal_no or not new_seal_no.strip():
        raise bad_request("必须登记新封条号", "MISSING_SEAL")
    wo.reissued_seal_no = new_seal_no.strip()
    wo.sealed_at = now_utc()
    wo.sealed_by = actor.id
    wo.status = WO_SEALED
    package = db.get(ScriptPackage, wo.package_id)
    if package is not None:
        package.current_seal_no = wo.reissued_seal_no
    _log_event(db, wo=wo, action="SEALED", actor=actor, place=place, detail={"seal_no": wo.reissued_seal_no})
    case = db.get(SupplementCase, wo.case_id)
    _maybe_progress_case(db, case)
    audit(db, actor_user_id=actor.id, action="package_sealed", entity_type="work_order",
          entity_id=wo.id, detail={"seal_no": wo.reissued_seal_no})
    db.flush()
    db.commit()
    return work_order_payload(db, wo)


def resolve_anomaly(
    db: Session, *, actor: User, anomaly_id: int, note: str
) -> dict:
    anomaly = db.get(CustodyAnomaly, anomaly_id)
    if anomaly is None:
        raise not_found("保管异常不存在")
    if anomaly.status != "OPEN":
        raise conflict("该保管异常已处理", "ANOMALY_CLOSED")
    if not note or len(note.strip()) < 3:
        raise bad_request("请填写补核说明", "MISSING_NOTE")
    anomaly.status = "RESOLVED"
    anomaly.resolved_by = actor.id
    anomaly.resolved_at = now_utc()
    anomaly.resolution_note = note.strip()
    audit(db, actor_user_id=actor.id, action="custody_anomaly_resolved", entity_type="custody_anomaly",
          entity_id=anomaly.id, detail={"note": note.strip()})
    db.commit()
    return _anomaly_payload(anomaly)


def mark_missing_unfound(db: Session, *, actor: User, case_id: int, note: str) -> dict:
    """Close the ledger when the missing page genuinely cannot be found.

    The point stays unscorable (still blocked); the case closes as unresolved so
    it is not silently published as if the page were blank.
    """
    case = _case_or_404(db, case_id)
    if case.status in (CASE_RESTORED, CASE_CLOSED_UNRESOLVED):
        raise conflict("该案件已结案", "CASE_CLOSED", status=case.status)
    if not note or len(note.strip()) < 5:
        raise bad_request("请写明缺页未找到的核查说明", "MISSING_NOTE")
    wo = _work_order_for_case(db, case.id)
    if wo is not None:
        _raise_anomaly(db, wo=wo, kind=ANOMALY_UNRESOLVED_MISSING, actor=actor,
                       detail={"missing_page_nos": case.missing_page_nos, "note": note.strip()})
    case.status = CASE_CLOSED_UNRESOLVED
    case.closed_by = actor.id
    case.closed_at = now_utc()
    case.close_note = note.strip()
    audit(db, actor_user_id=actor.id, action="supplement_case_unresolved", entity_type="supplement_case",
          entity_id=case.id, detail={"note": note.strip()})
    db.commit()
    return case_payload(db, case)


# ---------------------------------------------------------------------------
# scanner: narrow, page-scoped upload
# ---------------------------------------------------------------------------
def scanner_scope(db: Session, *, actor: User) -> list[dict]:
    """The one package + page set each open order grants to this scanner."""
    orders = db.execute(
        select(RetrievalWorkOrder).where(
            RetrievalWorkOrder.scanner_user_id == actor.id,
            RetrievalWorkOrder.cap_granted.is_(True),
            RetrievalWorkOrder.status.in_((WO_SCANNING, WO_OPENED)),
        ).order_by(RetrievalWorkOrder.id.desc())
    ).scalars().all()
    out = []
    for wo in orders:
        case = db.get(SupplementCase, wo.case_id)
        package = db.get(ScriptPackage, wo.package_id)
        page_nos = _expected_pages(case, wo) if case else []
        pages = []
        for p in page_records(db, wo.package_id):
            if p.physical_page_no in page_nos:
                pages.append(
                    {
                        "page_id": p.id,
                        "physical_page_no": p.physical_page_no,
                        "status": p.status,
                        "accepted_image": _image_detail(db, accepted_image(db, p)),
                        "quarantined_image": _image_detail(db, quarantined_image(db, p)),
                    }
                )
        out.append(
            {
                "work_order_id": wo.id,
                "case_id": wo.case_id,
                "package_id": wo.package_id,
                "package_barcode": package.barcode if package else None,
                "package_volume_no": package.volume_no if package else None,
                "scope": case.scope if case else None,
                "status": wo.status,
                "allowed_pages": page_nos,
                "pages": pages,
                # Candidate identity is deliberately absent here.
            }
        )
    return out


def _scanner_order_for_package(db: Session, *, actor: User, package_id: int) -> RetrievalWorkOrder:
    wo = db.execute(
        select(RetrievalWorkOrder).where(
            RetrievalWorkOrder.scanner_user_id == actor.id,
            RetrievalWorkOrder.package_id == package_id,
            RetrievalWorkOrder.cap_granted.is_(True),
            RetrievalWorkOrder.status.in_((WO_SCANNING, WO_OPENED)),
        ).order_by(RetrievalWorkOrder.id.desc())
    ).scalars().first()
    if wo is None:
        raise forbidden("当前操作员没有该试卷包的有效补扫授权")
    return wo


def scanner_upload(
    db: Session,
    *,
    actor: User,
    package_id: int,
    physical_page_no: int,
    scan_image_ref: str,
    scan_barcode: str,
    scan_volume_no: str,
    content_excerpt: str,
    content_hash: str | None = None,
) -> dict:
    """Upload one re-scanned page, scoped to this order's package + page set."""
    wo = _scanner_order_for_package(db, actor=actor, package_id=package_id)
    case = db.get(SupplementCase, wo.case_id)
    allowed = _expected_pages(case, wo) if case else []
    if physical_page_no not in allowed:
        raise forbidden(
            f"本次补扫授权仅限页码 {allowed}，不能上传第 {physical_page_no} 页",
            "PAGE_OUT_OF_SCOPE",
            allowed_pages=allowed,
        )
    package = _package_or_404(db, package_id)
    pages = page_records(db, package.id)
    page = next((p for p in pages if p.physical_page_no == physical_page_no), None)
    if page is None:
        raise bad_request("试卷包不存在该物理页", "UNKNOWN_PAGE")

    # Same-barcode sibling guard: if a probe scan carries a barcode that maps to
    # a different package, refuse — barcode equality must never overwrite.
    sibling = db.execute(
        select(ScriptPackage).where(
            ScriptPackage.barcode == scan_barcode,
            ScriptPackage.id != package.id,
        )
    ).scalars().first()
    if scan_volume_no != package.volume_no:
        raise conflict(
            "补扫卷本与调阅卷本不符，不能覆盖当前卷本",
            "SCAN_VOLUME_MISMATCH",
            expected_volume_no=package.volume_no,
            found_volume_no=scan_volume_no,
        )
    if scan_barcode != package.barcode:
        extra = "；该条码同时出现在另一试卷包上" if sibling is not None else ""
        raise conflict(
            f"补扫条码与调阅条码不符{extra}，条码相同也不能覆盖",
            "SCAN_BARCODE_MISMATCH",
            expected_barcode=package.barcode,
            found_barcode=scan_barcode,
        )

    digest = content_hash or hashlib.sha256(content_excerpt.encode("utf-8")).hexdigest()[:40]
    # Continue the sequence after the current max (physical numbering is stable;
    # sequence_no records scan order for re-sequence comparison).
    last_seq = db.execute(
        select(PageImage.sequence_no).where(PageImage.page_id == page.id)
    ).scalars().all()
    sequence_no = (max(last_seq) + 1) if last_seq else physical_page_no

    image = PageImage(
        page_id=page.id,
        scan_image_ref=scan_image_ref,
        scan_barcode=scan_barcode,
        volume_no=scan_volume_no,
        content_hash=digest,
        content_excerpt=content_excerpt,
        status=IMAGE_QUARANTINED,
        sequence_no=sequence_no,
        case_id=case.id,
        scanned_by=actor.id,
    )
    db.add(image)
    # The page now has an *unconfirmed* scan; it is not accepted yet.
    page.status = PAGE_QUARANTINED
    db.flush()
    _log_event(db, wo=wo, action="PAGE_SCANNED", actor=actor,
               detail={"physical_page_no": physical_page_no, "image_id": image.id})
    audit(db, actor_user_id=actor.id, action="page_scanned", entity_type="page_image",
          entity_id=image.id, detail={"package_id": package.id, "physical_page_no": physical_page_no})
    db.commit()
    return {
        "image_id": image.id,
        "page_id": page.id,
        "physical_page_no": physical_page_no,
        "status": image.status,
        "sequence_no": image.sequence_no,
        "content_hash": digest,
    }


# ---------------------------------------------------------------------------
# supplement reviewer: confirmation + restore
# ---------------------------------------------------------------------------
def _points_for_package_page(db: Session, package_id: int, page_no: int) -> list[str]:
    out = []
    for key, rng in point_ranges(db, package_id).items():
        if rng.start_page <= page_no <= rng.end_page:
            out.append(key)
    return out


def pending_scans(db: Session) -> list[dict]:
    rows = db.execute(
        select(PageImage).where(PageImage.status == IMAGE_QUARANTINED).order_by(PageImage.id)
    ).scalars().all()
    out = []
    for image in rows:
        page = db.get(PackagePage, image.page_id)
        case = db.get(SupplementCase, image.case_id) if image.case_id else None
        if page is None:
            continue
        package = db.get(ScriptPackage, page.package_id)
        points = _points_for_package_page(db, page.package_id, page.physical_page_no)
        out.append(
            {
                "image_id": image.id,
                "case_id": image.case_id,
                "package_id": page.package_id,
                "package_barcode": package.barcode if package else None,
                "package_volume_no": package.volume_no if package else None,
                "physical_page_no": page.physical_page_no,
                "scope": case.scope if case else None,
                "original_image": _image_detail(db, _original_images_excluding(db, page, image)),
                "new_image": _image_detail(db, image),
                "cited_by_points": points,
                "adjacent_pages": _adjacent_summary(db, page),
            }
        )
    return out


def _original_images_excluding(db: Session, page: PackagePage, exclude: PageImage) -> PageImage | None:
    return db.execute(
        select(PageImage).where(
            PageImage.page_id == page.id,
            PageImage.id != exclude.id,
            PageImage.status.in_((IMAGE_ACCEPTED, IMAGE_SUPERSEDED)),
        ).order_by(PageImage.id.desc())
    ).scalars().first()


def _adjacent_summary(db: Session, page: PackagePage) -> list[dict]:
    """Neighbouring pages' accepted scans, for continuity checking."""
    out = []
    for p in page_records(db, page.package_id):
        if abs(p.physical_page_no - page.physical_page_no) == 1:
            img = accepted_image(db, p)
            out.append(
                {
                    "physical_page_no": p.physical_page_no,
                    "status": p.status,
                    "scan_image_ref": img.scan_image_ref if img else None,
                    "content_excerpt": img.content_excerpt if img else None,
                    "sequence_no": img.sequence_no if img else None,
                }
            )
    return out


def confirm_page(
    db: Session,
    *,
    actor: User,
    image_id: int,
    outcome: str,
    link_outcome: str,
    reason: str,
    page_complete: bool,
) -> dict:
    image = db.get(PageImage, image_id)
    if image is None:
        raise not_found("补扫图像不存在")
    if image.status != IMAGE_QUARANTINED:
        raise conflict("该图像已复核或已作废", "IMAGE_NOT_PENDING", status=image.status)
    if outcome not in (OUTCOME_SAME_CONTENT, OUTCOME_NEW_CONTENT, OUTCOME_REJECTED):
        raise bad_request("复核结论无效", "INVALID_OUTCOME")
    if link_outcome not in (
        LINK_SAME_PAGE_NEW_IMAGE, LINK_SAME_PAGE_REPLACEMENT, LINK_OTHER_PAGE, LINK_DIFFERENT_VOLUME
    ):
        raise bad_request("页归属结论无效", "INVALID_LINK")
    if not reason or len(reason.strip()) < 5:
        raise bad_request("请写明采用理由（至少 5 个字符）", "MISSING_REASON")
    # A thumbnail alone must not be enough to release a page: a continuity / page
    # ownership statement is mandatory, and a cross-page (OTHER_PAGE) addition
    # in a targeted case additionally requires an explicit link confirmation.
    if link_outcome == LINK_DIFFERENT_VOLUME and outcome != OUTCOME_REJECTED:
        raise bad_request("异卷本页面不能作为本卷内容采用", "DIFFERENT_VOLUME_NOT_ACCEPTED")

    page = db.get(PackagePage, image.page_id)
    case = db.get(SupplementCase, image.case_id) if image.case_id else None
    if case is None:
        raise precondition("该图像未挂到补正案件", "NO_CASE")
    script = lock_script(db, case.script_id)
    package = _package_or_404(db, page.package_id)

    affects = _points_for_package_page(db, package.id, page.physical_page_no) if outcome == OUTCOME_NEW_CONTENT else []

    if outcome == OUTCOME_REJECTED:
        image.status = IMAGE_REJECTED
        # Restore the page's prior accepted state if any.
        prior = accepted_image(db, page)
        page.status = PAGE_PRESENT if prior is not None else PAGE_MISSING
        db.add(
            PageConfirmation(
                case_id=case.id, page_id=page.id, image_id=image.id,
                outcome=outcome, link_outcome=link_outcome, reason=reason.strip(),
                affects_points=[], confirmed_by=actor.id,
            )
        )
        db.flush()
        audit(db, actor_user_id=actor.id, action="page_scan_rejected", entity_type="page_image",
              entity_id=image.id, detail={"case_id": case.id})
        db.commit()
        return {"image_id": image.id, "status": image.status, "page_status": page.status}

    # Accepting: this image becomes the page's accepted scan.  Any prior accepted
    # image on THIS page is superseded (kept for audit, never deleted); images on
    # OTHER pages are untouched.
    for other in db.execute(
        select(PageImage).where(PageImage.page_id == page.id, PageImage.status == IMAGE_ACCEPTED)
    ).scalars():
        other.status = IMAGE_SUPERSEDED
    image.status = IMAGE_ACCEPTED
    image.confirmed_by = actor.id
    image.confirmed_at = now_utc()
    page.status = PAGE_PRESENT

    # A replacement that keeps the same content must not disturb scores.  New
    # content or a differently-linked page changes the material revision and
    # forces affected points back through review.
    content_changed = outcome == OUTCOME_NEW_CONTENT
    if content_changed:
        _bump_material_revision(db, script, package, affects)
        _raise_rereview_tasks(db, script, affects)

    db.add(
        PageConfirmation(
            case_id=case.id, page_id=page.id, image_id=image.id,
            outcome=outcome, link_outcome=link_outcome, reason=reason.strip(),
            affects_points=affects, confirmed_by=actor.id,
        )
    )
    if page_complete:
        _refresh_point_material(db, package, affects or _points_for_package_page(db, package.id, page.physical_page_no))
    db.flush()

    # Re-derive every point that touches this page so blocking / staleness
    # propagates.  (Content unchanged => revision unchanged => scores stand.)
    from .resolution import recompute_script

    recompute_script(db, script, bump_revision=content_changed)
    _maybe_progress_case(db, case)
    audit(db, actor_user_id=actor.id, action="page_scan_confirmed", entity_type="page_image",
          entity_id=image.id,
          detail={"case_id": case.id, "outcome": outcome, "link_outcome": link_outcome,
                  "affects_points": affects, "content_changed": content_changed})
    db.commit()
    return {
        "image_id": image.id,
        "status": image.status,
        "page_status": page.status,
        "outcome": outcome,
        "content_changed": content_changed,
        "affects_points": affects,
        "case_status": case.status,
    }


def _bump_material_revision(db: Session, script: Script, package: ScriptPackage, point_keys: list[str]) -> None:
    for key in point_keys:
        mat = db.execute(
            select(PointMaterial).where(
                PointMaterial.package_id == package.id, PointMaterial.point_key == key
            )
        ).scalar_one_or_none()
        if mat is not None:
            mat.revision = int(mat.revision or 0) + 1


def _raise_rereview_tasks(db: Session, script: Script, point_keys: list[str]) -> None:
    """Cancel not-yet-submitted tasks on affected points; mark submitted ones
    for re-review by opening a fresh replacement task.  Existing published
    results are invalidated downstream by recompute_script."""
    if not point_keys:
        return
    plan = db.execute(
        select(DispatchPlan).where(DispatchPlan.script_id == script.id)
    ).scalar_one_or_none()
    if plan is None:
        return
    tasks = db.execute(
        select(Task).where(Task.plan_id == plan.id, Task.status != TASK_CANCELLED)
    ).scalars().all()
    open_ids = [t.id for t in tasks]
    for task in tasks:
        covered = list(task.covered_point_keys or []) if task.mode == "WHOLE_SCRIPT" else [task.point_key]
        if not (set(covered) & set(point_keys)):
            continue
        # Cancel the old task regardless of state; its submission (if any) is
        # voided by recompute_script no longer counting cancelled-task rows.
        task.status = TASK_CANCELLED
        task.cancelled_at = now_utc()
        task.cancel_reason = "补正确认新内容，影响本评分点，取消并重评"
        from sqlalchemy import delete as _delete

        from ..models import TaskCoverage as _Coverage

        db.execute(_delete(_Coverage).where(_Coverage.task_id == task.id))
        # Open a fresh replacement covering the same scope, flagged as re-review.
        max_no = db.execute(
            select(Task.task_no).where(Task.plan_id == plan.id)
        ).scalars().all()
        new = Task(
            plan_id=plan.id,
            script_id=task.script_id,
            task_no=(max(max_no) if max_no else 0) + 1,
            mode=task.mode,
            slot=task.slot,
            point_key=task.point_key,
            covered_point_keys=list(task.covered_point_keys or []),
            status=TASK_OPEN,
            estimated_minutes=task.estimated_minutes,
            replaces_task_id=task.id,
            is_rereview=True,
        )
        db.add(new)
        db.flush()
    # Refresh material snapshots on any tasks still active so they carry the new
    # revision; tasks opened before the change would otherwise submit stale data.
    _resnapshot_active_tasks(db, script, point_keys)


def _resnapshot_active_tasks(db: Session, script: Script, point_keys: list[str]) -> None:
    plan = db.execute(
        select(DispatchPlan).where(DispatchPlan.script_id == script.id)
    ).scalar_one_or_none()
    if plan is None:
        return
    for task in db.execute(
        select(Task).where(Task.plan_id == plan.id, Task.status != TASK_CANCELLED)
    ).scalars():
        snap = dict(task.material_snapshot or {})
        covered = list(task.covered_point_keys or []) if task.mode == "WHOLE_SCRIPT" else [task.point_key]
        for key in covered:
            if key in point_keys:
                snap[key] = point_material_status(db, script.id, key)["material_revision"]
        task.material_snapshot = snap


def _refresh_point_material(db: Session, package: ScriptPackage, point_keys: list[str]) -> None:
    """Rebuild a point's frozen material excerpt from its (now complete) pages.

    The excerpt is a neutral transcription of the cited pages; here we simply
    keep the script's curated excerpt but record the confirmed page refs and
    bump revision only when content changed (handled by caller).
    """
    script = db.get(Script, package.script_id)
    for key in point_keys:
        rng = point_ranges(db, package.id).get(key)
        if rng is None or script is None:
            continue
        refs = list(range(rng.start_page, rng.end_page + 1))
        mat = db.execute(
            select(PointMaterial).where(
                PointMaterial.package_id == package.id, PointMaterial.point_key == key
            )
        ).scalar_one_or_none()
        excerpt = (script.answer_excerpts or {}).get(key) or script.answer_text
        if mat is None:
            db.add(
                PointMaterial(package_id=package.id, point_key=key, excerpt=excerpt,
                              page_refs=refs, revision=0)
            )
        else:
            mat.page_refs = refs


# ---------------------------------------------------------------------------
# case progression
# ---------------------------------------------------------------------------
def _all_pages_confirmed(db: Session, case: SupplementCase) -> bool:
    """Digital settlement: every cited/missing page has an accepted image."""
    pages_by_no = {p.physical_page_no: p for p in page_records(db, case.package_id)}
    if case.scope == SCOPE_FULL:
        return all(p.status == PAGE_PRESENT and accepted_image(db, p) is not None
                   for p in pages_by_no.values())
    for n in case.missing_page_nos or []:
        page = pages_by_no.get(n)
        if page is None or page.status != PAGE_PRESENT or accepted_image(db, page) is None:
            return False
    return True


def _maybe_progress_case(db: Session, case: SupplementCase | None) -> None:
    if case is None or case.status in (CASE_RESTORED, CASE_CLOSED_UNRESOLVED):
        return
    wo = _work_order_for_case(db, case.id)
    digital_done = _all_pages_confirmed(db, case)
    paper_done = wo is not None and wo.paper_returned_at is not None
    if wo is not None and digital_done and wo.pages_confirmed_at is None:
        wo.pages_confirmed_at = now_utc()
    if digital_done and paper_done:
        if wo is not None and wo.sealed_at is None:
            # Paper back and pages confirmed, but not yet resealed: waiting.
            case.status = CASE_AWAITING_CUSTODY
        else:
            case.status = CASE_RESTORED
            case.closed_by = case.closed_by or case.opened_by
            case.closed_at = case.closed_at or now_utc()
            if wo is not None and wo.sealed_at is not None:
                wo.pages_confirmed_at = wo.pages_confirmed_at or now_utc()
    elif digital_done and not paper_done:
        case.status = CASE_AWAITING_CUSTODY


def case_detail(db: Session, case_id: int) -> dict:
    return case_payload(db, _case_or_404(db, case_id))


def list_cases(db: Session, *, status: str | None = None) -> list[dict]:
    stmt = select(SupplementCase).order_by(SupplementCase.id.desc())
    if status:
        stmt = stmt.where(SupplementCase.status == status)
    return [case_payload(db, c) for c in db.execute(stmt).scalars().all()]
