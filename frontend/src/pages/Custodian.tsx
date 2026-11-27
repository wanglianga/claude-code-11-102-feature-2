import { useEffect, useState } from 'react'
import { api, errMessage } from '../api'
import { AppShell, Badge, Card, Loading, PageHead, useApiData } from '../components'
import { useToast } from '../ui'
import type { CustodyAnomaly, SupplementCase } from '../types'

const CASE_STATUS_LABEL: Record<string, string> = {
  OPEN: '补正处理中',
  AWAITING_CUSTODY: '待纸包归还',
  RESTORED: '已补正恢复',
  CLOSED_UNRESOLVED: '结案·缺页未找到',
}

const WO_STATUS_LABEL: Record<string, string> = {
  REQUESTED: '待调阅',
  RETRIEVED: '已调出',
  OPENED: '已开封',
  SCANNING: '补扫中',
  RETURNED: '已归还（待封存核对）',
  SEALED: '已封存',
}

const ANOMALY_LABEL: Record<string, string> = {
  SEAL_MISMATCH: '封条不符',
  PAGE_COUNT_MISMATCH: '实物页数与调阅清单不符',
  WRONG_VOLUME: '卷本不符',
  WRONG_BARCODE: '条码不符',
  UNRESOLVED_MISSING: '缺页未找到',
}

interface ScannerOpt {
  id: number
  display_name: string
}

export function CustodianPage() {
  const { data, loading, error, reload } = useApiData<{ cases: SupplementCase[] }>('/api/custodian/cases')
  const [selected, setSelected] = useState<number | null>(null)
  if (loading) return <AppShell active="/custody"><Card title="加载中"><Loading /></Card></AppShell>
  if (error) return <AppShell active="/custody"><div className="alert danger">{error}</div></AppShell>
  const cases = data?.cases ?? []
  return (
    <AppShell active="/custody">
      <PageHead
        title="纸卷调阅与归还封存"
        sub="调出 → 开封 → 交补扫 → 归还核对 → 封存。扫描成功不等于纸包回库：数字页确认与纸包归还分别结清；封条或实物页数与调阅清单不符时留下保管异常，须补核后才能封存。"
      />
      <div className="grid2" style={{ alignItems: 'start' }}>
        <Card title="补正案件" hint="由评阅人发起，保管员在此调阅纸包">
          {cases.length === 0 && <div className="empty">暂无补正案件。</div>}
          {cases.map((c) => (
            <div
              key={c.case_id}
              className="score-item"
              style={{ cursor: 'pointer', borderColor: selected === c.case_id ? 'var(--primary)' : undefined }}
              onClick={() => setSelected(c.case_id)}
            >
              <div className="row" style={{ justifyContent: 'space-between' }}>
                <div>
                  <b>案件 #{c.case_id} · {c.script_code}</b>
                  <div className="small muted">条码 {c.barcode} · 卷本 {c.volume_no} · 封条 {c.current_seal_no ?? '—'}</div>
                </div>
                <Badge tone={c.status === 'RESTORED' ? 'green' : c.status === 'CLOSED_UNRESOLVED' ? 'red' : 'amber'}>
                  {CASE_STATUS_LABEL[c.status] ?? c.status}
                </Badge>
              </div>
              <div className="pill-list" style={{ marginTop: 8 }}>
                <Badge tone="blue">{c.scope === 'FULL' ? '整包补扫' : '定点补扫'}</Badge>
                <Badge tone="red">缺页：第 {c.missing_page_nos.join('、')} 页</Badge>
                <Badge tone="gray">影响评分点 {c.affected_point_keys.join('、')}</Badge>
              </div>
            </div>
          ))}
        </Card>
        {selected ? (
          <CasePanel caseId={selected} onChanged={reload} />
        ) : (
          <Card title="选择案件"><div className="empty">从左侧选择补正案件，按顺序推进纸卷保管流程。</div></Card>
        )}
      </div>
    </AppShell>
  )
}

