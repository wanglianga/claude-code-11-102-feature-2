"""Missing-page supplement & physical custody workflow.

Each test runs against a freshly reseeded PostgreSQL test database.  The sample
bundle S-2026-005 has 4 physical pages with page 2 never scanned:
  * P1 cites only page 1        -> scorable now
  * P2 cites pages 2..3         -> blocked until page 2 is supplemented
"""

from __future__ import annotations

import json

import pytest


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _dispatch(client, headers, script_id, mode="SPLIT_POINTS"):
    r = client.post(
        f"/api/dispatcher/scripts/{script_id}/dispatch", json={"mode": mode}, headers=headers
    )
    assert r.status_code == 200, r.text
    return r.json()


def _tasks(client, headers, script_id):
    detail = client.get(f"/api/dispatcher/scripts/{script_id}", headers=headers).json()
    return {t["task_id"]: t for t in detail["tasks"]}


def _task_for(tasks, point_key, slot=None):
    for t in tasks.values():
        if t["point_key"] != point_key:
            continue
        if slot and t["slot"] != slot:
            continue
        return t
    raise AssertionError(f"no task for {point_key}/{slot}")


def _claim(client, headers, task_id):
    return client.post(f"/api/reviewer/tasks/{task_id}/claim", headers=headers)


def _submit(client, headers, task_id, items):
    return client.post(f"/api/reviewer/tasks/{task_id}/submit", json={"items": items}, headers=headers)


def _material(client, reviewer_headers, task_id):
    r = client.get(f"/api/reviewer/tasks/{task_id}/material", headers=reviewer_headers)
    assert r.status_code == 200, r.text
    return r.json()


def _point_states(client, dispatcher, script_id):
    detail = client.get(f"/api/dispatcher/scripts/{script_id}", headers=dispatcher).json()
    return {p["point_key"]: p for p in detail["state"]["points"]}


