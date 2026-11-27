import { useState } from 'react'
import { api, errMessage } from '../api'
import { AppShell, Badge, Card, Loading, PageHead, useApiData } from '../components'
import { useToast } from '../ui'
import type { PendingScan, SupplementCase } from '../types'

const LINK_OPTIONS = [
  { value: 'SAME_PAGE_NEW_IMAGE', label: '同页同内容（仅清晰度变化）' },
  { value: 'SAME_PAGE_REPLACEMENT', label: '同页替换件' },
  { value: 'OTHER_PAGE', label: '新增他页（定点补扫）' },
  { value: 'DIFFERENT_VOLUME', label: '异卷本（应拒绝）' },
]

export function SupplementReviewPage() {
  const pending = useApiData<{ pending: PendingScan[] }>('/api/supplement/pending')
  const cases = useApiData<{ cases: SupplementCase[] }>('/api/supplement/cases')
  if (pending.loading) return <AppShell active="/supplement"><Card title="加载中"><Loading /></Card></AppShell>
  if (pending.error) return <AppShell active="/supplement"><div className="alert danger">{pending.error}</div></AppShell>
  const rows = pending.data?.pending ?? []
  return (
    <AppShell active="/supplement">
      <PageHead
        title="补扫复核比对"
        sub="逐页并列原图、新图与相邻页，判断新页是否属同一物理卷、跨页是否连续。仅凭新页缩略图不能放行；若只是清晰度变化应记录同一内容并保留无关评分；若确认新内容影响已有评分点，则相关任务取消重评、正式结果经复核后更正。"
      />
      {rows.length === 0 && (
        <Card title="暂无待复核补扫"><div className="empty">补扫操作员上传页面后，这里会出现原图/新图并列比对。</div></Card>
      )}
      {rows.map((p) => (
        <PendingCard key={p.image_id} scan={p} onDone={() => { pending.reload(); cases.reload() }} />
      ))}
      {cases.data && cases.data.cases.length > 0 && (
        <Card title="案件概览" hint="复核结论与仍缺材料">
          <table>
            <thead><tr><th>案件</th><th>范围</th><th>状态</th><th>缺页</th><th>影响点</th><th>仍缺材料</th></tr></thead>
            <tbody>
              {cases.data.cases.map((c) => {
                const stillMissing = c.pages.filter((p) => p.status === 'MISSING').map((p) => p.physical_page_no)
                const unconfirmed = c.pages.filter((p) => p.status === 'QUARANTINED').map((p) => p.physical_page_no)
                return (
                  <tr key={c.case_id}>
                    <td>#{c.case_id} {c.script_code}</td>
                    <td className="small">{c.scope === 'FULL' ? '整包' : '定点'}</td>
                    <td><Badge tone={c.status === 'RESTORED' ? 'green' : c.status === 'CLOSED_UNRESOLVED' ? 'red' : 'amber'}>{c.status}</Badge></td>
                    <td className="small">{c.missing_page_nos.join('、')}</td>
                    <td className="small">{c.affected_point_keys.join('、')}</td>
                    <td className="small">
                      {stillMissing.length === 0 && unconfirmed.length === 0
                        ? '无'
                        : [stillMissing.length ? `缺 第${stillMissing.join('、')}页` : '', unconfirmed.length ? `待复核 第${unconfirmed.join('、')}页` : ''].filter(Boolean).join('；')}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
      )}
    </AppShell>
  )
}

function PendingCard({ scan, onDone }: { scan: PendingScan; onDone: () => void }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState('NEW_CONTENT')
  const [link, setLink] = useState('SAME_PAGE_REPLACEMENT')
  const [reason, setReason] = useState('')

  async function confirm() {
    setBusy(true)
    try {
      const res = await api.post<{ content_changed: boolean; affects_points: string[] }>(
        `/api/supplement/images/${scan.image_id}/confirm`,
        { outcome, link_outcome: link, reason, page_complete: true },
      )
      toast.push(
        'ok',
        res.content_changed
          ? `已确认新内容，影响评分点 ${res.affects_points.join('、') || '—'}，相关任务取消重评`
          : '已确认同一内容，保留无关评分',
      )
      onDone()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card
      title={`比对 · ${scan.package_barcode} 第 ${scan.physical_page_no} 页`}
      hint={`卷本 ${scan.package_volume_no} · 引用该页的评分点：${scan.cited_by_points.join('、') || '—'}`}
      actions={<Badge tone="amber">待复核</Badge>}
    >
      <div className="grid2">
        <div>
          <div className="small muted" style={{ marginBottom: 4 }}>原图（既有接受扫描）</div>
          {scan.original_image ? (
            <div className="score-item">
              <div className="small mono">{scan.original_image.scan_image_ref}</div>
              <div className="small muted">状态 {scan.original_image.status} · 序列 {scan.original_image.sequence_no}</div>
              <div className="answer" style={{ maxHeight: 140 }}>{scan.original_image.content_excerpt ?? '（无转录）'}</div>
            </div>
          ) : (
            <div className="alert warn">原页从未扫描（缺页），无原图可对照。</div>
          )}
        </div>
        <div>
          <div className="small muted" style={{ marginBottom: 4 }}>新图（本次补扫，待确认）</div>
          <div className="score-item">
            <div className="small mono">{scan.new_image?.scan_image_ref}</div>
            <div className="small muted">状态 {scan.new_image?.status} · 序列 {scan.new_image?.sequence_no}</div>
            <div className="answer" style={{ maxHeight: 140 }}>{scan.new_image?.content_excerpt ?? '（无转录）'}</div>
          </div>
        </div>
      </div>

      <div className="small muted" style={{ marginTop: 12, marginBottom: 4 }}>相邻页（核对跨页连续与页序）</div>
      <div className="pill-list">
        {scan.adjacent_pages.map((a) => (
          <Badge key={a.physical_page_no} tone={a.status === 'PRESENT' ? 'cyan' : 'red'}>
            第 {a.physical_page_no} 页 · 序列 {a.sequence_no ?? '—'} · {a.content_excerpt?.slice(0, 18) ?? '缺'}
          </Badge>
        ))}
      </div>

      <div className="grid3" style={{ marginTop: 12 }}>
        <div className="field">
          <label>复核结论</label>
          <select className="select" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="NEW_CONTENT">新内容（影响评分点需重评）</option>
            <option value="SAME_CONTENT">同一内容（保留无关评分）</option>
            <option value="REJECTED">不予采用（退回补扫）</option>
          </select>
        </div>
        <div className="field">
          <label>页归属</label>
          <select className="select" value={link} onChange={(e) => setLink(e.target.value)}>
            {LINK_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>
      <div className="field">
        <label>采用理由（含页序/连续性说明，至少 5 字）</label>
        <textarea className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="说明新页与既有页属同一物理卷、组合顺序无断裂" />
      </div>
      <button className="btn primary" disabled={busy || reason.length < 5} onClick={confirm}>提交复核确认</button>
    </Card>
  )
}
