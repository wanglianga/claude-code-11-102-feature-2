from __future__ import annotations

ROLE_DISPATCHER = "DISPATCHER"
ROLE_REVIEWER = "REVIEWER"
ROLE_ADJUDICATOR = "ADJUDICATOR"
ROLE_PUBLISHER = "PUBLICATION_REVIEWER"
ROLE_CANDIDATE = "CANDIDATE"
ROLE_CUSTODIAN = "CUSTODIAN"
ROLE_SCANNER = "SCANNER"
ROLE_SUPPLEMENT_REVIEWER = "SUPPLEMENT_REVIEWER"

ROLE_LABELS = {
    ROLE_DISPATCHER: "派发员",
    ROLE_REVIEWER: "评阅人",
    ROLE_ADJUDICATOR: "裁定专家",
    ROLE_PUBLISHER: "发布复核员",
    ROLE_CANDIDATE: "考生",
    ROLE_CUSTODIAN: "保管员",
    ROLE_SCANNER: "补扫操作员",
    ROLE_SUPPLEMENT_REVIEWER: "补正复核员",
}

CAPABILITY_REVIEW = "REVIEW"
CAPABILITY_ADJUDICATE = "ADJUDICATE"

TASK_OPEN = "OPEN"
TASK_CLAIMED = "CLAIMED"
TASK_DRAFT = "DRAFT"
TASK_SUBMITTED = "SUBMITTED"
TASK_CANCELLED = "CANCELLED"

TASK_ACTIVE_STATUSES = (TASK_CLAIMED, TASK_DRAFT, TASK_SUBMITTED)

TASK_LABELS = {
    TASK_OPEN: "待领取",
    TASK_CLAIMED: "已领取",
    TASK_DRAFT: "暂存中",
    TASK_SUBMITTED: "已提交",
    TASK_CANCELLED: "已取消",
}

TASK_STATUS_LABELS = TASK_LABELS

MODE_WHOLE = "WHOLE_SCRIPT"
MODE_SPLIT = "SPLIT_POINTS"
MODE_LABELS = {MODE_WHOLE: "整卷双评", MODE_SPLIT: "拆点评阅"}

SUBMISSION_VALID = "VALID"
SUBMISSION_VOIDED = "VOIDED"

PUBLICATION_APPROVED = "APPROVED"
PUBLICATION_INVALIDATED = "INVALIDATED"

DISPUTE_OPEN = "OPEN"
DISPUTE_ASSIGNED = "ASSIGNED"
DISPUTE_ADJUDICATED = "ADJUDICATED"
DISPUTE_STALE = "STALE"
DISPUTE_SUPERSEDED = "SUPERSEDED"

DISPUTE_LABELS = {
    DISPUTE_OPEN: "待分配",
    DISPUTE_ASSIGNED: "裁定中",
    DISPUTE_ADJUDICATED: "已裁定",
    DISPUTE_STALE: "已失效",
    DISPUTE_SUPERSEDED: "已被新分歧取代",
}

SOURCE_MEAN = "MEAN"
SOURCE_ADJUDICATION = "ADJUDICATION"

POINT_INCOMPLETE = "INCOMPLETE"
POINT_NO_TASK = "NO_TASK"
POINT_ONE_SUBMISSION = "ONE_SUBMISSION"
POINT_PENDING_SUBMISSIONS = "PENDING_SUBMISSIONS"
POINT_MEAN_RESOLVED = "MEAN_RESOLVED"
POINT_DISPUTE_OPEN = "DISPUTE_OPEN"
POINT_DISPUTE_ASSIGNED = "DISPUTE_ASSIGNED"
POINT_ADJUDICATED = "ADJUDICATED"
POINT_DISPUTE_SUPERSEDED = "DISPUTE_SUPERSEDED"
POINT_MATERIAL_BLOCKED = "MATERIAL_BLOCKED"

POINT_STATUS_LABELS = {
    POINT_INCOMPLETE: "未完成",
    POINT_NO_TASK: "未派发任务",
    POINT_ONE_SUBMISSION: "仅一份有效评分",
    POINT_PENDING_SUBMISSIONS: "等待双评提交",
    POINT_MEAN_RESOLVED: "双评均值已定",
    POINT_DISPUTE_OPEN: "分歧待分配裁定",
    POINT_DISPUTE_ASSIGNED: "分歧裁定中",
    POINT_DISPUTE_SUPERSEDED: "旧裁定被新分歧取代",
    POINT_ADJUDICATED: "已裁定",
    POINT_MATERIAL_BLOCKED: "材料缺页/未确认，不可评",
}

SCRIPT_DRAFT = "DRAFT"
SCRIPT_REVIEWING = "REVIEWING"
SCRIPT_READY = "READY"
SCRIPT_PUBLISHED = "PUBLISHED"

SCRIPT_LABELS = {
    SCRIPT_DRAFT: "草稿",
    SCRIPT_REVIEWING: "评阅中",
    SCRIPT_READY: "可发布",
    SCRIPT_PUBLISHED: "已发布",
}

REVIEWER_ANON_LABELS = ("评阅人甲", "评阅人乙")

# ---------------------------------------------------------------------------
# Missing-page supplement & physical custody
# ---------------------------------------------------------------------------
# Per physical page status (the digital/paper custody lifecycle).
PAGE_PRESENT = "PRESENT"          # a scan exists and has been accepted onto the page
PAGE_MISSING = "MISSING"          # known to be part of the package but no scan yet
PAGE_QUARANTINED = "QUARANTINED"  # a re-scan exists but is not yet confirmed as the same physical page / content