def _raise_case(client, reviewer_headers, task_id, pages, reason="第2页漏扫，需补正", scope="TARGETED"):
    r = client.post(
        f"/api/reviewer/tasks/{task_id}/supplement-cases",
        json={"missing_page_nos": pages, "reason": reason, "scope": scope},
        headers=reviewer_headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _full_custody(client, w, case_id, *, scanner_user_id, retrieved_volume="VOL-A-2026-005",
                  retrieved_barcode="PKG-2026-0005", page_count=4, seal="SEAL-0005-01"):
    """Retrieve -> open -> handover, returning work_order payload."""
    custodian = w["staff"]["custodian"]
    r = client.post(
        f"/api/custodian/cases/{case_id}/retrieve",
        json={
            "retrieved_barcode": retrieved_barcode,
            "retrieved_volume_no": retrieved_volume,
            "retrieved_seal_no": seal,
            "retrieved_page_count": page_count,
            "scanner_user_id": scanner_user_id,
            "place": "一号库",
        },
        headers=custodian,
    )
    return r


def _make_case(client, w, script_code="S-2026-005"):
    """Raise a supplement case on P2 (cites pages 2..3); claims a P1 task to raise."""
    script_id = w["scripts"][script_code]
    r = client.post(
        f"/api/dispatcher/scripts/{script_id}/dispatch", json={"mode": "SPLIT_POINTS"},
        headers=w["dispatcher"],
    )
    assert r.status_code in (200, 409), r.text  # 409 if a plan already exists
    tasks = _tasks(client, w["dispatcher"], script_id)
    p1a = _task_for(tasks, "P1", "A")
    if _claim(client, w["reviewers"]["a"], p1a["task_id"]).status_code not in (200, 409):
        raise AssertionError("could not claim P1 task to raise case")
    case = _raise_case(client, w["reviewers"]["a"], p1a["task_id"], [2])
    return script_id, tasks, case


def _scanner_user_id(client, w):
    # log in as scanner to read the id is not exposed; use DB-free approach:
    # the retrieve endpoint validates role, so we resolve via the accounts meta + auth.
    r = client.get("/api/auth/me", headers=w["staff"]["scanner"])
    return r.json()["id"]


# ---------------------------------------------------------------------------
# 1. missing page blocks the right point, not the other
# ---------------------------------------------------------------------------
def test_missing_page_blocks_cross_page_point_only(world):
    client = world["client"]
    script_id = world["scripts"]["S-2026-005"]
    _dispatch(client, world["dispatcher"], script_id)
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P1"]["material_status"] == "COMPLETE"
    assert states["P1"]["status"] != "MATERIAL_BLOCKED"
    assert states["P2"]["material_status"] == "BLOCKED"
    assert states["P2"]["block_reason"] == "MATERIAL_INCOMPLETE"
    assert states["P2"]["missing_pages"] == [2]
    assert states["P2"]["status"] == "MATERIAL_BLOCKED"
    # The blocked point is never averaged / zero-filled.
    assert states["P2"]["effective_score"] is None

    # Claiming / submitting the blocked P2 task is refused.
    tasks = _tasks(client, world["dispatcher"], script_id)
    p2a = _task_for(tasks, "P2", "A")
    r = _claim(client, world["reviewers"]["a"], p2a["task_id"])
    assert r.status_code == 412
    assert r.json()["code"] == "MATERIAL_INCOMPLETE"


def test_blocked_point_cannot_be_scored_even_if_task_assigned(world):
    """Assign explicitly then try to submit: material gate refuses, not zero."""
    client = world["client"]
    script_id = world["scripts"]["S-2026-005"]
    _dispatch(client, world["dispatcher"], script_id)
    tasks = _tasks(client, world["dispatcher"], script_id)
    p2a = _task_for(tasks, "P2", "A")
    r = client.post(
        f"/api/dispatcher/tasks/{p2a['task_id']}/assign",
        json={"reviewer_user_id": world["reviewer_user_ids"]["a"]},
        headers=world["dispatcher"],
    )
    assert r.status_code == 412 and r.json()["code"] == "MATERIAL_INCOMPLETE"


def test_p1_scorable_but_p2_blocks_publish(world):
    client = world["client"]
    script_id = world["scripts"]["S-2026-005"]
    _dispatch(client, world["dispatcher"], script_id)
    tasks = _tasks(client, world["dispatcher"], script_id)
    p1a = _task_for(tasks, "P1", "A")
    p1b = _task_for(tasks, "P1", "B")
    assert _claim(client, world["reviewers"]["a"], p1a["task_id"]).status_code == 200
    assert _claim(client, world["reviewers"]["b"], p1b["task_id"]).status_code == 200
    assert _submit(client, world["reviewers"]["a"], p1a["task_id"],
                   [{"point_key": "P1", "score": 6, "comment": "论点清晰"}]).status_code == 200
    assert _submit(client, world["reviewers"]["b"], p1b["task_id"],
                   [{"point_key": "P1", "score": 8, "comment": "结构良好"}]).status_code == 200
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P1"]["status"] == "MEAN_RESOLVED"
    assert states["P1"]["effective_score"] == "7.0000"
    # P2 still blocked -> publication refused, no fabricated total.
    preview = client.get(f"/api/publisher/scripts/{script_id}/preview", headers=world["publisher"]).json()
    assert preview["ready"] is False
    assert "P2" in preview["unresolved"]
    assert preview.get("exact_total") is None


# ---------------------------------------------------------------------------
# 2. privacy: reviewer/scanner never see candidate identity
# ---------------------------------------------------------------------------
def test_supplement_surfaces_hide_candidate_identity(world):
    client = world["client"]
    script_id, tasks, case = _make_case(client, world)
    p2a = _task_for(tasks, "P2", "A")
    bodies = [
        json.dumps(_material(client, world["reviewers"]["a"], _task_for(tasks, "P1", "A")["task_id"]), ensure_ascii=False),
        json.dumps(case, ensure_ascii=False),
        json.dumps(client.get("/api/custodian/cases", headers=world["staff"]["custodian"]).json(), ensure_ascii=False),
    ]
    for body in bodies:
        for forbidden in ("考生缺页", "C-2026-0005", "candidate.page"):
            assert forbidden not in body, forbidden


# ---------------------------------------------------------------------------
# 3. full custody chain + targeted scan of page 2 -> restore P2
# ---------------------------------------------------------------------------
def test_targeted_supplement_restores_cross_page_point(world):
    client = world["client"]
    script_id, tasks, case = _make_case(client, world)
    case_id = case["case_id"]
    scanner_id = _scanner_user_id(client, world)

    r = _full_custody(client, world, case_id, scanner_user_id=scanner_id)
    assert r.status_code == 200, r.text
    wo = r.json()
    assert wo["status"] == "RETRIEVED"
    assert wo["cap_granted"] is False

    r = client.post(
        f"/api/custodian/work-orders/{wo['work_order_id']}/open",
        json={"seal_no": "SEAL-0005-01", "place": "一号库"}, headers=world["staff"]["custodian"],
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/custodian/work-orders/{wo['work_order_id']}/handover",
        json={"place": "扫描间"}, headers=world["staff"]["custodian"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["cap_granted"] is True

    # Scanner only sees the one package + the cited pages (here page 2).
    scope = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"]
    assert len(scope) == 1
    assert scope[0]["allowed_pages"] == [2]
    assert scope[0]["package_barcode"] == "PKG-2026-0005"
    body = json.dumps(scope, ensure_ascii=False)
    assert "C-2026-0005" not in body and "考生缺页" not in body

    # Scanner cannot upload a page outside the grant (page 1).
    bad = client.post(
        "/api/scanner/scans",
        json={
            "package_id": scope[0]["package_id"], "physical_page_no": 1,
            "scan_image_ref": "scan://x/p1.png", "scan_barcode": "PKG-2026-0005",
            "scan_volume_no": "VOL-A-2026-005", "content_excerpt": "越界上传",
        },
        headers=world["staff"]["scanner"],
    )
    assert bad.status_code == 403 and bad.json()["code"] == "PAGE_OUT_OF_SCOPE"

    # Upload page 2 -> quarantined, P2 still blocked (unconfirmed).
    up = client.post(
        "/api/scanner/scans",
        json={
            "package_id": scope[0]["package_id"], "physical_page_no": 2,
            "scan_image_ref": "scan://VOL-A-2026-005/p2-new.png",
            "scan_barcode": "PKG-2026-0005", "scan_volume_no": "VOL-A-2026-005",
            "content_excerpt": "第2页：交通、医疗案例论证例外边界必须可复核。",
        },
        headers=world["staff"]["scanner"],
    )
    assert up.status_code == 200, up.text
    image_id = up.json()["image_id"]
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P2"]["material_status"] == "BLOCKED"
    assert states["P2"]["block_reason"] == "MATERIAL_UNCONFIRMED"
    assert states["P2"]["unconfirmed_pages"] == [2]

    # Supplement reviewer sees original vs new + cited points.
    pending = client.get("/api/supplement/pending", headers=world["staff"]["supp_reviewer"]).json()["pending"]
    entry = next(p for p in pending if p["image_id"] == image_id)
    assert entry["physical_page_no"] == 2
    assert entry["cited_by_points"] == ["P2"]
    assert entry["new_image"]["status"] == "QUARANTINED"

    # Confirm as new content of the same physical page -> P2 becomes scorable.
    r = client.post(
        f"/api/supplement/images/{image_id}/confirm",
        json={
            "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
            "reason": "新页与前后页页码/内容连续，确认属同一物理卷第2页",
            "page_complete": True,
        },
        headers=world["staff"]["supp_reviewer"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["content_changed"] is True
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P2"]["material_status"] == "COMPLETE"
    assert states["P2"]["missing_pages"] == []


# ---------------------------------------------------------------------------
# 4. same content (sharpness only) keeps unrelated scores
# ---------------------------------------------------------------------------
def test_same_content_confirmation_keeps_unrelated_scores(world):
    client = world["client"]
    # Use S-2026-004 (complete 3-page bundle) to test a sharper re-scan of page 1
    # after P1 already scored + published; same content must not disturb it.
    script_id = world["scripts"]["S-2026-004"]
    _dispatch(client, world["dispatcher"], script_id)
    tasks = _tasks(client, world["dispatcher"], script_id)
    for reviewer, (point, slot), score in (
        (world["reviewers"]["a"], ("P1", "A"), 6),
        (world["reviewers"]["b"], ("P1", "B"), 8),
        (world["reviewers"]["c"], ("P2", "A"), 5),
        (world["reviewers"]["d"], ("P2", "B"), 6),
    ):
        t = _task_for(tasks, point, slot)
        assert _claim(client, reviewer, t["task_id"]).status_code == 200
        assert _submit(client, reviewer, t["task_id"], [{"point_key": point, "score": score, "comment": f"{point}-{slot}"}]).status_code == 200
    preview = client.get(f"/api/publisher/scripts/{script_id}/preview", headers=world["publisher"]).json()
    pub = client.post(
        f"/api/publisher/scripts/{script_id}/publish",
        json={"explanation": "评分齐备，先发布后再补扫同页清晰件。", "expected_snapshot_hash": preview["snapshot_hash"]},
        headers=world["publisher"],
    )
    assert pub.status_code == 200, pub.text
    before = {p["point_key"]: p["effective_score"] for p in _point_states(client, world["dispatcher"], script_id).values()}

    # Raise a FULL-package re-scan (allowed) and re-scan page 1 with the *same*
    # content but a sharper image.
    case = _raise_case(client, world["reviewers"]["a"], _task_for(tasks, "P1", "A")["task_id"],
                       [1], reason="整包复核，重新补扫第1页清晰件", scope="FULL")
    # FULL scope: retrieve expects the whole bundle (3 pages).
    scanner_id = _scanner_user_id(client, world)
    r = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id,
                      retrieved_volume="VOL-A-2026-004", retrieved_barcode="PKG-2026-0004",
                      page_count=3, seal="SEAL-0004-01")
    assert r.status_code == 200, r.text
    wo = r.json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0004-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    scope = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"]
    pkg_id = scope[0]["package_id"]
    assert scope[0]["allowed_pages"] == [1, 2, 3]
    up = client.post(
        "/api/scanner/scans",
        json={
            "package_id": pkg_id, "physical_page_no": 1,
            "scan_image_ref": "scan://VOL-A-2026-004/p1-sharp.png",
            "scan_barcode": "PKG-2026-0004", "scan_volume_no": "VOL-A-2026-004",
            "content_excerpt": "S-2026-004 第1页（更清晰扫描，内容不变）",
        },
        headers=world["staff"]["scanner"],
    )
    assert up.status_code == 200, up.text
    image_id = up.json()["image_id"]
    r = client.post(
        f"/api/supplement/images/{image_id}/confirm",
        json={"outcome": "SAME_CONTENT", "link_outcome": "SAME_PAGE_NEW_IMAGE",
              "reason": "仅扫描清晰度变化，作答内容与原页一致，保留原评分"},
        headers=world["staff"]["supp_reviewer"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["content_changed"] is False
    after = {p["point_key"]: p["effective_score"] for p in _point_states(client, world["dispatcher"], script_id).values()}
    assert before == after  # unrelated (and same) scores untouched
    # Publication still valid (same content, material revision unchanged).
    overview = client.get("/api/publisher/overview", headers=world["publisher"]).json()
    row = next(x for x in overview["scripts"] if x["script_id"] == script_id)
    assert row["publication"]["status"] == "APPROVED"


# ---------------------------------------------------------------------------
# 5. new content on a scored point -> re-review + publication invalidated
# ---------------------------------------------------------------------------
def test_new_content_on_published_point_forces_rereview(world):
    client = world["client"]
    script_id = world["scripts"]["S-2026-004"]
    _dispatch(client, world["dispatcher"], script_id)
    tasks = _tasks(client, world["dispatcher"], script_id)
    for reviewer, (point, slot), score in (
        (world["reviewers"]["a"], ("P1", "A"), 6),
        (world["reviewers"]["b"], ("P1", "B"), 8),
        (world["reviewers"]["c"], ("P2", "A"), 5),
        (world["reviewers"]["d"], ("P2", "B"), 6),
    ):
        t = _task_for(tasks, point, slot)
        assert _claim(client, reviewer, t["task_id"]).status_code == 200
        assert _submit(client, reviewer, t["task_id"], [{"point_key": point, "score": score, "comment": f"{point}-{slot}"}]).status_code == 200
    preview = client.get(f"/api/publisher/scripts/{script_id}/preview", headers=world["publisher"]).json()
    pub = client.post(f"/api/publisher/scripts/{script_id}/publish",
                      json={"explanation": "评分齐备，先发布，再补扫发现新内容。", "expected_snapshot_hash": preview["snapshot_hash"]},
                      headers=world["publisher"])
    assert pub.status_code == 200, pub.text

    case = _raise_case(client, world["reviewers"]["a"], _task_for(tasks, "P1", "A")["task_id"],
                       [1], reason="整包复查发现第1页漏扫了一段作答", scope="FULL")
    scanner_id = _scanner_user_id(client, world)
    r = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id,
                      retrieved_volume="VOL-A-2026-004", retrieved_barcode="PKG-2026-0004",
                      page_count=3, seal="SEAL-0004-01")
    wo = r.json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0004-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    pkg_id = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]["package_id"]
    up = client.post("/api/scanner/scans", json={
        "package_id": pkg_id, "physical_page_no": 1,
        "scan_image_ref": "scan://VOL-A-2026-004/p1-full.png",
        "scan_barcode": "PKG-2026-0004", "scan_volume_no": "VOL-A-2026-004",
        "content_excerpt": "第1页：新增一整段论证（此前漏扫）。",
    }, headers=world["staff"]["scanner"])
    image_id = up.json()["image_id"]
    r = client.post(f"/api/supplement/images/{image_id}/confirm", json={
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "新页含此前未扫到的整段作答，影响 P1 现有评分",
        "page_complete": True,
    }, headers=world["staff"]["supp_reviewer"])
    assert r.status_code == 200, r.text
    assert r.json()["content_changed"] is True
    assert "P1" in r.json()["affects_points"]

    # P1 score is no longer resolved; submitted tasks for P1 were cancelled and a
    # fresh re-review task opened.  Publication is invalidated (not silently changed).
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P1"]["status"] != "MEAN_RESOLVED"
    assert states["P1"]["effective_score"] is None
    detail = client.get(f"/api/dispatcher/scripts/{script_id}", headers=world["dispatcher"]).json()
    p1_tasks = [t for t in detail["tasks"] if t["point_key"] == "P1"]
    rereview = [t for t in p1_tasks if t["status"] == "OPEN" and t["replaces_task_id"]]
    assert rereview, "expected a fresh re-review task for P1"
    overview = client.get("/api/publisher/overview", headers=world["publisher"]).json()
    row = next(x for x in overview["scripts"] if x["script_id"] == script_id)
    assert row["publication"]["status"] == "INVALIDATED"
    # Cannot re-publish until re-review completes.
    r = client.post(f"/api/publisher/scripts/{script_id}/publish",
                    json={"explanation": "尝试在新内容重评前发布。"}, headers=world["publisher"])
    assert r.status_code == 412


# ---------------------------------------------------------------------------
# 6. wrong volume (same barcode) is refused at retrieval
# ---------------------------------------------------------------------------
def test_wrong_volume_retrieval_is_refused(world):
    client = world["client"]
    _script_id, tasks, case = _make_case(client, world)
    scanner_id = _scanner_user_id(client, world)
    # Same barcode, but the wrong volume: must be refused, barcode alone is not identity.
    r = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id,
                      retrieved_volume="VOL-B-2026-006")  # S-2026-006's volume
    assert r.status_code == 409
    assert r.json()["code"] == "WRONG_VOLUME"
    assert "WRONG_VOLUME" in r.json()["detail"]["anomalies"]


# ---------------------------------------------------------------------------
# 7. scanner cannot overwrite a same-barcode sibling package
# ---------------------------------------------------------------------------
def test_same_barcode_sibling_cannot_overwrite(world):
    client = world["client"]
    _script_id, tasks, case = _make_case(client, world)
    scanner_id = _scanner_user_id(client, world)
    r = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id)
    wo = r.json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0005-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    scope = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]
    # Upload with the sibling's volume -> refused even though barcode matches.
    bad = client.post("/api/scanner/scans", json={
        "package_id": scope["package_id"], "physical_page_no": 2,
        "scan_image_ref": "scan://VOL-B-2026-006/p2.png",
        "scan_barcode": "PKG-2026-0005", "scan_volume_no": "VOL-B-2026-006",
        "content_excerpt": "同条码另一卷本的第2页",
    }, headers=world["staff"]["scanner"])
    assert bad.status_code == 409 and bad.json()["code"] == "SCAN_VOLUME_MISMATCH"


# ---------------------------------------------------------------------------
# 8. paper return is settled separately from scan success
# ---------------------------------------------------------------------------
def test_paper_not_returned_keeps_case_pending_and_cannot_seal(world):
    client = world["client"]
    _script_id, tasks, case = _make_case(client, world)
    scanner_id = _scanner_user_id(client, world)
    wo = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id).json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0005-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    pkg_id = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]["package_id"]
    up = client.post("/api/scanner/scans", json={
        "package_id": pkg_id, "physical_page_no": 2,
        "scan_image_ref": "scan://VOL-A-2026-005/p2.png", "scan_barcode": "PKG-2026-0005",
        "scan_volume_no": "VOL-A-2026-005", "content_excerpt": "第2页补扫内容，跨页连续。",
    }, headers=world["staff"]["scanner"])
    image_id = up.json()["image_id"]
    client.post(f"/api/supplement/images/{image_id}/confirm", json={
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "确认第2页并核对跨页连续", "page_complete": True,
    }, headers=world["staff"]["supp_reviewer"])

    # Digital side done, but paper not returned -> case waiting custody, no seal.
    detail = client.get(f"/api/custodian/cases/{case['case_id']}", headers=world["staff"]["custodian"]).json()
    assert detail["status"] == "AWAITING_CUSTODY"
    assert detail["work_order"]["pages_confirmed"] is True
    assert detail["work_order"]["paper_returned"] is False
    r = client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/seal",
                    json={"new_seal_no": "SEAL-0005-02"}, headers=world["staff"]["custodian"])
    assert r.status_code == 412 and r.json()["code"] == "PAPER_NOT_RETURNED"

    # Return with a wrong physical count -> anomaly recorded, not a clean seal.
    r = client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/return",
                    json={"returned_page_count": 3, "returned_seal_no": "SEAL-0005-02",
                          "place": "一号库"}, headers=world["staff"]["custodian"])
    assert r.status_code == 200, r.text
    assert r.json()["anomalies"], "page-count mismatch should raise an anomaly"
    detail = client.get(f"/api/custodian/cases/{case['case_id']}", headers=world["staff"]["custodian"]).json()
    kinds = [a["kind"] for a in detail["anomalies"]]
    assert "PAGE_COUNT_MISMATCH" in kinds
    # Sealing is refused while a custody anomaly is open.
    r = client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/seal",
                    json={"new_seal_no": "SEAL-0005-02"}, headers=world["staff"]["custodian"])
    assert r.status_code == 409 and r.json()["code"] == "OPEN_CUSTODY_ANOMALY"

    # Custodian resolves the anomaly, then reseals -> case restored.
    anomaly_id = next(a["anomaly_id"] for a in detail["anomalies"] if a["kind"] == "PAGE_COUNT_MISMATCH" and a["status"] == "OPEN")
    r = client.post(f"/api/custodian/anomalies/{anomaly_id}/resolve",
                    json={"note": "复核实物确为4页，调阅清单页码录入错误已更正"}, headers=world["staff"]["custodian"])
    assert r.status_code == 200, r.text
    r = client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/seal",
                    json={"new_seal_no": "SEAL-0005-02"}, headers=world["staff"]["custodian"])
    assert r.status_code == 200, r.text
    detail = client.get(f"/api/custodian/cases/{case['case_id']}", headers=world["staff"]["custodian"]).json()
    assert detail["status"] == "RESTORED"
    assert detail["current_seal_no"] == "SEAL-0005-02"


