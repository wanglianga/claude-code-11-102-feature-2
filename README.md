# 盲评协作平台

考试中心的盲评协作平台：派发员、评阅人、裁定专家、发布复核员、保管员、补扫操作员、补正复核员与考生各司其职。
核心约束是**每份答卷的评分点相互独立双评**，**提交前双方互不可见**，**分歧交未参与该点评阅的第三人裁定**，
**发布前必须双评齐备且裁定结案**，**发布分只做一次十进制四舍五入**。

此外，本平台还覆盖**缺页补正**这一纸质卷宗场景：一份答卷缺了一页扫描图时，评阅人发起补正，保管员找到对应纸卷、
补扫操作员补采、复核员确认页面后才恢复相关评分；**缺页绝不当作空白答案计分**，**未经确认的新图绝不替换已评材料**。

技术栈：React 19 + TypeScript + Vite（前端）、FastAPI + SQLAlchemy 2 + PostgreSQL 18 + PyJWT（后端）。

---

## 一键启动（Docker Compose）

```bash
docker compose up --build
```

> 交付内容包含可一键启动的 `docker-compose.yml` 与前后端 Dockerfile（PostgreSQL + FastAPI + nginx）。
> **本开发环境未安装 Docker，因此 compose 未在此环境实际执行**；下方“本地开发”路径、后端 API、
> 前端构建与全部自动化测试均已实际执行验证。

- 前端：<http://localhost:8080>
- 后端 API：<http://localhost:8000/api/health>
- 接口文档（FastAPI 自动 OpenAPI 3.0.3 + Swagger UI）：<http://localhost:8000/docs>、<http://localhost:8000/openapi.json>
  仓库内另有一份静态导出：`docs/openapi.json`（52 个路径，OpenAPI 3.0.3）。
  本地后端直接提供 Swagger UI；容器模式下 nginx 已把 `/docs`、`/openapi.json` 反代到后端。

首次启动后端会自动建 schema/表并写入演示数据（匿名卷、评分细则、账号、资格与身份映射）。
`docker compose down -v` 可清空数据卷重新开始。

## 本地开发（不使用 Docker）

容器内已预装 Python 3.12、Node 22、PostgreSQL 18。

```bash
# 1. 数据库（容器内已自带，库/用户/密码均为 ccdev）
#    默认连接串：postgresql+psycopg://ccdev:ccdev@127.0.0.1:5432/blind_review
psql -h 127.0.0.1 -U ccdev -d ccdev -c 'create database blind_review'   # 如不存在

# 2. 后端
cd backend
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # 可按需修改 JWT_SECRET / DATABASE_URL
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. 前端（另开一个终端）
cd frontend
npm install
npm run dev                 # http://127.0.0.1:5173，/api 已代理到 8000
```

前端生产构建：`npm run build`（产物在 `frontend/dist`）。

## 演示账号

口令统一为 `Passw0rd!`（仅用于隔离开发/演示环境，**不是**生产配置）。
登录页列出全部账号，点击即可直接登录；也可在 `GET /api/meta/accounts` 查看。

| 角色 | 账号 | 说明 |
| --- | --- | --- |
| 派发员 | `dispatch.li` | 主派发员 |
| 派发员 | `dispatch.zhao` | 第二个派发员，用于“争用最后一位裁定专家”演示 |
| 评阅人 | `reviewer.a` / `reviewer.b` / `reviewer.c` / `reviewer.d` | 四位评阅人，样例两点评分点均有资格 |
| 评阅人 | `reviewer.alias` | **与 `reviewer.a` 属于同一人员**的第二个账号（用于“同一人不能双账号同点评阅”演示） |
| 裁定专家 | `expert.wu` / `expert.qian` | 均有两点评分点裁定资格 |
| 发布复核员 | `publisher.sun` | 未齐清单 / 发布预览 / 批准发布 |
| 保管员 | `custodian.he` | 缺页补正：调阅、开封、交补扫、归还核对、封存、保管异常补核 |
| 补扫操作员 | `scanner.tang` | 仅取得本次所需包与页的补扫上传（不见考生身份） |
| 补正复核员 | `suppreview.mo` | 并列原图/新图/相邻页比对，确认同一内容或新内容 |
| 考生 | `candidate.demo`（C-2026-0001） | 对应匿名卷 S-2026-001 |
| 考生 | `candidate.half`（C-2026-0002） | 对应匿名卷 S-2026-002（半分步长案例） |
| 考生 | `candidate.edge`（C-2026-0003） | 对应匿名卷 S-2026-003（边缘总分案例） |
| 考生 | `candidate.three`（C-2026-0004） | 对应匿名卷 S-2026-004 |
| 考生 | `candidate.page`（C-2026-0005） | 对应匿名卷 S-2026-005（**缺页补正样例**） |