function CasePanel({ caseId, onChanged }: { caseId: number; onChanged: () => void }) {
  const { data, loading, error, reload } = useApiData<SupplementCase>(`/api/custodian/cases/${caseId}`)
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [scanners, setScanners] = useState<ScannerOpt[]>([])

  // Form state for the retrieve step
  const [barcode, setBarcode] = useState('')
  const [volume, setVolume] = useState('')
  const [seal, setSeal] = useState('')
  const [pageCount, setPageCount] = useState('')
  const [scannerId, setScannerId] = useState('')
  const [newSeal, setNewSeal] = useState('')
  const [returnSeal, setReturnSeal] = useState('')
  const [returnCount, setReturnCount] = useState('')
  const [unfoundNote, setUnfoundNote] = useState('')

  useEffect(() => {
    if (!data) return
    setBarcode(data.barcode ?? '')
    setVolume(data.volume_no ?? '')
    setSeal(data.work_order?.prior_seal_no ?? data.current_seal_no ?? '')
    setPageCount(String(data.pages.length))
    setReturnCount(String(data.pages.length))
    setReturnSeal(data.work_order?.reissued_seal_no ?? '')
  }, [data])

  useEffect(() => {
    api.get<ScannerOpt[]>('/api/custodian/scanners')
      .then(setScanners)
      .catch(() => undefined)
  }, [])

  async function act(fn: () => Promise<unknown>, msg: string) {
    setBusy(true)
    try {
      await fn()
      toast.push('ok', msg)
      reload()
      onChanged()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Card title="加载中"><Loading /></Card>
  if (error) return <div className="alert danger">{error}</div>
  if (!data) return null
  const wo = data.work_order
  const sealed = data.status === 'RESTORED'
  const closed = data.status === 'CLOSED_UNRESOLVED'

  return (
    <div className="stack">
      <Card
        title={`案件 #${data.case_id} · ${data.script_code}`}
        hint={`条码 ${data.barcode} · 卷本 ${data.volume_no} · 当前封条 ${data.current_seal_no ?? '—'}`}
        actions={<Badge tone={sealed ? 'green' : closed ? 'red' : 'amber'}>{CASE_STATUS_LABEL[data.status] ?? data.status}</Badge>}
      >
        <div className="rule-box" style={{ marginBottom: 12 }}>
          <b>补正原因：</b>{data.reason}
          <div className="small muted" style={{ marginTop: 4 }}>
            缺页 第 {data.missing_page_nos.join('、')} 页 · 影响评分点 {data.affected_point_keys.join('、')} ·
            {data.scope === 'FULL' ? ' 整包补扫需核对全部 ' + data.pages.length + ' 页' : ' 定点补扫仅新增缺页'}
          </div>
        </div>

        <div className="small muted" style={{ marginBottom: 6 }}>页状态与有效页集</div>
        <table>
          <thead>
            <tr><th>物理页</th><th>状态</th><th>已确认扫描</th><th>待复核补扫</th><th>序列</th></tr>
          </thead>
          <tbody>
            {data.pages.map((p) => (
              <tr key={p.page_id}>
                <td>第 {p.physical_page_no} 页</td>
                <td>
                  <Badge tone={p.status === 'PRESENT' ? 'green' : p.status === 'QUARANTINED' ? 'amber' : 'red'}>
                    {p.status === 'PRESENT' ? '已确认入卷' : p.status === 'QUARANTINED' ? '补扫待复核' : '缺页'}
                  </Badge>
                </td>
                <td className="small mono">{p.accepted_image?.scan_image_ref ?? '—'}</td>
                <td className="small mono">{p.quarantined_image?.scan_image_ref ?? '—'}</td>
                <td className="small">{p.accepted_image?.sequence_no ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {!sealed && !closed && (
        <Card title="调阅与保管流程" hint={wo ? `工单 #${wo.work_order_id} · ${WO_STATUS_LABEL[wo.status] ?? wo.status}` : '尚未调出'}>
          {(!wo || wo.status === 'REQUESTED') && (
            <div className="stack">
              <div className="small muted">1. 调出：核对实物条码、卷本、封条与页数。同条码不同卷本必须拒绝。</div>
              <div className="grid3">
                <div className="field"><label>实物条码</label><input className="input" value={barcode} onChange={(e) => setBarcode(e.target.value)} /></div>
                <div className="field"><label>实物卷本</label><input className="input" value={volume} onChange={(e) => setVolume(e.target.value)} /></div>
                <div className="field"><label>封条号</label><input className="input" value={seal} onChange={(e) => setSeal(e.target.value)} /></div>
                <div className="field"><label>实物页数</label><input className="input" value={pageCount} onChange={(e) => setPageCount(e.target.value)} /></div>
                <div className="field">
                  <label>指定补扫操作员</label>
                  {scanners.length > 0 ? (
                    <select className="select" value={scannerId} onChange={(e) => setScannerId(e.target.value)}>
                      <option value="">选择操作员</option>
                      {scanners.map((s) => <option key={s.id} value={s.id}>{s.display_name}</option>)}
                    </select>
                  ) : (
                    <input className="input" placeholder="补扫操作员 user_id" value={scannerId} onChange={(e) => setScannerId(e.target.value)} />
                  )}
                </div>
              </div>
              <div className="row">
                <button
                  className="btn primary"
                  disabled={busy}
                  onClick={() =>
                    act(
                      () => api.post(`/api/custodian/cases/${data.case_id}/retrieve`, {
                        retrieved_barcode: barcode, retrieved_volume_no: volume,
                        retrieved_seal_no: seal || null, retrieved_page_count: Number(pageCount) || 0,
                        scanner_user_id: Number(scannerId) || 0, place: '一号库',
                      }),
                      '已调出并登记',
                    )
                  }
                >
                  调出纸包
                </button>
              </div>
            </div>
          )}

          {wo && wo.status === 'RETRIEVED' && (
            <div className="stack">
              <div className="small muted">2. 开封：核对封条与页数无误后开封。封条或页数不符将记录保管异常并拒绝。</div>
              <div className="row">
                <input className="input" style={{ maxWidth: 200 }} value={seal} onChange={(e) => setSeal(e.target.value)} placeholder="封条号" />
                <button className="btn primary" disabled={busy}
                  onClick={() => act(() => api.post(`/api/custodian/work-orders/${wo.work_order_id}/open`, { seal_no: seal, place: '一号库' }), '已开封')}>
                  开封
                </button>
              </div>
            </div>
          )}

          {wo && wo.status === 'OPENED' && (
            <div className="row">
              <div className="small muted">3. 交补扫：仅授本次所需包与页，操作员看不到考生身份。</div>
              <button className="btn primary" disabled={busy}
                onClick={() => act(() => api.post(`/api/custodian/work-orders/${wo.work_order_id}/handover`, { place: '扫描间' }), '已交接给补扫操作员')}>
                交接补扫
              </button>
            </div>
          )}

          {wo && (wo.status === 'SCANNING' || wo.status === 'OPENED') && (
            <div className="stack" style={{ marginTop: 10 }}>
              <div className="small muted">4. 归还核对：实物回库后按实际页数与封条登记。扫描成功不代表纸包已回库。</div>
              <div className="row">
                <input className="input" style={{ maxWidth: 160 }} value={returnCount} onChange={(e) => setReturnCount(e.target.value)} placeholder="实物页数" />
                <input className="input" style={{ maxWidth: 200 }} value={returnSeal} onChange={(e) => setReturnSeal(e.target.value)} placeholder="归还封条号" />
                <button className="btn primary" disabled={busy}
                  onClick={() => act(() => api.post(`/api/custodian/work-orders/${wo.work_order_id}/return`, {
                    returned_page_count: Number(returnCount) || 0, returned_seal_no: returnSeal || null, place: '一号库',
                  }), '已登记纸包归还')}>
                  登记归还
                </button>
              </div>
            </div>
          )}

          {wo && wo.paper_returned && !wo.sealed && (
            <div className="stack" style={{ marginTop: 10 }}>
              <div className="small muted">5. 封存：页数与数字确认均结清、且无未处理保管异常时可封存。</div>
              <div className="row">
                <input className="input" style={{ maxWidth: 220 }} value={newSeal} onChange={(e) => setNewSeal(e.target.value)} placeholder="新封条号" />
                <button className="btn primary" disabled={busy}
                  onClick={() => act(() => api.post(`/api/custodian/work-orders/${wo.work_order_id}/seal`, { new_seal_no: newSeal, place: '一号库' }), '已封存')}>
                  归还封存
                </button>
              </div>
            </div>
          )}

          {wo && (
            <div className="small muted" style={{ marginTop: 12 }}>
              数字页已确认：{wo.pages_confirmed ? '是' : '否'} · 纸包已归还：{wo.paper_returned ? '是' : '否'} · 已封存：{wo.sealed ? '是' : '否'}
            </div>
          )}
        </Card>
      )}

      {data.anomalies.length > 0 && (
        <Card title="保管异常" hint="须由保管员补核；未处理时不能封存">
          {data.anomalies.map((a) => <AnomalyRow key={a.anomaly_id} anomaly={a} onResolved={() => { reload(); onChanged() }} />)}
        </Card>
      )}

      {data.work_order && data.work_order.events.length > 0 && (
        <Card title="保管交接记录">
          <table>
            <thead><tr><th>动作</th><th>地点</th><th>时间</th></tr></thead>
            <tbody>
              {data.work_order.events.map((e) => (
                <tr key={e.event_id}>
                  <td>{e.action}</td>
                  <td>{e.place ?? '—'}</td>
                  <td className="small muted">{e.created_at ? new Date(e.created_at).toLocaleString() : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {!sealed && !closed && (
        <Card title="缺页未找到的结案">
          <div className="field">
            <label>核查说明</label>
            <textarea className="textarea" value={unfoundNote} onChange={(e) => setUnfoundNote(e.target.value)} placeholder="全库查找仍未找到时的核查说明" />
          </div>
          <button className="btn danger" disabled={busy || !unfoundNote}
            onClick={() => act(() => api.post(`/api/custodian/cases/${data.case_id}/mark-unfound`, { note: unfoundNote }), '已按缺页未找到结案')}>
            缺页未找到 · 结案
          </button>
        </Card>
      )}

      {data.confirmations.length > 0 && (
        <Card title="补正复核记录">
          <table>
            <thead><tr><th>页</th><th>结论</th><th>页归属</th><th>影响点</th><th>理由</th></tr></thead>
            <tbody>
              {data.confirmations.map((c) => (
                <tr key={c.confirmation_id}>
                  <td>#{c.page_id}</td>
                  <td>{c.outcome === 'SAME_CONTENT' ? '同一内容' : c.outcome === 'NEW_CONTENT' ? '新内容' : '不予采用'}</td>
                  <td className="small">{c.link_outcome}</td>
                  <td>{c.affects_points.join('、') || '—'}</td>
                  <td className="small muted">{c.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}

function AnomalyRow({ anomaly, onResolved }: { anomaly: CustodyAnomaly; onResolved: () => void }) {
  const toast = useToast()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="score-item" style={{ marginBottom: 8 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div>
          <Badge tone={anomaly.status === 'OPEN' ? 'red' : 'green'}>{ANOMALY_LABEL[anomaly.kind] ?? anomaly.kind}</Badge>
          <div className="small muted" style={{ marginTop: 4 }}>{JSON.stringify(anomaly.detail)}</div>
        </div>
        <span className="small muted">{anomaly.status}</span>
      </div>
      {anomaly.status === 'OPEN' && (
        <div className="row" style={{ marginTop: 8 }}>
          <input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="补核说明" />
          <button
            className="btn small primary"
            disabled={busy || !note}
            onClick={async () => {
              setBusy(true)
              try {
                await api.post(`/api/custodian/anomalies/${anomaly.anomaly_id}/resolve`, { note })
                toast.push('ok', '保管异常已补核')
                onResolved()
              } catch (err) {
                toast.push('error', errMessage(err))
              } finally {
                setBusy(false)
              }
            }}
          >
            补核结清
          </button>
        </div>
      )}
      {anomaly.resolution_note && <div className="small" style={{ marginTop: 6 }}>补核：{anomaly.resolution_note}</div>}
    </div>
  )
}