# ---------------------------------------------------------------------------
# 9. reviewer holding an old page cannot submit against changed material
# ---------------------------------------------------------------------------
def test_stale_material_submission_rejected(world):
    client = world["client"]
    # S-2026-004 complete bundle: P1 task opened, then a FULL re-scan finds new
    # content on page 1 (P1) while reviewer holds the old P1 task.
    script_id = world["scripts"]["S-2026-004"]
    _dispatch(client, world["dispatcher"], script_id)
    tasks = _tasks(client, world["dispatcher"], script_id)
    p1a = _task_for(tasks, "P1", "A")
    assert _claim(client, world["reviewers"]["a"], p1a["task_id"]).status_code == 200  # old snapshot

    # Another reviewer raises a full-package supplement for page 1 (new content).
    p2a = _task_for(tasks, "P2", "A")
    assert _claim(client, world["reviewers"]["c"], p2a["task_id"]).status_code == 200
    case = _raise_case(client, world["reviewers"]["c"], p2a["task_id"], [1],
                       reason="复核发现第1页有漏扫段落", scope="FULL")
    scanner_id = _scanner_user_id(client, world)
    wo = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id,
                       retrieved_volume="VOL-A-2026-004", retrieved_barcode="PKG-2026-0004",
                       page_count=3, seal="SEAL-0004-01").json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0004-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    pkg_id = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]["package_id"]
    up = client.post("/api/scanner/scans", json={
        "package_id": pkg_id, "physical_page_no": 1,
        "scan_image_ref": "scan://VOL-A-2026-004/p1-new.png", "scan_barcode": "PKG-2026-0004",
        "scan_volume_no": "VOL-A-2026-004", "content_excerpt": "第1页：新增段落（此前漏扫）。",
    }, headers=world["staff"]["scanner"])
    client.post(f"/api/supplement/images/{up.json()['image_id']}/confirm", json={
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "第1页存在此前漏扫的新内容，影响 P1", "page_complete": True,
    }, headers=world["staff"]["supp_reviewer"])

    # The reviewer who held the old P1 task is now blocked: the task was
    # cancelled by the re-review flow, so submitting is refused.
    r = _submit(client, world["reviewers"]["a"], p1a["task_id"],
                [{"point_key": "P1", "score": 6, "comment": "用旧页提交"}])
    assert r.status_code in (409, 412), r.text
    assert r.json()["code"] in ("STALE_MATERIAL", "TASK_NOT_SUBMITTABLE")