演示数据：

- `S-2026-001`：两点细则（P1 论点与结构 / P2 证据与表达，均满分 10、步长 1、预计 6/2 分钟）
- `S-2026-002`、`S-2026-003`：两点细则（H1/H2，满分 10、**步长 0.5**）
- `S-2026-004`：两点细则（P1/P2，步长 1），并带一份**完整 3 页试卷包**（用于整包补扫 / 内容变更重评演示）
- `S-2026-005`：两点细则（P1/P2，步长 1），**缺页补正样例**：4 页纸卷中**第 2 页漏扫**，P1 仅引用第 1 页、P2 跨第 2、3 页
- `S-2026-006`：与 S-2026-005 **共用同一条码 `PKG-2026-0005`、卷本不同**（用于"同条码不能覆盖"演示）
- 同一科目下 `RB-ESSAY-2P`（步长 1）与 `RB-ESSAY-HALF`（步长 0.5）两份细则，分数上限与步长均来自细则，不写死。

---

## 验证方式

### 自动化测试（49 项，已实际执行：49 passed）

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://ccdev:ccdev@127.0.0.1:5432/blind_review_test \
  .venv/bin/python -m pytest tests/ -q
# => 49 passed
```

覆盖内容：

| 文件 | 验证点 |
| --- | --- |
| `tests/test_scoring.py` | 4.5+6 精确均值 5.25（不先取整）；10.50→11、10.25→10、10.75→11；显式验证非银行家舍入（10.5→11）；步长/上限校验；裁定必须在范围内 |
| `tests/test_workflow.py` | 两点样例全过程（P1 4/6→5；P2 1/5→裁定→3→发布 8）；双评提交前互相不可见；同人双账号同点被拒；重复提交被拒；步长与越界评分点被拒；暂存→提交；资格撤销阻断提交；**任务取消后旧提交作废**；资格撤销使已提交评分作废；两位派发员争用最后一位专家（一人 409、专家释放后可再分配）；裁定资格撤销释放进行中的裁定；**发布后新分歧使已发布结果失效**；整卷任务必须覆盖全部评分点 |
| `tests/test_allocation.py` | 整卷 2 任务/8 分钟 vs 拆点 4 任务/6 分钟的预计；重复账号不放大合格人数（按人员计数）；跨卷“最后一位专家”被两位派发员争用（其一 409，专家释放后可再分配）；整卷与拆点在同一组分数下得到相同评分结果（P1 均值、P2 分歧） |
| `tests/test_privacy.py` | 派发/评阅接口不含考生身份；考生访问员工接口 403；拆点任务只见本点作答与细则；发布快照被篡改/过期时拒绝发布；缺评不按 0 补足；裁定人不得为该点评阅人；发布后原始评阅意见仍保留 |
| `tests/test_supplement.py` | 缺页只阻断跨页 P2、不阻断 P1；缺页点不可领/不可指派/不可发布（不按 0 补足）；补正各接口不含考生身份；定点补扫恢复 P2（调阅→开封→交补扫→上传→确认→归还→封存）；同内容清晰件保留无关评分且发布仍有效；新内容使已发布卷失效并生成重评任务；错卷本（同条码）在调阅被拒；补扫同条码异卷本不能覆盖；纸包未归还不能封存、实物页数不符留下保管异常；补正范围外原页不被删除；缺页未找到按结案且仍不可评；角色隔离（评阅人/考生不能操作保管、补扫、复核）；跨页连续门禁 |

### 端到端演示脚本（已实际跑通）

需一个干净库上运行（脚本会派发 S-2026-001 与 S-2026-002）：

```bash
# 重置演示库（按需）
psql -h 127.0.0.1 -U ccdev -d ccdev -c 'drop database if exists blind_review' -c 'create database blind_review'
cd backend && .venv/bin/uvicorn app.main:app --port 8000 &
.venv/bin/python scripts/demo_flow.py --base http://127.0.0.1:8000
```

实际输出要点：

- `S-2026-001`：P1 = (4+6)/2 = **5.0000**（差值 2 ≤ 阈值 2，取均值）；P2 = 1 与 5（差值 4 > 2）→ 分歧 → 指派专家 → 裁定 3；精确总分 **8.0000** → 发布 **8**。
- `S-2026-002`：H1、H2 均为 (4.5+6)/2 = **5.2500**；精确总分 **10.5000** → 发布 **11**。

### 缺页补正端到端脚本（已实际跑通）

同样需干净库（脚本会派发 S-2026-005 并走完整个补正链条）：

```bash
# 重置演示库（按需）
psql -h 127.0.0.1 -U ccdev -d ccdev -c 'drop database if exists blind_review' -c 'create database blind_review'
cd backend && .venv/bin/uvicorn app.main:app --port 8000 &
.venv/bin/python scripts/demo_supplement.py --base http://127.0.0.1:8000
```

实际输出要点（`demo_supplement.py` 实跑）：

- 初始：P1 引用第 1 页 → `material_status=COMPLETE` 可评；P2 跨第 2、3 页、缺第 2 页 → `MATERIAL_BLOCKED`。
- P1 双评齐备（6、8 → 均值 7.0000）；发布预览因 P2 不可评而 `ready=false`、`unresolved=[P1?...]`，**不伪造总分**。
- 评阅人发起定点补正 → 保管员按条码/卷本/封条/页数调出并开封 → 交补扫（仅授本包第 2 页）。
- 补扫操作员上传**第 1 页被拒**（`PAGE_OUT_OF_SCOPE`），上传第 2 页进入 `QUARANTINED`；此时 P2 仍 `MATERIAL_UNCONFIRMED` 不可评。
- 复核员并列原图/新图/相邻页，确认"同页替换、跨页连续"→ P2 恢复可评（`MATERIAL_COMPLETE`）。
- 纸包未归还不能封存（`PAPER_NOT_RETURNED`，扫描成功≠回库）；登记归还（实物 4 页一致，无异常）→ 封存新封条 → 案件 `RESTORED`，数字确认与纸包归还分别结清。

### 手工验证清单（界面，需在浏览器中操作）

1. **派发（整卷 vs 拆点）**：`dispatch.li` → 派发工作台 → 选中 S-2026-001。整卷双评显示 2 个任务 / 8 分钟；拆点评阅显示 4 个任务 / 6 分钟。选择其一后保存方案。
2. **评阅与盲评边界**：以 `reviewer.a`、`reviewer.b` 领取同一评分点的两个槽位，分别提交后再各自刷新——双评齐备前看不到对方分数/意见，齐备后方可看到一条匿名意见；拆点任务只显示本点作答片段。
3. **同一人双账号**：以 `reviewer.a` 领一个 P1 槽后，用 `reviewer.alias` 领另一个 P1 槽 → 页面报“同一人”冲突。
4. **暂存/提交/取消**：评阅页可暂存草稿（状态“暂存中”），提交后状态“已提交”且不能重复提交；派发页可对任务“取消 / 取消并重建”，取消已提交任务会提示旧提交作废。
5. **裁定**：`dispatch.li` → 分歧裁定分配 → 指派 `expert.wu`；以 `expert.wu` 打开裁定事项，看到作答原文 + 两份匿名意见 + 该点范围 0–10，提交超范围分会被拒，须填写理由。
6. **发布**：`publisher.sun` → 未齐清单显示缺双评/未结裁定的匿名卷；已齐备的卷可“发布预览”，界面列出每点来源（均值/裁定）、精确得分、精确总分与一次性四舍五入说明；批准后填入解释。
7. **发布后新分歧**：发布后对已发布卷的某点做“取消并重建”并重新提交不同分数 → 该点回到“分歧待分配”，原发布记录变为“已失效”，再次发布被拒直到重新裁定。
8. **争用最后专家**：两个派发员同时把同一专家指派给两个不同分歧，后提交者收到 409（专家正忙），前一项裁定后可再分配。
9. **资格撤销**：资格管理页选择“评阅资格”撤销 `reviewer.a` 的 P1 资格 → 其相关任务被取消、未提交草稿无法提交；若该点已提交则退回“仅一份有效评分”。选择“裁定资格”撤销 `expert.wu` 的 P2 资格 → 其进行中的该点裁定事项回到“待分配”，可由 `expert.qian` 接手；被撤销者再被指派将被拒。
10. **考生查询**：`candidate.demo` → 我的成绩只显示本人已批准分数与解释；`candidate.half` 看不到他人成绩。
11. **缺页阻断与补正（核心场景）**：`dispatch.li` 对 S-2026-005 拆点派发 → 派发页 P2 标“材料缺页，不可评”、P1 标“材料齐备”，并显示各点“评分依据页 第 2、3 页”。以 `reviewer.a` 打开 P2 任务应被拒（412 `MATERIAL_INCOMPLETE`）；打开 P1 任务可评，页面底部出现“发起缺页补正”表单，填入第 2 页、可选整包/定点。
12. **调出/开封/补扫/确认/归还/封存（保管与补扫）**：`custodian.he` → 纸卷调阅与归还 → 选案件 → 调出（条码 `PKG-2026-0005`、卷本 `VOL-A-2026-005`、封条、页数 4）→ 开封 → 交接补扫。`scanner.tang` → 补扫任务 → 仅见本包第 2 页，上传第 1 页被拒、第 2 页成功。`suppreview.mo` → 补扫复核 → 并列原图/新图/相邻页 → 确认“新内容 / 同页替换”，写明连续性理由。回到 `custodian.he`：纸包未归还不能封存；登记归还（可故意填错页数看保管异常与补核）→ 封存 → 案件 `RESTORED`，P2 恢复可评。
13. **同内容保留无关评分**：以 S-2026-004（完整 3 页包）先双评发布，再整包补扫第 1 页"仅清晰度变化"→ 复核员选“同一内容”→ 各点得分与发布状态不变。
14. **新内容触发重评与发布更正**：同 S-2026-004，整包补扫发现第 1 页"漏扫段落"→ 复核员选“新内容”→ P1 相关任务被取消并生成重评任务、原发布记录变为“已失效”，未重评前再次发布被拒。
15. **错卷本 / 同条码两包 / 缺页未找到**：调出时把卷本填成 S-2026-006 的 `VOL-B-2026-006`（同条码）→ 调阅被拒（`WRONG_VOLUME`）；补扫上传填异卷本 → 被拒（`SCAN_VOLUME_MISMATCH`）；保管员可“缺页未找到·结案”，案件转 `CLOSED_UNRESOLVED`，P2 仍不可评。

> 说明：本环境无可用浏览器（缺少 Chromium 依赖的系统库），界面清单为待人工执行的步骤；
> 上述后端行为已由 49 项自动化测试、`scripts/demo_flow.py` 与 `scripts/demo_supplement.py` 实际跑通覆盖。

---

## 设计说明（派发与提交边界）

### 两种派发方式的边界

- **整卷双评（WHOLE_SCRIPT）**：一份卷只建 2 个任务（甲/乙槽），各覆盖全部评分点；同一份卷同一时间只有两名评阅人。预计耗时 = 各点预计时间之和（样例 6+2=8 分钟）。任务数量少、上下文连续；提交时必须覆盖全部评分点，任一缺失即 `MISSING_POINTS`。
- **拆点评阅（SPLIT_POINTS）**：每点建 2 个任务（甲/乙槽），可指派更多合格人员并行；样例两点 → 4 个任务，预计 6 分钟出齐。每个任务**材料范围严格限定在本点**：只返回本点作答片段与该点评分细则，提交其他评分点直接 `POINT_OUT_OF_SCOPE`；单点任务缺分即 `MISSING_POINTS`。任务组合变多，但每点的“两个独立评分”规则与整卷模式完全一致，裁定规则也不变。

不完整结果处理：任务带 `status`（待领取 `OPEN` / 已领取 `CLAIMED` / 暂存 `DRAFT` / 已提交 `SUBMITTED` / 已取消 `CANCELLED`），取消任务会作废其已存提交（`SUBMISSION_VOIDED`）；点状态、未齐清单、发布校验都基于**当前有效任务的有效提交**，而不是历史上是否存在过提交。

### 评分与裁定

- 每个评分点独立校验：分值 ≥ 0、≤ 细则 `max_score`、必须是 `step` 的整数倍、最多两位小数。
- 两个有效独立评分：`|a-b| ≤ diff_threshold` → 取精确均值 `(a+b)/2`；`> diff_threshold` → 生成分歧，指派一位**未参与该点评阅**、具该点 `ADJUDICATE` 资格的专家裁定。裁定分必须在 `0..max_score` 内并填写理由（≥5 字符）。
- 同一时刻每位专家只承担一项进行中的裁定（不同卷的争用同样拒绝）。
- 有效评分数 < 2 时点状态为“仅一份有效评分/等待双评”，绝不按 0 补足。

### 发布精度

- 各点有效分以 `Decimal` 精确保存，双评均值保存精确值（4 位小数，如 `5.2500`）。
- 发布时先**累加各点精确得分**得到 `exact_total`，再对**非负总分**做**一次**十进制四舍五入：小数部分 `<0.5` 舍、`≥0.5` 进 1（非银行家舍入，非逐点取整）。
- 发布记录同时保存精确总分与发布整数分，供复核；考生的原始评阅意见与各点分数不被总分覆盖。
- 发布接口要求先读取预览，并携带 `expected_snapshot_hash`；若复核期间评分快照发生变化或预览未确认，则拒绝并提示刷新。发布后若该卷评分材料发生变化（如新分歧），已发布记录标记“已失效”，须重新裁定后重新发布。

### 身份隔离

- 考生身份存于 `identity` schema（`persons/users/candidates/candidate_identity_map`），答题与评分材料存于 `review` schema。
- 派发员与评阅人接口从不联查身份映射表，输出只含“匿名卷 + 卷号”。
- 考生查询只返回本人已批准成绩与已批准解释，不返回评分点、评阅意见、他人信息。
- 判重按**人员**（`person_id`）而非账号执行，`reviewer.alias` 与 `reviewer.a` 共享人员，无法完成同点评阅。
- 补正链条同样隔离：补扫操作员只取得本次所需**包与页**（`/api/scanner/assignments` 只返回授权页），复核员/保管员的案件视图不含考生身份，评阅人端只显示“评分依据页 + 缺页与否”，不返回原图。

### 缺页补正与纸卷保管（纸质卷宗场景）

**数据模型**（`review` schema）：`script_packages`（试卷包：条码 + 卷本 + 当前封条，**条码非唯一**）、
`package_pages`（物理页，1..N，状态 PRESENT/MISSING/QUARANTINED）、`page_images`（追加式扫描，ACCEPTED/QUARANTINED/REJECTED/SUPERSEDED，**从不删除**）、
`point_page_ranges`（评分点引用的物理页范围 + 是否需跨页连续）、`point_materials`（评分点冻结材料 + 版本号）、
`supplement_cases`（补正案件）、`retrieval_work_orders`（纸卷调阅工单）、`custody_events`/`custody_anomalies`（保管交接与异常）、
`page_confirmations`（逐页复核结论）。

**核心规则**

- **缺页阻断**：`recompute_point` 先看材料基础——某点引用的物理页若无 ACCEPTED 扫描（缺页）或有未确认补扫（QUARANTINED），该点状态置为 `MATERIAL_BLOCKED`，**覆盖任何历史提交**，绝不按 0/空白计分；阻断点不可领取、不可指派、使整卷不可发布。
- **改材重评**：确认「新内容」→ 该点 `point_materials.revision` 递增，覆盖该点的进行中/已提交任务被取消并**新建重评任务**（`is_rereview`），已发布结果经 `recompute_script` 标记 `INVALIDATED`，正式结果须经复评+再次发布更正，**不无痕改分**。
- **旧页提交被拒**：任务打开时冻结各点材料版本（`tasks.material_snapshot`）；提交时若版本已变 → `STALE_MATERIAL`。任务被重评替换后提交 → `TASK_NOT_SUBMITTABLE`。
- **同内容保留无关评分**：确认「同一内容（仅清晰度变化）」→ 不改版本、不触发重评，无关评分与发布状态保持不变。
- **原页不被删除**：确认新图只把**本页**旧的 ACCEPTED 图置 SUPERSEDED（保留），补正范围之外的页原图原样保留。
- **条码非身份**：调阅时要求条码 **且** 卷本匹配（同条码异卷本 → `WRONG_VOLUME`）；补扫上传的条码/卷本不符 → `SCAN_VOLUME_MISMATCH`/`SCAN_BARCODE_MISMATCH`，**条码相同不能覆盖**。
- **两种补正范围**：定点补扫只新增缺页，但复核须证明与既有页属同一物理卷、组合顺序无断裂（相邻页并列 + 强制填写连续性理由）；整包补扫重扫全部页以核对装订与遗漏。两者都需确认跨页连续性，**不能只看新页缩略图放行**。
- **数字确认与纸包归还分别结清**：`pages_confirmed`（全部页有 ACCEPTED 图）与 `paper_returned`（实物回库）独立记录；案件状态 `OPEN → AWAITING_CUSTODY → RESTORED`，**扫描成功不等于纸包回库**，未登记归还不能封存（`PAPER_NOT_RETURNED`）。
- **保管异常**：归还时实物页数不符 → `PAGE_COUNT_MISMATCH`；封条不符 → `SEAL_MISMATCH`；存在未处理异常时拒绝封存（`OPEN_CUSTODY_ANOMALY`），须保管员补核后再封。缺页确实找不到可「结案·缺页未找到」，该点**仍不可评**。

**可操作流程**：评阅人（`POST /api/reviewer/tasks/{id}/supplement-cases`，指页码+范围）→ 保管员调出（`/api/custodian/cases/{id}/retrieve`，核对条码/卷本/封条/页数）→ 开封（`/work-orders/{id}/open`）→ 交补扫（`/handover`）→ 补扫操作员上传（`/api/scanner/scans`，越界页 403）→ 复核员并列比对确认（`/api/supplement/images/{id}/confirm`，同内容/新内容/拒绝）→ 保管员登记归还（`/return`）→ 封存（`/seal`）→ 案件恢复、相关评分点恢复可评。

## 目录结构

```
backend/
  app/
    main.py            FastAPI 应用、异常处理、健康检查
    config.py db.py security.py schemas.py errors.py constants.py
    models.py          identity / review 两个 schema 的 ORM 模型（含试卷包/页/补正/保管）
    scoring.py         Decimal 精确算分、步长/上限校验、一次性四舍五入
    seed.py            演示数据（匿名卷、细则、账号、资格、身份映射、试卷包页）
    services/          dispatch 派发 · review 评阅 · resolution 点状态推导
                       adjudication 裁定 · publication 发布 · qualification 资格
                       material 材料可评性 · supplement 缺页补正/保管/补扫/复核
    routers/           auth · dispatcher · reviewer · adjudicator · publisher · candidate
                       custodian 保管员 · scanner 补扫操作员 · supplement_review 补正复核员
  tests/               test_scoring · test_workflow · test_privacy · test_supplement
  scripts/             demo_flow.py 主流程演示 · demo_supplement.py 缺页补正演示
frontend/
  src/                 角色页面：派发/资格/分歧分配、评阅/评分、裁定、发布、考生成绩、
                       保管员调阅归还、补扫上传、补正复核比对
docker-compose.yml     一键启动（PostgreSQL + 后端 + 前端 nginx）
```

## 重置演示数据

- Docker：`docker compose down -v && docker compose up --build`
- 本地：删除 `blind_review` 数据库后重启后端即可重新建表并种子化：

```bash
psql -h 127.0.0.1 -U ccdev -d ccdev -c 'drop database if exists blind_review' -c 'create database blind_review'
```

> 发布复核页展示的“精确总分 → 发布分”说明由后端 `rounding_note` 给出，例如
> `精确总分 10.50：小数部分 0.50 ≥ 0.5，进 1 → 11`，避免界面自行做第二次舍入。
