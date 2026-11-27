"""Drive the missing-page supplement workflow end-to-end against a running API.

Usage:
    python scripts/demo_supplement.py [--base http://127.0.0.1:8000]

Walks the sample bundle S-2026-005 (4 pages, page 2 never scanned):
  * P1 (page 1 only) is scorable; P2 (pages 2..3) is blocked -> cannot publish.
  * Reviewer raises a targeted supplement case for page 2.
  * Custodian: retrieve (barcode + volume + seal + count) -> open -> handover.
  * Scanner: page-2-only upload (page 1 upload is refused as out of scope).
  * Supplement reviewer: confirm SAME_PAGE_REPLACEMENT / NEW_CONTENT.
  * Custodian: return paper, reseal -> case RESTORED, P2 becomes scorable.
  * Then a direct "pages confirmed but paper not returned" probe is shown.

Safe to re-run only against a fresh database.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

PASSWORD = "Passw0rd!"


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.tokens: dict[str, str] = {}
        self._current: str | None = None

    def login(self, username: str) -> None:
        body = self._call("POST", "/api/auth/login", {"username": username, "password": PASSWORD}, token=None)
        self.tokens[username] = body["access_token"]

    def _call(self, method: str, path: str, payload=None, token: str | None = "auto"):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if token == "auto":
            token = self._current
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode()
            raise RuntimeError(f"{exc.code} {raw}") from exc

    def call(self, username: str, method: str, path: str, payload=None):
        self._current = self.tokens[username]
        try:
            return self._call(method, path, payload)
        finally:
            self._current = None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    c = Client(args.base)
    for user in (
        "dispatch.li", "publisher.sun", "reviewer.a", "reviewer.b",
        "custodian.he", "scanner.tang", "suppreview.mo",
    ):
        c.login(user)

    def say(step: str, data=None):
        print(f"\n== {step}")
        if data is not None:
            print(json.dumps(data, ensure_ascii=False, indent=2))

    scripts = c.call("dispatch.li", "GET", "/api/dispatcher/scripts")
    script_id = next(s["script_id"] for s in scripts if s["script_ref"].endswith("S-2026-005"))

    blk = c.call("dispatch.li", "POST", f"/api/dispatcher/scripts/{script_id}/dispatch", {"mode": "SPLIT_POINTS"})
    say("派发 S-2026-005 拆点评阅", {"task_count": blk["task_count"]})

    detail = c.call("dispatch.li", "GET", f"/api/dispatcher/scripts/{script_id}")
    states = {p["point_key"]: p for p in detail["state"]["points"]}
    say("初始可评状态（P1 可评 / P2 因缺第2页不可评）", {
        k: {"status": v["status"], "material_status": v["material_status"],
            "missing_pages": v["missing_pages"], "page_refs": v["page_refs"]}
        for k, v in states.items()
    })
    assert states["P2"]["status"] == "MATERIAL_BLOCKED"
    assert states["P1"]["material_status"] == "COMPLETE"

    tasks = {t["task_id"]: t for t in detail["tasks"]}
    p1a = next(t for t in tasks.values() if t["point_key"] == "P1" and t["slot"] == "A")
    p1b = next(t for t in tasks.values() if t["point_key"] == "P1" and t["slot"] == "B")
    c.call("reviewer.a", "POST", f"/api/reviewer/tasks/{p1a['task_id']}/claim")
    c.call("reviewer.b", "POST", f"/api/reviewer/tasks/{p1b['task_id']}/claim")
    c.call("reviewer.a", "POST", f"/api/reviewer/tasks/{p1a['task_id']}/submit",
           {"items": [{"point_key": "P1", "score": 6, "comment": "论点清晰"}]})
    c.call("reviewer.b", "POST", f"/api/reviewer/tasks/{p1b['task_id']}/submit",
           {"items": [{"point_key": "P1", "score": 8, "comment": "结构良好"}]})
    say("P1 双评齐备", c.call("dispatch.li", "GET", f"/api/dispatcher/scripts/{script_id}")["state"]["points"][0])
    prev = c.call("publisher.sun", "GET", f"/api/publisher/scripts/{script_id}/preview")
    say("发布预览（因 P2 缺页拒绝发布，不按 0 补足）", {"ready": prev["ready"], "unresolved": prev["unresolved"]})

    case = c.call("reviewer.a", "POST", f"/api/reviewer/tasks/{p1a['task_id']}/supplement-cases",
                  {"missing_page_nos": [2], "reason": "第2页漏扫，1/3/4页已确认，物理包页码与交接链完备",
                   "scope": "TARGETED"})
    case_id = case["case_id"]
    say("评阅人发起定点补正案件", {"case_id": case_id, "scope": case["scope"],
                                   "missing_page_nos": case["missing_page_nos"],
                                   "affected_point_keys": case["affected_point_keys"]})

    scanners = c.call("custodian.he", "GET", "/api/custodian/scanners")
    scanner_id = next(s["id"] for s in scanners if s["display_name"].startswith("补扫操作员"))

    wo = c.call("custodian.he", "POST", f"/api/custodian/cases/{case_id}/retrieve", {
        "retrieved_barcode": "PKG-2026-0005", "retrieved_volume_no": "VOL-A-2026-005",
        "retrieved_seal_no": "SEAL-0005-01", "retrieved_page_count": 4,
        "scanner_user_id": scanner_id, "place": "一号库",
    })
    say("保管员调出并核对条码/卷本/封条/页数", {"work_order_id": wo["work_order_id"], "status": wo["status"]})
    wo = c.call("custodian.he", "POST", f"/api/custodian/work-orders/{wo['work_order_id']}/open",
                {"seal_no": "SEAL-0005-01", "place": "一号库"})
    say("开封", {"status": wo["status"]})
    wo = c.call("custodian.he", "POST", f"/api/custodian/work-orders/{wo['work_order_id']}/handover",
                {"place": "扫描间"})
    say("交接补扫（仅授本包第2页）", {"status": wo["status"], "cap_granted": wo["cap_granted"]})

    scope = c.call("scanner.tang", "GET", "/api/scanner/assignments")
    say("补扫操作员可见范围（不含考生身份）", scope)
    pkg_id = scope["orders"][0]["package_id"]
    try:
        c.call("scanner.tang", "POST", "/api/scanner/scans", {
            "package_id": pkg_id, "physical_page_no": 1,
            "scan_image_ref": "scan://VOL-A-2026-005/p1.png", "scan_barcode": "PKG-2026-0005",
            "scan_volume_no": "VOL-A-2026-005", "content_excerpt": "越界上传"})
        say("越界上传第1页（应被拒绝）", "UNEXPECTED: accepted")
    except RuntimeError as exc:
        say("越界上传第1页被拒绝", str(exc)[:90])

    up = c.call("scanner.tang", "POST", "/api/scanner/scans", {
        "package_id": pkg_id, "physical_page_no": 2,
        "scan_image_ref": "scan://VOL-A-2026-005/p2-new.png", "scan_barcode": "PKG-2026-0005",
        "scan_volume_no": "VOL-A-2026-005",
        "content_excerpt": "第2页：交通、医疗案例论证例外边界必须可复核，与第3页连续。"})
    say("补扫第2页上传（待复核）", up)
    st = {p["point_key"]: p for p in c.call("dispatch.li", "GET", f"/api/dispatcher/scripts/{script_id}")["state"]["points"]}
    say("上传后 P2 仍不可评（补扫待复核）", {"P2": st["P2"]["status"], "block_reason": st["P2"]["block_reason"]})

    pending = c.call("suppreview.mo", "GET", "/api/supplement/pending")
    say("补正复核员并列比对", [{"page": p["physical_page_no"], "cited_by_points": p["cited_by_points"],
                                 "original": bool(p["original_image"]), "new_status": p["new_image"]["status"]}
                                for p in pending["pending"]])

    conf = c.call("suppreview.mo", "POST", f"/api/supplement/images/{up['image_id']}/confirm", {
        "outcome": "NEW_CONTENT", "link_outcome": "SAME_PAGE_REPLACEMENT",
        "reason": "新页与第3页页码/内容连续，确认属同一物理卷第2页", "page_complete": True})
    say("复核确认（跨页连续）", conf)
    st = {p["point_key"]: p for p in c.call("dispatch.li", "GET", f"/api/dispatcher/scripts/{script_id}")["state"]["points"]}
    say("确认后 P2 可评", {"P2": st["P2"]["status"], "material_status": st["P2"]["material_status"]})

    case_now = c.call("custodian.he", "GET", f"/api/custodian/cases/{case_id}")
    say("纸包尚未归还 -> 案件待纸包归还", {"status": case_now["status"],
                                          "pages_confirmed": case_now["work_order"]["pages_confirmed"],
                                          "paper_returned": case_now["work_order"]["paper_returned"]})
    try:
        c.call("custodian.he", "POST", f"/api/custodian/work-orders/{wo['work_order_id']}/seal",
               {"new_seal_no": "SEAL-0005-02"})
        say("未归还即封存（应被拒绝）", "UNEXPECTED")
    except RuntimeError as exc:
        say("未归还即封存被拒绝（扫描成功不等于回库）", str(exc)[:90])

    ret = c.call("custodian.he", "POST", f"/api/custodian/work-orders/{wo['work_order_id']}/return",
                 {"returned_page_count": 4, "returned_seal_no": "SEAL-0005-02", "place": "一号库"})
    say("登记纸包归还（页数 4 一致）", {"anomalies": ret["anomalies"]})
    seal = c.call("custodian.he", "POST", f"/api/custodian/work-orders/{wo['work_order_id']}/seal",
                  {"new_seal_no": "SEAL-0005-02", "place": "一号库"})
    say("归还封存", {"status": seal["status"], "new_seal": seal["reissued_seal_no"]})
    final = c.call("custodian.he", "GET", f"/api/custodian/cases/{case_id}")
    say("案件最终状态（数字确认与纸包归还分别结清）", {"status": final["status"],
                                                     "pages_confirmed": final["work_order"]["pages_confirmed"],
                                                     "paper_returned": final["work_order"]["paper_returned"],
                                                     "sealed": final["work_order"]["sealed"]})
    print("\nDONE: 缺页补正流程演示完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