PAGE_STATUS_LABELS = {
    PAGE_PRESENT: "已确认入卷",
    PAGE_MISSING: "缺页（无扫描）",
    PAGE_QUARANTINED: "补扫待复核",
}

# Per page image lifecycle.  Superseded / rejected images are kept for audit;
# an existing accepted image is never deleted by a new upload.
IMAGE_ACCEPTED = "ACCEPTED"
IMAGE_QUARANTINED = "QUARANTINED"
IMAGE_REJECTED = "REJECTED"
IMAGE_SUPERSEDED = "SUPERSEDED"

# Supplement case lifecycle.
CASE_OPEN = "OPEN"                      # raised, not yet restored
CASE_AWAITING_CUSTODY = "AWAITING_CUSTODY"  # all pages confirmed, awaiting paper return/seal
CASE_RESTORED = "RESTORED"              # confirmed pages applied + paper returned; materials complete
CASE_CLOSED_UNRESOLVED = "CLOSED_UNRESOLVED"  # ledger closed with a missing page still unfound

CASE_STATUS_LABELS = {
    CASE_OPEN: "补正处理中",
    CASE_AWAITING_CUSTODY: "待纸包归还",
    CASE_RESTORED: "已补正恢复",
    CASE_CLOSED_UNRESOLVED: "结案·缺页未找到",
}

# Scope of a supplement case / work order.
SCOPE_TARGETED = "TARGETED"   # re-scan only the missing page(s)
SCOPE_FULL = "FULL"           # reopen the whole package, re-scan and re-sequence every page

SCOPE_LABELS = {SCOPE_TARGETED: "定点补扫", SCOPE_FULL: "整包补扫"}

# Relationship of a re-scanned page to what the package already established.
LINK_SAME_PAGE_NEW_IMAGE = "SAME_PAGE_NEW_IMAGE"   # same physical page, sharper image, same content
LINK_SAME_PAGE_REPLACEMENT = "SAME_PAGE_REPLACEMENT"  # same physical page, replacement/cleaner copy
LINK_OTHER_PAGE = "OTHER_PAGE"                     # a *different* physical page being added (targeted only)
LINK_DIFFERENT_VOLUME = "DIFFERENT_VOLUME"         # belongs to another package/volume

LINK_LABELS = {
    LINK_SAME_PAGE_NEW_IMAGE: "同页同内容（仅清晰度变化）",
    LINK_SAME_PAGE_REPLACEMENT: "同页替换件",
    LINK_OTHER_PAGE: "新增他页（定点补扫）",
    LINK_DIFFERENT_VOLUME: "异卷本",
}

# Confirmation outcomes decided by the supplement reviewer for a re-scanned page.
OUTCOME_SAME_CONTENT = "SAME_CONTENT"   # content unchanged; unrelated scores kept
OUTCOME_NEW_CONTENT = "NEW_CONTENT"     # new accepted content; affected points must be re-reviewed
OUTCOME_REJECTED = "REJECTED"           # not accepted as the same physical page

OUTCOME_LABELS = {
    OUTCOME_SAME_CONTENT: "同一内容·保留无关评分",
    OUTCOME_NEW_CONTENT: "新内容·影响评分点需重评",
    OUTCOME_REJECTED: "不予采用（退回补扫）",
}

# Paper custody work-order lifecycle.
WO_REQUESTED = "REQUESTED"        # custodian has been asked to retrieve the package
WO_RETRIEVED = "RETRIEVED"        # package pulled from the vault
WO_OPENED = "OPENED"              # seal broken, physical handover to the scanner
WO_SCANNING = "SCANNING"          # scanner holds the package
WO_RETURNED = "RETURNED"          # paper back with custodian, seal re-applied
WO_SEALED = "SEALED"              # returned and verified, physically closed

WO_STATUS_LABELS = {
    WO_REQUESTED: "待调阅",
    WO_RETRIEVED: "已调出",
    WO_OPENED: "已开封",
    WO_SCANNING: "补扫中",
    WO_RETURNED: "已归还（待封存核对）",
    WO_SEALED: "已封存",
}

# Custody anomaly kinds recorded by the custodian.
ANOMALY_SEAL_MISMATCH = "SEAL_MISMATCH"
ANOMALY_PAGE_COUNT_MISMATCH = "PAGE_COUNT_MISMATCH"
ANOMALY_UNRESOLVED_MISSING = "UNRESOLVED_MISSING"

ANOMALY_LABELS = {
    ANOMALY_SEAL_MISMATCH: "封条不符",
    ANOMALY_PAGE_COUNT_MISMATCH: "实物页数与调阅清单不符",
    ANOMALY_UNRESOLVED_MISSING: "缺页未找到",
}

# Why a point cannot be scored / published from the material basis alone.
BLOCK_MATERIAL_MISSING = "MATERIAL_INCOMPLETE"   # a referenced page is missing (no accepted scan)
BLOCK_MATERIAL_UNCONFIRMED = "MATERIAL_UNCONFIRMED"  # a re-scan exists but not yet confirmed
BLOCK_MATERIAL_STALE = "STALE_MATERIAL"          # task opened under a materials snapshot that has since changed

BLOCK_LABELS = {
    BLOCK_MATERIAL_MISSING: "材料缺页，评分点不可评",
    BLOCK_MATERIAL_UNCONFIRMED: "补扫未复核，评分点暂不可评",
    BLOCK_MATERIAL_STALE: "评阅材料版本已变更，需重新打开",
}

MATERIAL_COMPLETE = "COMPLETE"
MATERIAL_BLOCKED = "BLOCKED"

REVIEW_BASIS_LABEL = "评分依据页"
