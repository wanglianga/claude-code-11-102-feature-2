import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, errMessage } from '../api'
import { AppShell, Badge, Card, Loading, MaterialBadge, PageHead, useApiData } from '../components'
import { useToast } from '../ui'
import type { TaskMaterialView, TaskView } from '../types'

interface DraftRow {
  point_key: string
  score: string
  comment: string
}

export function ReviewTaskPage() {
  const { taskId } = useParams()
  const { data, loading, error, reload } = useApiData<TaskView>(taskId ? `/api/reviewer/tasks/${taskId}` : null)
  const toast = useToast()
  const [rows, setRows] = useState<DraftRow[] | null>(null)
  const [busy, setBusy] = useState(false)

  const effectiveRows = useMemo(() => {
    if (!data) return []
    if (rows) return rows
    return data.items.map((item) => {
      const draft = data.draft_items.find((d) => d.point_key === item.point_key)
      return {
        point_key: item.point_key,
        score: draft?.score ?? '',
        comment: draft?.comment ?? '',
      }
    })
  }, [data, rows])

  if (loading) {
    return <AppShell active="/review"><Card title="加载中"><Loading /></Card></AppShell>
  }
  if (error) {
    return (
      <AppShell active="/review">
        <PageHead title="无法打开任务" />
        <div className="alert danger">{error}</div>
        <div style={{ marginTop: 12 }}><Link to="/review">返回任务列表</Link></div>
      </AppShell>
    )
  }
  if (!data) return null

  const submitted = data.submitted
  const readOnly = submitted || data.status === 'SUBMITTED' || data.status === 'CANCELLED'
  function updateRow(pointKey: string, patch: Partial<DraftRow>) {
    setRows(
      effectiveRows.map((row) => (row.point_key === pointKey ? { ...row, ...patch } : row)),
    )
  }

  async function saveDraft() {
    setBusy(true)
    try {
      await api.post(`/api/reviewer/tasks/${data!.task_id}/draft`, {
        items: effectiveRows.map((r) => ({ point_key: r.point_key, score: r.score === '' ? null : r.score, comment: r.comment })),
      })
      toast.push('ok', '草稿已暂存')
      setRows(null)
      reload()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function submit() {
    setBusy(true)
    try {
      await api.post(`/api/reviewer/tasks/${data!.task_id}/submit`, {
        items: effectiveRows.map((r) => ({ point_key: r.point_key, score: r.score === '' ? null : r.score, comment: r.comment })),
      })
      toast.push('ok', '评分已提交，双评齐备后可查看对方匿名意见')
      reload()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AppShell active="/review">
      <PageHead
        title={`评分任务 #${data.task_id}`}
        sub={`${data.script_ref} · ${data.mode === 'WHOLE_SCRIPT' ? '整卷双评' : '拆点评阅'} · 预计 ${data.estimated_minutes} 分钟`}
        actions={<Link to="/review"><button className="btn">返回列表</button></Link>}
      />
      {data.status === 'CANCELLED' && (
        <div className="alert danger">该任务已取消，不能再提交评分；请联系派发员重新分配。</div>
      )}
      {data.is_rereview && (
        <div className="alert info">这是一份补正后新建的重评任务：原任务因新内容影响评分点已取消，请基于当前材料重新评分。</div>
      )}
      <MaterialBanner taskId={data.task_id} />
      <Card title="评分细则与匿名作答" hint="只展示本任务范围内的评分点与作答片段">
        <div className="stack">
          {data.items.map((item) => {
            const peer = data.peer_visibility.find((p) => p.point_key === item.point_key)
            const draft = effectiveRows.find((r) => r.point_key === item.point_key)
            const blocked = item.material_status === 'BLOCKED'
            return (
              <div key={item.point_key} className="score-item">
                <div className="row" style={{ justifyContent: 'space-between' }}>
                  <h4>
                    {item.point_key} · {item.title}
                  </h4>
                  <div className="small muted">
                    满分 {item.max_score} · 步长 {item.step}
                  </div>
                </div>
                <div className="row" style={{ gap: 8, marginBottom: 6 }}>
                  <MaterialBadge materialStatus={item.material_status} missingPages={item.missing_pages} unconfirmedPages={item.unconfirmed_pages} />
                  {item.page_refs && item.page_refs.length > 0 && (
                    <span className="small muted">评分依据页：第 {item.page_refs.join('、')} 页</span>
                  )}
                </div>
                <div className="criteria">{item.criteria}</div>
                <div className="answer" style={{ maxHeight: 180 }}>{item.excerpt}</div>
                {blocked && (
                  <div className="alert warn" style={{ marginTop: 8 }}>
                    该评分点引用的页面缺页或补扫未确认，暂不可评分。缺页不会被当作空白答案计分；请发起补正。
                  </div>
                )}
                <div className="inputs" style={{ marginTop: 12 }}>
                  <div className="field">
                    <label>分数</label>
                    <div className="stepper">
                      <button
                        className="btn small"
                        disabled={readOnly || blocked}
                        onClick={() => {
                          if (!draft) return
                          const step = Number(item.step)
                          const current = draft.score === '' ? 0 : Number(draft.score)
                          const next = Math.max(0, current - step)
                          updateRow(item.point_key, { score: String(next) })
                        }}
                      >
                        −
                      </button>
                      <input
                        className="input"
                        aria-label={`${item.point_key} 分数`}
                        disabled={readOnly || blocked}
                        value={draft?.score ?? ''}
                        placeholder="0"
                        onChange={(e) => updateRow(item.point_key, { score: e.target.value })}
                      />
                      <button
                        className="btn small"
                        disabled={readOnly || blocked}
                        onClick={() => {
                          if (!draft) return
                          const step = Number(item.step)
                          const current = draft.score === '' ? 0 : Number(draft.score)
                          const next = Math.min(Number(item.max_score), current + step)
                          updateRow(item.point_key, { score: String(next) })
                        }}
                      >
                        +
                      </button>
                    </div>
                    <div className="small-note">按 {item.step} 分步长给分，上限 {item.max_score}</div>
                  </div>
                  <div className="field">
                    <label>评阅意见</label>
                    <textarea
                      className="textarea"
                      disabled={readOnly || blocked}
                      value={draft?.comment ?? ''}
                      onChange={(e) => updateRow(item.point_key, { comment: e.target.value })}
                      placeholder="写明本点判断依据（提交后仍可保留供复核）"
                    />
                  </div>
                </div>
                {!peer?.peer_visible ? (
                  <div className="peer small muted">
                    双评尚未齐备，对方分数与意见暂不可见，以免影响独立判断。
                  </div>
                ) : (
                  <div className="peer">
                    <div className="small" style={{ fontWeight: 600, color: 'var(--info)' }}>对方匿名意见</div>
                    {peer.peers.map((p, idx) => (
                      <div className="peer-card" key={idx}>
                        <div className="label">{p.anonymous_label}</div>
                        <div className="small muted">分数 {p.score}</div>
                        <div className="body">{p.comment}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
        <div className="row" style={{ marginTop: 16 }}>
          <button className="btn" disabled={busy || readOnly} onClick={saveDraft}>
            暂存
          </button>
          <button className="btn primary" disabled={busy || readOnly} onClick={submit}>
            提交
          </button>
          {data.submitted && <span className="badge green">已提交</span>}
        </div>
      </Card>
      {data.own_submission && (
        <Card
          title={data.own_submission_status === 'VOIDED' ? '我的提交（已作废）' : '我的正式提交'}
          hint={
            data.own_submission_status === 'VOIDED'
              ? '该任务已取消或资格被撤销，这份提交不再计入评分，但仍保留以供复核。'
              : '原始意见在最终总分发布后仍保留'
          }
        >
          <table>
            <thead>
              <tr>
                <th>评分点</th>
                <th className="num">分数</th>
                <th>意见</th>
              </tr>
            </thead>
            <tbody>
              {data.own_submission.map((item) => (
                <tr key={item.point_key}>
                  <td>{item.point_key}</td>
                  <td className="num mono">{item.score}</td>
                  <td>{item.comment}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </AppShell>
  )
}

function MaterialBanner({ taskId }: { taskId: number }) {
  const { data, reload } = useApiData<TaskMaterialView>(`/api/reviewer/tasks/${taskId}/material`)
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [pages, setPages] = useState('')
  const [reason, setReason] = useState('')
  const [scope, setScope] = useState('TARGETED')

  if (!data) return null
  const blocked = data.points.filter((p) => p.material_status === 'BLOCKED')
  if (blocked.length === 0 && data.open_cases.length === 0) return null

  const suggested = Array.from(new Set(blocked.flatMap((p) => p.missing_pages))).join(',')

  async function raise() {
    setBusy(true)
    try {
      const pageNos = pages
        .split(/[,\s，、]+/)
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n > 0)
      await api.post(`/api/reviewer/tasks/${taskId}/supplement-cases`, {
        missing_page_nos: pageNos,
        reason,
        scope,
      })
      toast.push('ok', '已发起缺页补正，等待保管员调阅纸卷')
      setPages('')
      setReason('')
      reload()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card
      title="评分材料与缺页补正"
      hint={blocked.length > 0 ? '存在不可评的评分点（缺页不得当作空白答案）' : '补正进行中'}
    >
      {blocked.length > 0 && (
        <div className="stack" style={{ marginBottom: 12 }}>
          {blocked.map((p) => (
            <div key={p.point_key} className="alert warn">
              <div>
                <b>{p.point_key}</b> 引用页 第 {p.page_refs.join('、') || '—'} 页 ·
                {p.missing_pages.length > 0 ? ` 缺页 第 ${p.missing_pages.join('、')} 页` : ''}
                {p.unconfirmed_pages.length > 0 ? ` 补扫待复核 第 ${p.unconfirmed_pages.join('、')} 页` : ''}
                {p.requires_continuity ? ' · 跨页评分点需核对连续性' : ''}
              </div>
            </div>
          ))}
        </div>
      )}

      {data.open_cases.length > 0 && (
        <div className="alert info" style={{ marginBottom: 12 }}>
          已发起补正：
          {data.open_cases.map((c) => (
            <Badge key={c.case_id} tone="amber" >#{c.case_id} · {c.scope === 'FULL' ? '整包' : '定点'} · {c.status}</Badge>
          ))}
        </div>
      )}

      {blocked.some((p) => p.missing_pages.length > 0) && (
        <>
          <div className="small muted" style={{ marginBottom: 6 }}>
            发起补正：填写缺失物理页码（可参考建议值），说明缺页情形。整包补扫会核对全部页的装订与遗漏，定点补扫仅补缺页但须证明跨页连续。
          </div>
          <div className="grid3">
            <div className="field">
              <label>缺失物理页码</label>
              <input className="input" value={pages} onChange={(e) => setPages(e.target.value)} placeholder={suggested || '如 2'} />
            </div>
            <div className="field">
              <label>补正范围</label>
              <select className="select" value={scope} onChange={(e) => setScope(e.target.value)}>
                <option value="TARGETED">定点补扫（仅缺页）</option>
                <option value="FULL">整包补扫（全部页复核）</option>
              </select>
            </div>
          </div>
          <div className="field">
            <label>缺页说明</label>
            <textarea className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：第2页漏扫，第1/3/4页已确认，物理包页码与交接链完备" />
          </div>
          <button className="btn primary" disabled={busy || !reason} onClick={raise}>发起缺页补正</button>
        </>
      )}
    </Card>
  )
}

