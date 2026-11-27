import { useState } from 'react'
import { api, errMessage } from '../api'
import { AppShell, Badge, Card, Loading, PageHead, useApiData } from '../components'
import { useToast } from '../ui'
import type { ScannerAssignment } from '../types'

export function ScannerPage() {
  const { data, loading, error, reload } = useApiData<{ orders: ScannerAssignment[] }>('/api/scanner/assignments')
  if (loading) return <AppShell active="/scan"><Card title="加载中"><Loading /></Card></AppShell>
  if (error) return <AppShell active="/scan"><div className="alert danger">{error}</div></AppShell>
  const orders = data?.orders ?? []
  return (
    <AppShell active="/scan">
      <PageHead
        title="补扫任务"
        sub="只取得本次补正所需的试卷包与页码，考生身份不会显示给你。上传的补扫页在复核员确认前不计入评分；条码相同也不能覆盖别的卷本。"
      />
      {orders.length === 0 && (
        <Card title="暂无补扫任务">
          <div className="empty">等待保管员交接待补扫的纸包后，这里会出现仅限本单包页的补扫任务。</div>
        </Card>
      )}
      {orders.map((o) => <OrderCard key={o.work_order_id} order={o} onDone={reload} />)}
    </AppShell>
  )
}

function OrderCard({ order, onDone }: { order: ScannerAssignment; onDone: () => void }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [pageNo, setPageNo] = useState(String(order.allowed_pages[0] ?? ''))
  const [ref, setRef] = useState('')
  const [barcode, setBarcode] = useState(order.package_barcode ?? '')
  const [volume, setVolume] = useState(order.package_volume_no ?? '')
  const [excerpt, setExcerpt] = useState('')

  async function upload() {
    setBusy(true)
    try {
      await api.post('/api/scanner/scans', {
        package_id: order.package_id,
        physical_page_no: Number(pageNo) || 0,
        scan_image_ref: ref || `scan://${volume}/p${pageNo}-${Date.now()}.png`,
        scan_barcode: barcode,
        scan_volume_no: volume,
        content_excerpt: excerpt,
      })
      toast.push('ok', `第 ${pageNo} 页已上传，等待补正复核员确认`)
      setRef('')
      setExcerpt('')
      onDone()
    } catch (err) {
      toast.push('error', errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card
      title={`补扫工单 #${order.work_order_id} · 包 ${order.package_barcode}`}
      hint={`卷本 ${order.package_volume_no} · ${order.scope === 'FULL' ? '整包补扫' : '定点补扫'} · 授权页码 ${order.allowed_pages.join('、')}`}
      actions={<Badge tone="blue">仅限本单包页</Badge>}
    >
      <div className="small muted" style={{ marginBottom: 8 }}>
        你只能上传授权页码；上传非授权页会被拒绝。请确保卷本与条码与调阅一致。
      </div>
      <div className="grid3">
        <div className="field">
          <label>物理页</label>
          <select className="select" value={pageNo} onChange={(e) => setPageNo(e.target.value)}>
            {order.allowed_pages.map((n) => <option key={n} value={n}>第 {n} 页</option>)}
          </select>
        </div>
        <div className="field"><label>扫描条码</label><input className="input" value={barcode} onChange={(e) => setBarcode(e.target.value)} /></div>
        <div className="field"><label>卷本</label><input className="input" value={volume} onChange={(e) => setVolume(e.target.value)} /></div>
      </div>
      <div className="field"><label>扫描图像标识（可选）</label><input className="input" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="scan://..." /></div>
      <div className="field">
        <label>页面内容转录（供复核比对，勿含身份信息）</label>
        <textarea className="textarea" value={excerpt} onChange={(e) => setExcerpt(e.target.value)} />
      </div>
      <button className="btn primary" disabled={busy || !excerpt} onClick={upload}>上传补扫页</button>

      <div className="small muted" style={{ marginTop: 12 }}>本单包页状态</div>
      <table>
        <thead><tr><th>物理页</th><th>状态</th><th>已确认</th><th>待复核</th></tr></thead>
        <tbody>
          {order.pages.map((p) => (
            <tr key={p.page_id}>
              <td>第 {p.physical_page_no} 页</td>
              <td><Badge tone={p.status === 'PRESENT' ? 'green' : p.status === 'QUARANTINED' ? 'amber' : 'red'}>{p.status}</Badge></td>
              <td className="small mono">{p.accepted_image?.scan_image_ref ?? '—'}</td>
              <td className="small mono">{p.quarantined_image?.scan_image_ref ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