# ---------------------------------------------------------------------------
# 10. original pages outside the supplement scope are never deleted
# ---------------------------------------------------------------------------
def test_unrelated_original_pages_not_deleted(world):
    client = world["client"]
    _script_id, tasks, case = _make_case(client, world)
    scanner_id = _scanner_user_id(client, world)
    wo = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id).json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0005-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    pkg_id = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]["package_id"]
    up = client.post("/api/scanner/scans", json={
        "package_id": pkg_id, "physical_page_no": 2,
        "scan_image_ref": "scan://VOL-A-2026-005/p2.png", "scan_barcode": "PKG-2026-0005",
        "scan_volume_no": "VOL-A-2026-005", "content_excerpt": "第2页补扫内容。",
    }, headers=world["staff"]["scanner"])
    client.post(f"/api/supplement/images/{up.json()['image_id']}/confirm", json={
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "确认第2页，保留1/3/4页原图", "page_complete": True,
    }, headers=world["staff"]["supp_reviewer"])
    detail = client.get(f"/api/custodian/cases/{case['case_id']}", headers=world["staff"]["custodian"]).json()
    by_no = {p["physical_page_no"]: p for p in detail["pages"]}
    # Pages 1, 3, 4 keep their original accepted scan (not deleted / not nulled).
    for no in (1, 3, 4):
        assert by_no[no]["accepted_image"] is not None, f"page {no} original image vanished"
        assert by_no[no]["accepted_image"]["scan_image_ref"] == f"scan://VOL-A-2026-005/p{no}.png"
    assert by_no[2]["accepted_image"] is not None


