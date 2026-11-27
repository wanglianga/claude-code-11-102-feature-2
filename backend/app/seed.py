"""Demo fixtures.

Two kinds of material are seeded:

* a *catalogue* of plausible blind-review scenarios (rubrics, anonymous
  scripts, qualifications) that is visible to the dispatcher;
* a *demo* pair of scripts whose review progression reproduces the brief's
  numbers exactly (point 1: 4 + 6 -> 5; point 2: 1 + 5 -> adjudicated),
  plus the half-step and publication-rounding cases.

Candidate identity lives in ``identity.candidate_identity_map`` and is only
read by the release service and the candidate self-query.  Review and dispatch
responses are built from ``review`` tables exclusively.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    CandidateIdentityMap,
    CandidateProfile,
    PackagePage,
    PageImage,
    Person,
    PointMaterial,
    PointPageRange,
    ReviewerQualification,
    Rubric,
    RubricPoint,
    Script,
    ScriptPackage,
    Subject,
    User,
)
from .security import hash_password

DEMO_PASSWORD = "Passw0rd!"

RUBRIC_TWO_POINT = {
    "code": "RB-ESSAY-2P",
    "name": "样例双点评分细则",
    "diff_threshold": Decimal("2"),
    "points": [
        {
            "point_key": "P1",
            "title": "论点与结构",
            "criteria": "满分 10 分：中心论点明确、层次清楚、论证完整。1 分步长。",
            "max_score": Decimal("10"),
            "step": Decimal("1"),
            "estimated_minutes": 6,
            "ordinal": 1,
        },
        {
            "point_key": "P2",
            "title": "证据与表达",
            "criteria": "满分 10 分：论据充分、语言准确、逻辑连贯。1 分步长。",
            "max_score": Decimal("10"),
            "step": Decimal("1"),
            "estimated_minutes": 2,
            "ordinal": 2,
        },
    ],
}

RUBRIC_HALF = {
    "code": "RB-ESSAY-HALF",
    "name": "半分步长细则（0.5 分）",
    "diff_threshold": Decimal("2"),
    "points": [
        {
            "point_key": "H1",
            "title": "论证深度",
            "criteria": "满分 10 分，允许 0.5 分步长。",
            "max_score": Decimal("10"),
            "step": Decimal("0.5"),
            "estimated_minutes": 4,
            "ordinal": 1,
        },
        {
            "point_key": "H2",
            "title": "表达质量",
            "criteria": "满分 10 分，允许 0.5 分步长。",
            "max_score": Decimal("10"),
            "step": Decimal("0.5"),
            "estimated_minutes": 4,
            "ordinal": 2,
        },
    ],
}

# (username, display_name, role, person name, capabilities)
STAFF = [
    ("dispatch.li", "派发员 李", "DISPATCHER", "李派发", ["DISPATCH"]),
    ("dispatch.zhao", "派发员 赵", "DISPATCHER", "赵派发", ["DISPATCH"]),
    ("reviewer.a", "评阅人 甲", "REVIEWER", "王评阅", ["REVIEW"]),
    ("reviewer.b", "评阅人 乙", "REVIEWER", "陈评阅", ["REVIEW"]),
    ("reviewer.c", "评阅人 丙", "REVIEWER", "刘评阅", ["REVIEW"]),
    ("reviewer.d", "评阅人 丁", "REVIEWER", "周评阅", ["REVIEW"]),
    ("reviewer.alias", "评阅人 甲(别名账号)", "REVIEWER", "王评阅", ["REVIEW"]),
    ("expert.wu", "裁定专家 吴", "ADJUDICATOR", "吴专家", ["ADJUDICATE"]),
    ("expert.qian", "裁定专家 钱", "ADJUDICATOR", "钱专家", ["ADJUDICATE"]),
    ("publisher.sun", "发布复核员 孙", "PUBLICATION_REVIEWER", "孙复核", ["RELEASE"]),
    ("custodian.he", "保管员 何", "CUSTODIAN", "何保管", ["CUSTODY"]),
    ("scanner.tang", "补扫操作员 唐", "SCANNER", "唐补扫", ["SCAN"]),
    ("suppreview.mo", "补正复核员 莫", "SUPPLEMENT_REVIEWER", "莫复核", ["SUPPLEMENT"]),
]

CANDIDATES = [
    ("candidate.demo", "考生 样例", "C-2026-0001", "考生样例"),
    ("candidate.half", "考生 半分", "C-2026-0002", "考生半分"),
    ("candidate.edge", "考生 边缘", "C-2026-0003", "考生边缘"),
    ("candidate.three", "考生 三点", "C-2026-0004", "考生三点"),
    ("candidate.page", "考生 缺页", "C-2026-0005", "考生缺页"),
]

SAMPLE_ANSWER = (
    "题目：论“技术让考试更公平”。\n\n"
    "开篇提出核心观点：技术只能降低人为偏差，公平仍取决于制度设计。"
    "第二段以线上评卷的双盲机制为例，说明匿名化的价值。"
    "第三段转折指出算法偏见与数据泄漏的风险，并给出三条治理建议。"
    "结尾呼应开头，强调制度与技术的互补关系。全文约 400 字。"
)

DEMO_SCRIPTS = [
    {
        "script_code": "S-2026-001",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-2P",
        "answer": SAMPLE_ANSWER,
        "excerpts": {
            "P1": "开篇提出核心观点……第二段以双盲机制为例……第三段转折并给出三条治理建议。",
            "P2": "论据：双盲评卷案例、算法偏见研究报告、数据治理建议；语言准确、层次连贯。",
        },
        "candidate": "candidate.demo",
    },
    {
        "script_code": "S-2026-002",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-HALF",
        "answer": "题目：论“规则与例外”。\n\n文章围绕规则的刚性执行与合理例外展开，"
        "列举交通、医疗与教育三类案例，指出例外的边界必须可复核。结尾提出“可解释的例外”这一判断标准。",
        "excerpts": {
            "H1": "三类案例支撑论点，但对例外边界的论证略显单薄。",
            "H2": "语言规范，段落衔接自然，结论清晰。",
        },
        "candidate": "candidate.half",
    },
    {
        "script_code": "S-2026-003",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-HALF",
        "answer": "题目：论“竞争的尺度”。\n\n文章评估竞争在教育资源配置中的作用，"
        "引用两组统计数据，比较竞争与合作的效果差异，并给出政策建议。",
        "excerpts": {
            "H1": "数据比较充分，但对政策建议的可执行性讨论不足。",
            "H2": "表达流畅，个别句子偏长。",
        },
        "candidate": "candidate.edge",
    },
    {
        "script_code": "S-2026-004",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-2P",
        "answer": "题目：论“记忆与记录”。\n\n文章区分记忆的建构性与记录的客观性，"
        "以口述史与档案为例说明二者互补，指出数字存档的长期风险。",
        "excerpts": {
            "P1": "论点清晰，但第三段的转折与前文衔接不足。",
            "P2": "案例典型，表达准确，逻辑基本连贯。",
        },
        "candidate": "candidate.three",
        # A fully-scanned 3-page bundle: used to demo a FULL-package re-scan that
        # finds new content on page 1 (affecting P1's already-published score).
        "package": {
            "barcode": "PKG-2026-0004",
            "volume_no": "VOL-A-2026-004",
            "seal_no": "SEAL-0004-01",
            "page_count": 3,
            "missing_pages": [],
            "point_ranges": {"P1": (1, 1, False), "P2": (2, 3, True)},
        },
    },
    {
        # Sample for the missing-page supplement feature: a 4-page bundle whose
        # physical page 2 was never scanned.  P1 cites only page 1 (scorable);
        # P2 spans pages 2..3 (blocked until page 2 is supplemented).
        "script_code": "S-2026-005",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-2P",
        "answer": "题目：论“规则与例外”。\n\n第1页：开篇提出规则刚性执行与合理例外的张力。"
        "第2页（缺扫）：以交通、医疗两类案例论证例外的边界必须可复核。"
        "第3页：继续展开教育场景中的例外，并引述复核机制。第4页：收束并提出“可解释的例外”标准。",
        "excerpts": {
            "P1": "（第1页）开篇提出规则刚性执行与合理例外的张力，中心论点明确。",
            "P2": "（第2、3页跨页）第2页举交通、医疗案例论证例外边界；第3页续论教育场景与复核机制，跨页论证连续。",
        },
        "candidate": "candidate.page",
        "package": {
            "barcode": "PKG-2026-0005",
            "volume_no": "VOL-A-2026-005",
            "seal_no": "SEAL-0005-01",
            "page_count": 4,
            "missing_pages": [2],
            "point_ranges": {"P1": (1, 1, False), "P2": (2, 3, True)},
        },
    },
    {
        # Same exam-stock barcode as S-2026-005 but a different volume — proves
        # that barcode equality alone must never be used to overwrite a bundle.
        "script_code": "S-2026-006",
        "subject": "SUB-ESSAY",
        "rubric": "RB-ESSAY-2P",
        "answer": "题目：论“规则与例外”（同批次第二卷本）。\n\n与 S-2026-005 共用批次条码，卷本不同。",
        "excerpts": {
            "P1": "同条码另一卷本的第1页：论点与结构。",
            "P2": "同条码另一卷本的第2、3页：证据与表达。",
        },
        "candidate": "candidate.three",
        "package": {
            "barcode": "PKG-2026-0005",
            "volume_no": "VOL-B-2026-006",
            "seal_no": "SEAL-0006-01",
            "page_count": 3,
            "missing_pages": [],
            "point_ranges": {"P1": (1, 1, False), "P2": (2, 3, True)},
        },
    },
]


def _subject(db: Session, code: str, name: str, description: str) -> Subject:
    existing = db.execute(select(Subject).where(Subject.code == code)).scalar_one_or_none()
    if existing:
        return existing
    subject = Subject(code=code, name=name, description=description)
    db.add(subject)
    db.flush()
    return subject


def _rubric(db: Session, subject: Subject, spec: dict) -> Rubric:
    existing = db.execute(select(Rubric).where(Rubric.code == spec["code"])).scalar_one_or_none()
    if existing:
        return existing
    rubric = Rubric(
        subject_id=subject.id,
        code=spec["code"],
        name=spec["name"],
        diff_threshold=spec["diff_threshold"],
        description="评分点上限与步长均来自本细则，不写死。",
    )
    db.add(rubric)
    db.flush()
    for point in spec["points"]:
        db.add(
            RubricPoint(
                rubric_id=rubric.id,
                point_key=point["point_key"],
                title=point["title"],
                criteria=point["criteria"],
                max_score=point["max_score"],
                step=point["step"],
                estimated_minutes=point["estimated_minutes"],
                ordinal=point["ordinal"],
            )
        )
    db.flush()
    return rubric


def _person(db: Session, name: str) -> Person:
    existing = db.execute(select(Person).where(Person.full_name == name)).scalars().first()
    if existing:
        return existing
    person = Person(full_name=name)
    db.add(person)
    db.flush()
    return person


def _user(db: Session, username: str, display: str, role: str, person_name: str, caps: list[str]) -> User:
    existing = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if existing:
        return existing
    person = _person(db, person_name)
    user = User(
        username=username,
        display_name=display,
        role=role,
        person_id=person.id,
        password_hash=hash_password(DEMO_PASSWORD),
        is_active=True,
        capabilities=caps,
    )
    db.add(user)
    db.flush()
    return user


def _package(db: Session, script: Script, spec: dict) -> None:
    """Create the physical bundle, its pages, initial scans and point ranges.

    Pages listed in ``missing_pages`` simply have no image and status MISSING —
    they are NOT scanned as blank.  Point page ranges declare which physical
    pages each review point cites.
    """
    existing = db.execute(
        select(ScriptPackage).where(ScriptPackage.script_id == script.id)
    ).scalar_one_or_none()
    if existing is not None:
        return
    pkg = ScriptPackage(
        script_id=script.id,
        barcode=spec["barcode"],
        volume_no=spec["volume_no"],
        current_seal_no=spec.get("seal_no"),
    )
    db.add(pkg)
    db.flush()
    missing = set(spec.get("missing_pages") or [])
    for no in range(1, spec["page_count"] + 1):
        page = PackagePage(package_id=pkg.id, physical_page_no=no, status="MISSING")
        db.add(page)
        db.flush()
        if no in missing:
            continue
        excerpt = f"{script.script_code} 第{no}页（{script.script_code} 试卷包 {spec['volume_no']} 第{no}/{spec['page_count']}页）"
        db.add(
            PageImage(
                page_id=page.id,
                scan_image_ref=f"scan://{spec['volume_no']}/p{no}.png",
                scan_barcode=spec["barcode"],
                volume_no=spec["volume_no"],
                content_hash=f"seed-{script.script_code}-p{no}",
                content_excerpt=excerpt,
                status="ACCEPTED",
                sequence_no=no,
            )
        )
        page.status = "PRESENT"
    for key, (start, end, continuity) in (spec.get("point_ranges") or {}).items():
        db.add(
            PointPageRange(
                package_id=pkg.id,
                point_key=key,
                start_page=start,
                end_page=end,
                requires_continuity=continuity,
            )
        )
        db.add(
            PointMaterial(
                package_id=pkg.id,
                point_key=key,
                excerpt=(script.answer_excerpts or {}).get(key) or script.answer_text,
                page_refs=list(range(start, end + 1)),
                revision=0,
            )
        )
    db.flush()


def seed(db: Session) -> dict:
    already = db.execute(select(User).where(User.username == "dispatch.li")).scalar_one_or_none()
    if already is not None:
        return {"seeded": False}

    subjects = {}
    subjects["SUB-ESSAY"] = _subject(db, "SUB-ESSAY", "议论文写作", "样例科目：议论文")
    subjects["SUB-LOGIC"] = _subject(db, "SUB-LOGIC", "逻辑推理", "样例科目：逻辑")

    rubrics = {
        "RB-ESSAY-2P": _rubric(db, subjects["SUB-ESSAY"], RUBRIC_TWO_POINT),
        "RB-ESSAY-HALF": _rubric(db, subjects["SUB-ESSAY"], RUBRIC_HALF),
    }

    users: dict[str, User] = {}
    for username, display, role, person_name, caps in STAFF:
        users[username] = _user(db, username, display, role, person_name, caps)

    candidate_users: dict[str, User] = {}
    for username, display, candidate_no, person_name in CANDIDATES:
        user = _user(db, username, display, "CANDIDATE", person_name, [])
        candidate_users[username] = user
        profile = db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == user.id)
        ).scalar_one_or_none()
        if profile is None:
            db.add(CandidateProfile(user_id=user.id, candidate_no=candidate_no, full_name=person_name))

    essays = [s for s in DEMO_SCRIPTS]

    script_ids: dict[str, int] = {}
    for spec in essays:
        existing = db.execute(select(Script).where(Script.script_code == spec["script_code"])).scalar_one_or_none()
        if existing is not None:
            script_ids[spec["script_code"]] = existing.id
            continue
        subject = subjects[spec["subject"]]
        rubric = rubrics[spec["rubric"]]
        script = Script(
            script_code=spec["script_code"],
            subject_id=subject.id,
            rubric_id=rubric.id,
            answer_text=spec["answer"],
            answer_excerpts=spec["excerpts"],
            status="REVIEWING",
            score_revision=0,
        )
        db.add(script)
        db.flush()
        script_ids[spec["script_code"]] = script.id
        mapping = db.execute(
            select(CandidateIdentityMap).where(CandidateIdentityMap.script_id == script.id)
        ).scalar_one_or_none()
        if mapping is None:
            db.add(
                CandidateIdentityMap(script_id=script.id, candidate_user_id=candidate_users[spec["candidate"]].id)
            )
        if spec.get("package"):
            _package(db, script, spec["package"])

    # Qualifications: the four reviewers are qualified for both points of the
    # two-point rubric and both points of the half-step rubric; experts hold
    # adjudication qualification for the same points.
    review_users = ["reviewer.a", "reviewer.b", "reviewer.c", "reviewer.d", "reviewer.alias"]
    for username in review_users:
        for subject in subjects.values():
            for rubric in rubrics.values():
                if rubric.subject_id != subject.id:
                    continue
                for point in rubric.points:
                    db.add(
                        ReviewerQualification(
                            user_id=users[username].id,
                            subject_id=subject.id,
                            point_key=point.point_key,
                            capability="REVIEW",
                            created_by=users["dispatch.li"].id,
                        )
                    )
    for username in ["expert.wu", "expert.qian"]:
        for subject in subjects.values():
            for rubric in rubrics.values():
                if rubric.subject_id != subject.id:
                    continue
                for point in rubric.points:
                    db.add(
                        ReviewerQualification(
                            user_id=users[username].id,
                            subject_id=subject.id,
                            point_key=point.point_key,
                            capability="ADJUDICATE",
                            created_by=users["dispatch.li"].id,
                        )
                    )

    db.commit()
    return {
        "seeded": True,
        "scripts": script_ids,
        "rubrics": {k: v.id for k, v in rubrics.items()},
        "subjects": {k: v.id for k, v in subjects.items()},
        "users": {k: v.id for k, v in users.items()},
        "candidates": {k: v.id for k, v in candidate_users.items()},
    }