# ---------------------------------------------------------------------------
# 11. missing page genuinely unfound -> ledger closes unresolved, point stays blocked
# ---------------------------------------------------------------------------
def test_missing_page_unfound_closes_unresolved_and_stays_blocked(world):
    client = world["client"]
    script_id, tasks, case = _make_case(client, world)
    r = client.post(f"/api/custodian/cases/{case['case_id']}/mark-unfound",
                    json={"note": "全库查找三次仍未找到第2页，登记缺页未找回"},
                    headers=world["staff"]["custodian"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "CLOSED_UNRESOLVED"
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P2"]["material_status"] == "BLOCKED"
    assert states["P2"]["status"] == "MATERIAL_BLOCKED"


# ---------------------------------------------------------------------------
# 12. reviewer can raise but not run custody / scanning (role separation)
# ---------------------------------------------------------------------------
def test_role_separation_and_access(world):
    client = world["client"]
    _script_id, tasks, case = _make_case(client, world)
    # Reviewer cannot act as custodian / scanner / supplement reviewer.
    for path, headers in (
        (f"/api/custodian/cases/{case['case_id']}", world["reviewers"]["a"]),
        ("/api/custodian/cases", world["reviewers"]["a"]),
        ("/api/scanner/assignments", world["reviewers"]["a"]),
        ("/api/supplement/pending", world["reviewers"]["a"]),
        ("/api/custodian/cases", world["staff"]["scanner"]),
        ("/api/scanner/assignments", world["staff"]["custodian"]),
    ):
        assert client.get(path, headers=headers).status_code == 403, path
    # Candidate still fully excluded from new endpoints.
    for path in ("/api/custodian/cases", "/api/scanner/assignments", "/api/supplement/pending"):
        assert client.get(path, headers=world["candidates"]["demo"]).status_code == 403


# ---------------------------------------------------------------------------
# 13. continuity is required: a page cited in a cross-page point without a
#     valid neighbour scan still leaves that point blocked
# ---------------------------------------------------------------------------
def test_cross_page_continuity_gate(world):
    client = world["client"]
    script_id = world["scripts"]["S-2026-005"]
    _dispatch(client, world["dispatcher"], script_id)
    states = _point_states(client, world["dispatcher"], script_id)
    # P2 spans 2..3 and requires continuity; page 2 missing keeps it blocked even
    # though page 3 is present.
    assert states["P2"]["page_refs"] == [2, 3]
    assert states["P2"]["missing_pages"] == [2]
    # After supplement, both pages present -> complete.
    _sid, tasks, case = _make_case(client, world)
    assert _sid == script_id
    scanner_id = _scanner_user_id(client, world)
    wo = _full_custody(client, world, case["case_id"], scanner_user_id=scanner_id).json()
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/open", json={"seal_no": "SEAL-0005-01"}, headers=world["staff"]["custodian"])
    client.post(f"/api/custodian/work-orders/{wo['work_order_id']}/handover", json={}, headers=world["staff"]["custodian"])
    pkg_id = client.get("/api/scanner/assignments", headers=world["staff"]["scanner"]).json()["orders"][0]["package_id"]
    up = client.post("/api/scanner/scans", json={
        "package_id": pkg_id, "physical_page_no": 2,
        "scan_image_ref": "scan://VOL-A-2026-005/p2.png", "scan_barcode": "PKG-2026-0005",
        "scan_volume_no": "VOL-A-2026-005", "content_excerpt": "第2页与第3页跨页连续。",
    }, headers=world["staff"]["scanner"])
    client.post(f"/api/supplement/images/{up.json()['image_id']}/confirm", json={
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "第2页与第3页页码/内容连续，确认跨页连续", "page_complete": True,
    }, headers=world["staff"]["supp_reviewer"])
    states = _point_states(client, world["dispatcher"], script_id)
    assert states["P2"]["material_status"] == "COMPLETE"
