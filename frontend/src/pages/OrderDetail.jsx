import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Pencil, Plus, Printer, Download, Eye, Trash2, ClipboardList,
  IndianRupee, Wallet, TrendingUp, CalendarDays, MapPin, Package, FileText,
  Receipt, Upload, CheckCircle2, AlertTriangle, Undo2, FileSpreadsheet,
} from 'lucide-react'
import {
  api, downloadAttachment, openAttachmentPreview, openOrderPdf, downloadOrderPdf,
  downloadWorkOrderReport,
} from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, Empty, Progress, Tabs, Spinner, Field } from '../components/ui'
import { OrderForm } from './Orders'
import AssignmentForm from '../components/AssignmentForm'
import FileUpload from '../components/FileUpload'
import PersonAvatar from '../components/PersonAvatar'
import { useSettings } from '../settings'
import { inr, inr2, fmtDate, todayISO, statusTone, isOverdue, fileSize, siteLabel } from '../utils'
import { previewExtractJob, emptySheet, SheetGrid, rowsFromGrid, gridFromMappedRows, numericRowsFromGrid, SundryChargesFooter, parseSundryPercent } from './OrderExtract'

export default function OrderDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const { companyName } = useSettings()
  const [o, setO] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [divisions, setDivisions] = useState([])
  const [clients, setClients] = useState([])
  const [orders, setOrders] = useState([])
  const [labourers, setLabourers] = useState([])
  const [meta, setMeta] = useState(null)
  const [editOpen, setEditOpen] = useState(false)
  const [assignOpen, setAssignOpen] = useState(false)
  const [tab, setTab] = useState('assignments')
  const [pdfBusy, setPdfBusy] = useState(false)
  const [returnOpen, setReturnOpen] = useState(false)
  const [returnGrid, setReturnGrid] = useState(emptySheet('return_create'))
  const [returnDate, setReturnDate] = useState(todayISO())
  const [returnNumber, setReturnNumber] = useState('')
  const [returnBusy, setReturnBusy] = useState(false)
  const [returnError, setReturnError] = useState('')
  const [receiptOpen, setReceiptOpen] = useState(false)
  const [receiptDate, setReceiptDate] = useState(todayISO())
  const [receiptNumber, setReceiptNumber] = useState('')
  const [receiptRemarks, setReceiptRemarks] = useState('')
  const [receiptQty, setReceiptQty] = useState({})
  const [receiptBusy, setReceiptBusy] = useState(false)
  const [receiptError, setReceiptError] = useState('')
  const [exportBusy, setExportBusy] = useState(false)
  const [editingReceipt, setEditingReceipt] = useState(null)
  const [editingReturn, setEditingReturn] = useState(null)
  const pdfInput = useRef(null)
  const returnLock = useRef(false)
  const receiptLock = useRef(false)

  const load = useCallback(() => {
    return api.get(`/orders/${id}`).then(setO).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [id])

  useEffect(() => {
    load()
    Promise.all([api.get('/divisions'), api.get('/orders'), api.get('/labourers?active=true'), api.get('/meta'), api.get('/company-clients')])
      .then(([d, ord, l, m, c]) => { setDivisions(d); setOrders(ord); setLabourers(l); setMeta(m); setClients(c) })
      .catch(() => {})
  }, [load])

  if (loading) return <Loading label="Loading order..." />
  if (error || !o) return <div className="alert alert-danger">{error || 'Order not found'}</div>

  const schemeUsed = o.scheme_value ? Math.round((o.actual_cost / o.scheme_value) * 100) : 0
  const labourUsed = o.labour_value ? Math.round((o.labour_actual / o.labour_value) * 100) : 0
  const labourActual = o.assignments.reduce((s, a) => s + a.labour_actual, 0)

  const uploadPdf = async (file) => {
    if (!file) return
    const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
    if (!isPdf) { toast.error('Only PDF documents are allowed'); return }
    if (file.size > 10 * 1024 * 1024) { toast.error('PDF exceeds the 10 MB limit'); return }
    setPdfBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      await api.upload(`/orders/${o.id}/pdf`, fd)
      toast.success('PDF document uploaded')
      load()
    } catch (e) { toast.error(e.message) } finally {
      setPdfBusy(false)
      if (pdfInput.current) pdfInput.current.value = ''
    }
  }

  const removePdf = async () => {
    setPdfBusy(true)
    try {
      await api.del(`/orders/${o.id}/pdf`)
      toast.success('PDF document removed')
      load()
    } catch (e) { toast.error(e.message) } finally { setPdfBusy(false) }
  }

  return (
    <>
      <div className="breadcrumb no-print">
        <Link to="/orders">Work Orders</Link><span>/</span><span>{o.order_number}</span>
      </div>

      <div className="print-head">
        <h2>{o.order_number} — {o.project_name}</h2>
        <p>{companyName} · Labour value {inr(o.labour_value)} · Scheme value {inr(o.scheme_value)} · Status {o.status}</p>
      </div>

      <div className="detail-hero">
        <div>
          <div className="code">{o.order_number}</div>
          <h1>{o.project_name || 'Work Order'}</h1>
          <div className="detail-meta">
            <Badge tone={statusTone(o.status)} dot>{o.status}</Badge>
            {o.division_name && <Badge tone="primary">{o.division_name}</Badge>}
            <Badge tone="neutral">{siteLabel(o)}</Badge>
            {o.client_name && <Badge tone="neutral">{o.client_name}</Badge>}
            <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <MapPin size={13} /> {o.work_location || 'No location'}
            </span>
            <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <CalendarDays size={13} /> {fmtDate(o.order_date)}
            </span>
          </div>
        </div>
        <div className="page-actions no-print">
          <button className={`btn ${receiptOpen && !editingReceipt ? 'btn-primary' : 'btn-ghost'}`} onClick={() => {
            setReceiptError('')
            setEditingReceipt(null)
            setReceiptDate(todayISO())
            setReceiptNumber(o.next_receipt_number || '')
            setReceiptRemarks('')
            setReceiptQty({})
            setReceiptOpen((v) => !v)
            setReturnOpen(false)
            setEditingReturn(null)
          }}>
            <ClipboardList size={15} /> Record Receipt
          </button>
          <button className={`btn ${returnOpen && !editingReturn ? 'btn-primary' : 'btn-ghost'}`} onClick={() => {
            setReturnError('')
            setEditingReturn(null)
            setReturnGrid(emptySheet('return_create'))
            setReturnDate(todayISO())
            setReturnNumber(o.next_return_number || '')
            setReturnOpen((v) => !v)
            setReceiptOpen(false)
            setEditingReceipt(null)
          }}>
            <Undo2 size={15} /> Return Material
          </button>
          <button className="btn btn-ghost" disabled={exportBusy} onClick={async () => {
            if (exportBusy) return
            setExportBusy(true)
            try {
              await downloadWorkOrderReport(o.id, o.order_number)
              toast.success('Work order report downloaded')
            } catch (e) { toast.error(e.message || 'Unable to export work order report') }
            finally { setExportBusy(false) }
          }}>
            {exportBusy ? <Spinner size={15} /> : <FileSpreadsheet size={15} />}
            {exportBusy ? 'Exporting...' : 'Export Work Order Report'}
          </button>
          <button className="btn btn-ghost" onClick={() => window.print()}><Printer size={15} /> Print / Save as PDF</button>
          <button className="btn btn-ghost" onClick={() => setEditOpen(true)}><Pencil size={15} /> Edit order</button>
          <button className="btn btn-primary" onClick={() => setAssignOpen(true)}><Plus size={15} /> Add assignment</button>
        </div>
      </div>

      {receiptOpen && (
        <RecordReceiptPanel
          order={o}
          editingReceipt={editingReceipt}
          receiptDate={receiptDate}
          receiptNumber={receiptNumber}
          remarks={receiptRemarks}
          qty={receiptQty}
          busy={receiptBusy}
          error={receiptError}
          onDate={setReceiptDate}
          onNumber={setReceiptNumber}
          onRemarks={setReceiptRemarks}
          onQty={(id, value) => setReceiptQty((prev) => ({ ...prev, [id]: value }))}
          onCancel={() => {
            setReceiptOpen(false)
            setEditingReceipt(null)
            setReceiptError('')
            setReceiptQty({})
          }}
          onSave={async () => {
            if (receiptLock.current || receiptBusy) return
            const descRows = (o.order_materials || []).filter((r) => (r.kind || '') === 'material_description')
            const ownQty = (mid) => (editingReceipt?.lines || [])
              .filter((l) => l.order_material_id === mid)
              .reduce((s, l) => s + (Number(l.quantity) || 0), 0)
            const lines = descRows.map((r) => {
              const receiveNow = Number(String(receiptQty[r.id] ?? '').replace(/,/g, ''))
              const remaining = remainingFromApproved(r, editingReceipt ? ownQty(r.id) : 0)
              const existingLine = (editingReceipt?.lines || []).find((l) => l.order_material_id === r.id)
              return {
                id: existingLine?.id,
                order_material_id: r.id,
                serial_no: r.serial_no,
                material_code: r.material_code,
                description: r.material_description || r.description,
                unit: r.unit,
                unit_rate: materialRate(r),
                quantity: Number.isNaN(receiveNow) ? 0 : receiveNow,
                remaining,
              }
            }).filter((r) => r.quantity > 0)
            if (!lines.length) { setReceiptError('Enter at least one Receive Now quantity greater than 0'); return }
            const negative = lines.find((r) => r.quantity < 0)
            if (negative) { setReceiptError('Receive Now cannot be negative'); return }
            const over = lines.find((r) => r.quantity - (r.remaining || 0) > 0.0001)
            if (over) { setReceiptError(`Receive Now exceeds remaining approved quantity for ${over.material_code || over.description || 'a material'}`); return }
            if (!receiptDate) { setReceiptError('Receipt date is required'); return }
            receiptLock.current = true
            setReceiptBusy(true); setReceiptError('')
            try {
              const payload = {
                receipt_date: receiptDate,
                receipt_number: receiptNumber,
                remarks: receiptRemarks,
                lines: lines.map(({ remaining, ...row }) => row),
              }
              const saved = editingReceipt
                ? await api.put(`/orders/${o.id}/receipts/${editingReceipt.id}`, payload)
                : await api.post(`/orders/${o.id}/receipts`, payload)
              toast.success(`${saved.receipt_number || 'Receipt'} ${editingReceipt ? 'updated' : 'saved'}`)
              setReceiptOpen(false)
              setEditingReceipt(null)
              setReceiptQty({})
              setReceiptRemarks('')
              load()
            } catch (e) { setReceiptError(e.message) } finally {
              receiptLock.current = false
              setReceiptBusy(false)
            }
          }}
        />
      )}

      {returnOpen && (
        <ReturnMaterialPanel
          order={o}
          editing={!!editingReturn}
          grid={returnGrid}
          returnDate={returnDate}
          returnNumber={returnNumber}
          busy={returnBusy}
          error={returnError}
          onDate={setReturnDate}
          onNumber={setReturnNumber}
          onGrid={setReturnGrid}
          onCancel={() => {
            setReturnOpen(false)
            setEditingReturn(null)
            setReturnError('')
            setReturnGrid(emptySheet('return_create'))
          }}
          onSave={async () => {
            if (returnLock.current || returnBusy) return
            if (!returnDate) { setReturnError('Return date is required'); return }
            const rows = numericRowsFromGrid(applyReturnCalcs(returnGrid, o.order_materials || []), 'material_description')
              .map((r) => {
                const qty = r.quantity
                const amount = r.total_amount
                let rate = r.unit_rate
                if ((rate == null || Number.isNaN(rate)) && qty && amount != null) rate = Math.round((amount / qty) * 100) / 100
                return { ...r, unit_rate: rate, description: r.material_description || r.description }
              })
              .filter((r) => r.quantity != null && !Number.isNaN(r.quantity) && r.quantity > 0)
            if (!rows.length) { setReturnError('Enter or paste at least one return row with quantity'); return }
            const badRate = rows.find((r) => r.unit_rate == null || Number.isNaN(r.unit_rate) || r.unit_rate < 0)
            if (badRate) { setReturnError('Rate must be a valid non-negative number'); return }
            returnLock.current = true
            setReturnBusy(true); setReturnError('')
            try {
              const saved = editingReturn
                ? await api.put(`/orders/${o.id}/returns/${editingReturn.id}`, {
                    ...rows[0],
                    return_date: returnDate || rows[0].return_date || editingReturn.return_date || todayISO(),
                    return_number: returnNumber || editingReturn.return_number,
                  })
                : await api.post(`/orders/${o.id}/returns`, {
                    return_date: returnDate || todayISO(),
                    return_number: returnNumber,
                    rows,
                  })
              const count = editingReturn ? 1 : saved.count
              const savedNumber = editingReturn
                ? (saved.return_number || returnNumber)
                : ((saved.rows && saved.rows[0] && saved.rows[0].return_number) || returnNumber)
              toast.success(editingReturn ? `${savedNumber || 'Return'} updated` : `${savedNumber || 'Return'} · ${count} row${count === 1 ? '' : 's'} saved`)
              setReturnGrid(emptySheet('return_create'))
              setEditingReturn(null)
              setReturnOpen(false)
              load()
            } catch (e) { setReturnError(e.message) } finally {
              returnLock.current = false
              setReturnBusy(false)
            }
          }}
        />
      )}

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Labour value</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(o.labour_value)}</div>
          <div className="stat-foot"><span className="stat-sub">Allocated labour cost</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Scheme value</span><span className="stat-icon"><ClipboardList size={17} /></span></div>
          <div className="stat-value">{inr(o.scheme_value)}</div>
          <div className="stat-foot"><span className="stat-sub">Total scheme allocation</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Actual cost</span><span className="stat-icon"><Wallet size={17} /></span></div>
          <div className="stat-value">{inr(o.actual_cost)}</div>
          <div className="stat-foot"><span className="stat-sub">Estimated {inr(o.estimated_cost)}</span></div>
        </div>
        <div className={`stat-card ${o.scheme_variance >= 0 ? 'stat-success' : 'stat-danger'}`}>
          <div className="stat-top"><span className="stat-label">Scheme remaining</span><span className="stat-icon"><TrendingUp size={17} /></span></div>
          <div className="stat-value">{inr(o.scheme_variance)}</div>
          <div className="stat-foot"><span className="stat-sub">{schemeUsed}% of scheme used</span></div>
        </div>
      </div>

      <div className="grid-1-2" style={{ marginBottom: 16 }}>
        <Card>
          <div className="card-head"><h3>Order information</h3></div>
          <div className="card-body">
            <div className="kv-grid">
              <div className="kv"><span className="kv-label">Client / Department</span><span className="kv-value">{o.client_name || '—'}</span></div>
              <div className="kv"><span className="kv-label">Vendor Code</span><span className="kv-value">{o.vendor_code || '—'}</span></div>
              <div className="kv"><span className="kv-label">Division</span><span className="kv-value">{o.division_name || '—'}</span></div>
              <div className="kv"><span className="kv-label">Supply / Substation</span><span className="kv-value">{siteLabel(o)}</span></div>
              <div className="kv"><span className="kv-label">Order date</span><span className="kv-value">{fmtDate(o.order_date)}</span></div>
              <div className="kv"><span className="kv-label">Work location</span><span className="kv-value">{o.work_location || '—'}</span></div>
              <div className="kv"><span className="kv-label">Date of commencement</span><span className="kv-value">{fmtDate(o.due_date || o.commencement_date)}</span></div>
              <div className="kv"><span className="kv-label">Date of completion</span><span className="kv-value">{fmtDate(o.completion_date)}</span></div>
              <div className="kv"><span className="kv-label">Start date</span><span className="kv-value">{fmtDate(o.start_date)}</span></div>
              <div className="kv"><span className="kv-label">Expected completion</span><span className="kv-value">{fmtDate(o.expected_end_date)}</span></div>
              <div className="kv"><span className="kv-label">Labour value</span><span className="kv-value money">{inr(o.labour_value)}</span></div>
              {o.tax_amount > 0 && <div className="kv"><span className="kv-label">GST @ 18% on Labour</span><span className="kv-value money">{inr2(o.tax_amount)}</span></div>}
              {(o.supervision_charges_percent || 0) > 0 && <div className="kv"><span className="kv-label">Supervision Charges</span><span className="kv-value">{o.supervision_charges_percent}%</span></div>}
              {(o.cess_percent || 0) > 0 && <div className="kv"><span className="kv-label">Cess</span><span className="kv-value">{o.cess_percent}%</span></div>}
              <div className="kv"><span className="kv-label">Scheme value</span><span className="kv-value money">{inr(o.scheme_value)}</span></div>
              {o.contractor_name && <div className="kv"><span className="kv-label">Contractor</span><span className="kv-value">{o.contractor_name}</span></div>}
              {o.plant && <div className="kv"><span className="kv-label">Plant</span><span className="kv-value">{o.plant}</span></div>}
              {o.store_name && <div className="kv"><span className="kv-label">Store</span><span className="kv-value">{o.store_name}</span></div>}
              {o.req_no && <div className="kv"><span className="kv-label">Req No</span><span className="kv-value">{o.req_no}</span></div>}
              {o.po_number && <div className="kv"><span className="kv-label">PO number</span><span className="kv-value">{o.po_number}{o.po_date ? ` · ${fmtDate(o.po_date)}` : ''}</span></div>}
              {o.memo_number && <div className="kv"><span className="kv-label">Memo number</span><span className="kv-value">{o.memo_number}</span></div>}
              {o.wbs_number && <div className="kv"><span className="kv-label">E Office Number</span><span className="kv-value">{o.wbs_number}</span></div>}
              {o.network_number && <div className="kv"><span className="kv-label">Network</span><span className="kv-value">{o.network_number}</span></div>}
              {o.reservation_number && <div className="kv"><span className="kv-label">Reservation</span><span className="kv-value">{o.reservation_number}</span></div>}
              {o.project_id && <div className="kv"><span className="kv-label">Project Id and Order Number</span><span className="kv-value">{o.project_id}</span></div>}
              {o.reference_number && <div className="kv"><span className="kv-label">Reference</span><span className="kv-value">{o.reference_number}</span></div>}
              {o.document_total > 0 && <div className="kv"><span className="kv-label">Document total</span><span className="kv-value money">{inr(o.document_total)}</span></div>}
              <div className="kv"><span className="kv-label">Work completion</span><span className="kv-value">{o.progress}% ({o.completed_count}/{o.assignment_count} assignments)</span></div>
              {o.legacy_contract_value > 0 && !o.labour_value && !o.scheme_value && (
                <div className="kv"><span className="kv-label">Legacy contract value</span>
                  <span className="kv-value money">{inr(o.legacy_contract_value)} <span className="small muted">(retained from earlier records — set labour and scheme values)</span></span></div>
              )}
            </div>
            <div className="divider" />
            <div className="kv"><span className="kv-label">Work description</span>
              <span className="kv-value" style={{ fontWeight: 400, lineHeight: 1.6 }}>{o.description || 'No description recorded.'}</span></div>
            {o.remarks && <><div className="divider" /><div className="kv"><span className="kv-label">Remarks</span>
              <span className="kv-value" style={{ fontWeight: 400 }}>{o.remarks}</span></div></>}
          </div>
        </Card>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card>
            <div className="card-head"><h3>Cost breakdown</h3></div>
            <div className="card-body" style={{ paddingTop: 10 }}>
              <div className="info-list">
                <div className="info-row"><span>Labour value</span><span>{inr(o.labour_value)}</span></div>
                <div className="info-row"><span>Scheme value</span><span>{inr(o.scheme_value)}</span></div>
                <div className="info-row"><span>Estimated cost (all assignments)</span><span>{inr(o.estimated_cost)}</span></div>
                <div className="info-row"><span>Estimated material</span><span>{inr(o.material_estimated)}</span></div>
                <div className="info-row"><span>Actual material used</span><span>{inr(o.material_actual)}</span></div>
                <div className="info-row"><span>Returned material</span><span>{inr(o.material_return_amount || 0)}</span></div>
                <div className="info-row"><span>Actual labour</span><span>{inr(labourActual)}</span></div>
                <div className="info-row"><span>Other actual expenses</span><span>{inr(o.expenses.reduce((s, e) => s + (e.category === 'Labour' ? 0 : e.actual_amount), 0))}</span></div>
                <div className="info-row total"><span>Total actual cost</span>
                  <span style={{ color: o.actual_cost > o.scheme_value ? 'var(--danger)' : 'var(--success)' }}>{inr(o.actual_cost)}</span></div>
                <div className="info-row"><span>Labour value remaining</span>
                  <span style={{ color: o.labour_variance >= 0 ? 'var(--success)' : 'var(--danger)' }}>{inr(o.labour_variance)}</span></div>
                <div className="info-row"><span>Scheme value remaining</span>
                  <span style={{ color: o.scheme_variance >= 0 ? 'var(--success)' : 'var(--danger)' }}>{inr(o.scheme_variance)}</span></div>
                <div className="info-row"><span>Labour / scheme utilisation</span>
                  <span>{labourUsed}% / {schemeUsed}%</span></div>
              </div>
              <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className="flex-between small muted"><span>Labour value used</span><span>{labourUsed}%</span></div>
                <Progress value={Math.min(labourUsed, 100)} tone={labourUsed > 100 ? 'danger' : labourUsed > 85 ? 'warn' : 'success'} />
                <div className="flex-between small muted"><span>Scheme value used</span><span>{schemeUsed}%</span></div>
                <Progress value={Math.min(schemeUsed, 100)} tone={schemeUsed > 100 ? 'danger' : schemeUsed > 85 ? 'warn' : 'success'} />
              </div>
              {schemeUsed > 100 && (
                <div className="alert alert-danger mt-16"><AlertTriangle size={15} />
                  <span>Actual cost has exceeded the scheme value by {inr(o.actual_cost - o.scheme_value)}.</span></div>
              )}
            </div>
          </Card>

          <Card>
            <div className="card-head">
              <h3>Order PDF</h3>
              {o.pdf && <Badge tone="success" dot>Attached</Badge>}
            </div>
            <div className="card-body">
              {o.pdf ? (
                <div className="pdf-banner">
                  <FileText size={22} className="pdf-icon" />
                  <div className="pdf-meta">
                    <strong title={o.pdf.original_name}>{o.pdf.original_name}</strong>
                    <small>{fileSize(o.pdf.size_bytes)} · uploaded {fmtDate(o.pdf.created_at?.slice(0, 10))}</small>
                  </div>
                  <div className="pdf-actions">
                    <button className="btn btn-ghost btn-sm" onClick={() => openOrderPdf(o.id).catch((e) => toast.error(e.message))}>
                      <Eye size={14} /> View
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={() => downloadOrderPdf(o.id, o.pdf.original_name).catch((e) => toast.error(e.message))}>
                      <Download size={14} /> Download
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={() => pdfInput.current?.click()} disabled={pdfBusy}>
                      {pdfBusy ? <Spinner size={14} /> : <Upload size={14} />} Replace
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={removePdf} disabled={pdfBusy}><Trash2 size={14} /> Remove</button>
                  </div>
                </div>
              ) : (
                <div className="pdf-drop" role="button" tabIndex={0} onClick={() => !pdfBusy && pdfInput.current?.click()}
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pdfInput.current?.click() } }}>
                  {pdfBusy ? <Spinner size={20} /> : <Upload size={20} />}
                  <div className="pdf-meta">
                    <strong>{pdfBusy ? 'Uploading...' : 'Upload order PDF'}</strong>
                    <small>Work order, scheme approval, estimate or supporting document · PDF only, max 10 MB</small>
                  </div>
                </div>
              )}
              <input ref={pdfInput} type="file" accept="application/pdf,.pdf" style={{ display: 'none' }}
                onChange={(e) => uploadPdf(e.target.files?.[0])} />
              {!o.pdf && (
                <p className="small muted mt-16" style={{ marginTop: 10 }}>
                  Attach the signed work order or scheme approval document for quick access.
                </p>
              )}
              {(o.extract_jobs || []).length > 0 && (
                <>
                  <div className="divider" />
                  <div className="kv" style={{ marginBottom: 8 }}>
                    <span className="kv-label">Source documents</span>
                  </div>
                  <div className="source-doc-list">
                    {(o.extract_jobs || []).map((job) => (
                      <div key={job.id} className="source-doc-row">
                        <FileText size={16} className="pdf-icon" />
                        <div className="pdf-meta">
                          <strong title={job.original_name}>{job.original_name || 'Extracted document'}</strong>
                          <small>
                            {job.kind === 'material_description' ? 'Description of Material' : 'Material / Service'}
                            {job.page_count ? ` · ${job.page_count} page${job.page_count === 1 ? '' : 's'}` : ''}
                            {job.size_bytes ? ` · ${fileSize(job.size_bytes)}` : ''}
                          </small>
                        </div>
                        {job.file_url && (
                          <button type="button" className="btn btn-ghost btn-sm"
                            onClick={() => previewExtractJob(job)}>
                            <Eye size={14} /> View
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </Card>
        </div>
      </div>

      <OrderMaterialsView order={o} orderId={o.id} rows={o.order_materials || []} onSaved={load} />
      <MaterialReceiptHistory
        orderId={o.id}
        receipts={o.material_receipts || []}
        totalQty={o.material_receipt_qty || 0}
        totalAmount={o.material_receipt_amount || 0}
        onSaved={load}
        onDelete={async (row) => {
          try {
            await api.del(`/orders/${o.id}/receipts/${row.id}`)
            toast.success('Receipt removed')
            load()
          } catch (e) { toast.error(e.message) }
        }}
      />
      <ReturnedMaterialTable
        orderId={o.id}
        orderMaterials={o.order_materials || []}
        rows={o.material_returns || []}
        totalQty={o.material_return_qty || 0}
        totalAmount={o.material_return_amount || 0}
        onSaved={load}
        onDelete={async (row) => {
          try {
            await api.del(`/orders/${o.id}/returns/${row.id}`)
            toast.success('Return row removed')
            load()
          } catch (e) { toast.error(e.message) }
        }}
      />

      <Card className="no-print">
        <Tabs active={tab} onChange={setTab} tabs={[
          { key: 'assignments', label: 'Assignments', count: o.assignments.length },
          { key: 'materials', label: 'Assignment materials', count: o.materials.length },
          { key: 'expenses', label: 'Expenses', count: o.expenses.length },
          { key: 'files', label: 'Documents', count: o.attachments.length },
        ]} />

        {tab === 'assignments' && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Assignment</th><th>Work date</th><th>Work</th><th>Labourers</th><th>Status</th>
                <th>Payment</th><th className="num">Estimated</th><th className="num">Balance</th></tr></thead>
              <tbody>
                {o.assignments.map((a) => (
                  <tr key={a.id} className="clickable" onClick={() => navigate(`/assignments/${a.id}`)}>
                    <td><strong className="mono">{a.assignment_code}</strong></td>
                    <td className="nowrap">{fmtDate(a.work_date)}</td>
                    <td style={{ maxWidth: 280 }}><div className="cell-main">
                      <strong style={{ fontWeight: 500, whiteSpace: 'normal' }}>{a.project_description}</strong>
                      <small>{a.site_location}</small>
                    </div></td>
                    <td><div className="avatar-stack">
                      {a.labourers.slice(0, 3).map((l) => <PersonAvatar key={l.id} name={l.full_name} photoUrl={l.photo_url} className="mini-avatar" />)}
                      {a.labourers.length > 3 && <div className="avatar-more">+{a.labourers.length - 3}</div>}
                      {!a.labourers.length && <span className="muted small">—</span>}
                    </div></td>
                    <td><Badge tone={statusTone(a.status)} dot>{a.status}</Badge>
                      {isOverdue(a) && <div style={{ marginTop: 3 }}><Badge tone="danger">Overdue</Badge></div>}</td>
                    <td><Badge tone={statusTone(a.payment_status)}>{a.payment_status || 'Unpaid'}</Badge></td>
                    <td className="num">{inr(a.total_estimated)}</td>
                    <td className="num" style={{ fontWeight: 600 }}>{inr(a.balance_due ?? a.total_actual)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {o.assignments.length === 0 && <Empty icon={CalendarCheckIcon} title="No assignments yet"
              message="Add a daily assignment to start tracking work against this order." />}
          </div>
        )}

        {tab === 'materials' && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Material</th><th>Assignment</th><th className="num">Required</th><th className="num">Est. total</th>
                <th className="num">Used</th><th className="num">Actual total</th><th>Status</th></tr></thead>
              <tbody>
                {o.materials.map((m) => (
                  <tr key={m.id} className="clickable" onClick={() => navigate(`/assignments/${m.assignment_id}`)}>
                    <td><div className="cell-main"><strong>{m.name}</strong><small>{m.specification}</small></div></td>
                    <td className="mono">{m.assignment_code}</td>
                    <td className="num">{m.qty_required} {m.unit}</td>
                    <td className="num">{inr(m.estimated_total)}</td>
                    <td className="num">{m.qty_used} {m.unit}</td>
                    <td className="num">{inr(m.actual_total)}</td>
                    <td><Badge tone={statusTone(m.status)} dot>{m.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {o.materials.length === 0 && <Empty icon={Package} title="No materials" message="Materials are added on individual assignments." />}
          </div>
        )}

        {tab === 'expenses' && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Date</th><th>Category</th><th>Description</th><th>Assignment</th>
                <th className="num">Actual</th><th className="num">Paid</th><th>Method</th></tr></thead>
              <tbody>
                {o.expenses.map((e) => (
                  <tr key={e.id}>
                    <td className="nowrap">{fmtDate(e.expense_date)}</td>
                    <td><Badge tone={e.category === 'Labour' ? 'info' : 'neutral'}>{e.category}</Badge></td>
                    <td>{e.description}</td>
                    <td className="mono">{e.assignment_code || '—'}</td>
                    <td className="num"><strong>{inr(e.actual_amount)}</strong></td>
                    <td className="num">{inr(e.paid_amount)}</td>
                    <td>{e.payment_method}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {o.expenses.length === 0 && <Empty icon={Receipt} title="No expenses" message="Expenses recorded against this order appear here." />}
          </div>
        )}

        {tab === 'files' && (
          <div className="card-body">
            <FileUpload orderId={o.id} divisionId={o.division_id} categories={meta?.attachment_categories || []} onUploaded={load} />
            <div className="divider" />
            {o.attachments.length === 0 ? <Empty icon={Upload} title="No documents" message="Upload order documents, bills and approvals." /> : (
              <div className="file-grid">
                {o.attachments.map((f) => (
                  <div key={f.id} className="file-card">
                    <div className="file-thumb">
                      {f.mime_type?.includes('pdf') ? <FileText size={30} className="pdf-icon" /> :
                        <img src={`/api/attachments/${f.id}/preview?token=${encodeURIComponent(localStorage.getItem('sep_token') || '')}`} alt={f.original_name} loading="lazy" />}
                      <span className="cat-tag">{f.category}</span>
                    </div>
                    <div className="file-info"><strong title={f.original_name}>{f.original_name}</strong>
                      <small>{fileSize(f.size_bytes)} · {fmtDate(f.created_at?.slice(0, 10))}</small></div>
                    <div className="file-actions">
                      <button className="icon-btn" onClick={() => openAttachmentPreview(f.id).catch((e) => toast.error(e.message))}><Eye size={13} /></button>
                      <button className="icon-btn" onClick={() => downloadAttachment(f.id, f.original_name).catch((e) => toast.error(e.message))}><Download size={13} /></button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      <OrderForm open={editOpen} onClose={() => setEditOpen(false)} initial={o} divisions={divisions} clients={clients}
        onSaved={() => { setEditOpen(false); load() }} />
      <AssignmentForm open={assignOpen} onClose={() => setAssignOpen(false)} initial={{ order_id: o.id, division_id: o.division_id, supply_id: o.supply_id, substation_id: o.substation_id, site_location: o.work_location }}
        orders={orders} divisions={divisions} labourers={labourers}
        onSaved={(saved) => { setAssignOpen(false); toast.success(`${saved.assignment_code} added to order`); load() }} />
    </>
  )
}

function CalendarCheckIcon(props) {
  return <ClipboardList {...props} />
}

function receiptTone(status) {
  return statusTone(status)
}

function RecordReceiptPanel({
  order, editingReceipt, receiptDate, receiptNumber, remarks, qty, busy, error,
  onDate, onNumber, onRemarks, onQty, onCancel, onSave,
}) {
  const rows = (order.order_materials || []).filter((r) => (r.kind || '') === 'material_description')
  const money = (v) => (v == null || v === '' ? '—' : inr(v))
  const rate = (v) => (v == null || v === '' ? '—' : inr2(v))
  const ownQty = (mid) => (editingReceipt?.lines || [])
    .filter((l) => l.order_material_id === mid)
    .reduce((s, l) => s + (Number(l.quantity) || 0), 0)
  const lines = rows.map((r) => {
    const receiveNow = Number(String(qty[r.id] ?? '').replace(/,/g, ''))
    const receive = Number.isNaN(receiveNow) ? 0 : receiveNow
    const remaining = remainingFromApproved(r, editingReceipt ? ownQty(r.id) : 0)
    return { ...r, receive, remaining, remainingAfter: Math.round((remaining - receive) * 10000) / 10000 }
  })
  const receiveTotal = lines.reduce((s, r) => s + (r.receive > 0 ? r.receive : 0), 0)
  const amountTotal = lines.reduce((s, r) => s + (r.receive > 0 ? r.receive * (materialRate(r) || 0) : 0), 0)
  return (
    <Card className="no-print" style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>{editingReceipt ? `Edit ${editingReceipt.receipt_number || 'Receipt'}` : 'Record Material Receipt'}</h3>
        <Badge tone="neutral">{rows.length} line{rows.length === 1 ? '' : 's'}</Badge>
      </div>
      <div className="card-body" style={{ paddingBottom: 12 }}>
        <p className="muted small" style={{ marginBottom: 10 }}>
          {editingReceipt
            ? 'Update Receive Now against Description of Material. Remaining excludes this receipt so you can change quantities without exceeding the order.'
            : 'Enter Receive Now against Description of Material. Remaining = Approved Quantity minus previously received. Save only if at least one quantity is greater than 0.'}
        </p>
        {error && <div className="alert alert-danger mb-16">{error}</div>}
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <Field label="Receipt date" required>
            <input type="date" className="input" value={receiptDate} onChange={(e) => onDate(e.target.value)} />
          </Field>
          <Field label="SIN / Reference" hint="Auto-generated if left as suggested">
            <input className="input" value={receiptNumber} onChange={(e) => onNumber(e.target.value)} placeholder="SIN-0001" />
          </Field>
          <Field label="Remarks" className="span-2">
            <input className="input" value={remarks} onChange={(e) => onRemarks(e.target.value)} placeholder="Optional note" />
          </Field>
        </div>
        {rows.length === 0 ? (
          <Empty icon={Package} title="No description of material"
            message="Save Description of Material rows on this work order before recording a receipt." />
        ) : (
          <div className="table-wrap extract-table">
            <table className="data">
               <thead><tr>
                 <th>Sl No</th><th>Material Code</th><th>Description</th><th>Unit</th>
                 <th className="num">Rate</th><th className="num">Ordered</th>
                 <th className="num">Approved Qty</th>
                 <th className="num">Received</th><th className="num">Remaining</th>
                 <th className="num">Receive Now</th><th className="num">Remaining After</th>
                 <th>Status</th>
               </tr></thead>
               <tbody>
                 {lines.map((m, i) => (
                   <tr key={m.id || `rec-${i}`}>
                     <td>{m.serial_no || i + 1}</td>
                     <td className="mono">{m.material_code || '—'}</td>
                     <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.material_description || m.description || '—'}</td>
                     <td>{m.unit || '—'}</td>
                     <td className="num">{rate(materialRate(m))}</td>
                     <td className="num">{m.quantity ?? m.total_quantity ?? '—'}</td>
                     <td className="num">{m.approved_quantity == null || m.approved_quantity === '' ? '—' : m.approved_quantity}</td>
                     <td className="num">{m.received_quantity ?? 0}</td>
                     <td className="num">{m.remaining}</td>
                     <td className="num">
                       <input
                         className="input"
                         style={{ width: 90, textAlign: 'right' }}
                         value={qty[m.id] ?? ''}
                         onChange={(e) => onQty(m.id, e.target.value)}
                         inputMode="decimal"
                         placeholder="0"
                         max={m.remaining}
                       />
                     </td>
                     <td className="num">{m.remainingAfter}</td>
                     <td><Badge tone={receiptTone(m.receipt_status)} dot>{m.receipt_status || 'Not Received'}</Badge></td>
                   </tr>
                 ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex-between" style={{ marginTop: 12, gap: 12, flexWrap: 'wrap' }}>
          <div className="small muted">Receive now {receiveTotal} · Value {money(amountTotal)}</div>
          <div className="page-actions">
            <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={busy}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={onSave} disabled={busy || !rows.length}>
              {busy ? <Spinner size={15} /> : null} {editingReceipt ? 'Save Changes' : 'Save Receipt'}
            </button>
          </div>
        </div>
      </div>
    </Card>
  )
}

function MaterialReceiptHistory({ orderId, receipts, totalQty, totalAmount, onSaved, onDelete }) {
  const toast = useToast()
  const [editing, setEditing] = useState(false)
  const [grid, setGrid] = useState(emptySheet('receipt'))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const qty = (v) => (v == null || v === '' ? '—' : v)
  const money = (v) => (v == null || v === '' ? '—' : inr(v))
  const rate = (v) => (v == null || v === '' ? '—' : inr2(v))
  const lines = receiptLineRows(receipts)
  const preview = applyLineCalcs(grid)
  const startEdit = () => {
    setGrid(applyLineCalcs(gridFromMappedRows(lines, 'receipt')))
    setError('')
    setEditing(true)
  }
  const save = async () => {
    if (busy) return
    const rows = numericRowsFromGrid(applyLineCalcs(grid), 'material_description').map((r) => ({
      ...r,
      receipt_date: displayToIso(r.receipt_date),
      remarks: r.note_remarks || r.remarks,
    }))
    const badQty = rows.find((r) => r.quantity == null || Number.isNaN(r.quantity) || r.quantity <= 0)
    if (badQty) { setError('Received quantity must be a number greater than 0'); return }
    const badRate = rows.find((r) => r.unit_rate == null || Number.isNaN(r.unit_rate) || r.unit_rate < 0)
    if (badRate) { setError('Rate must be a valid non-negative number'); return }
    const badDate = rows.find((r) => r.receipt_date && !/^\d{4}-\d{2}-\d{2}$/.test(r.receipt_date))
    if (badDate) { setError('Receipt date must be dd-mm-yyyy'); return }
    setBusy(true); setError('')
    try {
      await api.put(`/orders/${orderId}/receipts`, { rows })
      toast.success('Receipt table saved')
      setEditing(false)
      onSaved?.()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <EditableSheetCard
      title="Material Receipt History"
      count={`${receipts.length} note${receipts.length === 1 ? '' : 's'}`}
      emptyTitle="No material receipts"
      emptyMessage="Click Record Receipt to save a Store Issue Note against Description of Material."
      hint="Edit this table like Excel. Amount is Received Qty x Rate. Recorded By is kept. Dates use dd-mm-yyyy."
      editing={editing}
      busy={busy}
      error={error}
      grid={preview}
      onGrid={(next) => setGrid(applyLineCalcs(next))}
      onEdit={startEdit}
      onCancel={() => { setEditing(false); setError('') }}
      onSave={save}
      readOnlyCols={[7, 8]}
      footer={receipts.length > 0 && !editing ? (
        <div className="card-body" style={{ paddingTop: 10, paddingBottom: 12 }}>
          <div className="flex-between small">
            <span className="muted">Total received quantity {totalQty}</span>
            <strong>Total received value {inr(totalAmount)}</strong>
          </div>
        </div>
      ) : null}
    >
      {receipts.length === 0 ? (
        <Empty icon={ClipboardList} title="No material receipts"
          message="Click Record Receipt to save a Store Issue Note against Description of Material." />
      ) : (
        <div className="table-wrap extract-table">
          <table className="data">
            <thead><tr>
              <th>SIN / Ref</th><th>Date</th><th>Material Code</th><th>Description</th>
              <th>Unit</th><th className="num">Rate</th><th className="num">Received Qty</th>
              <th className="num">Amount</th><th>Recorded By</th><th>Remarks</th><th></th>
            </tr></thead>
            <tbody>
              {lines.map((m, i) => {
                const first = i === 0 || lines[i - 1].receipt_id !== m.receipt_id
                return (
                <tr key={m.id || `rline-${i}`}>
                  <td className="mono">{m.receipt_number || '—'}</td>
                  <td className="nowrap">{fmtDate(displayToIso(m.receipt_date) || m.receipt_date)}</td>
                  <td className="mono">{m.material_code || '—'}</td>
                  <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.description || '—'}</td>
                  <td>{m.unit || '—'}</td>
                  <td className="num">{rate(m.unit_rate)}</td>
                  <td className="num">{qty(m.quantity)}</td>
                  <td className="num"><strong>{money(m.total_amount)}</strong></td>
                  <td>{m.recorded_by || '—'}</td>
                  <td>{m.note_remarks || m.remarks || '—'}</td>
                  <td>
                    {first ? (
                      <div className="cell-actions">
                        <button type="button" className="icon-btn" title="Remove receipt" onClick={() => onDelete({ id: m.receipt_id })}>
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ) : null}
                  </td>
                </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </EditableSheetCard>
  )
}

function parseSheetNum(v) {
  if (v == null || v === '') return null
  const n = Number(String(v).replace(/,/g, ''))
  return Number.isNaN(n) ? null : n
}

function approvedQty(row) {
  const n = parseSheetNum(row?.approved_quantity)
  return n == null ? 0 : n
}

function remainingFromApproved(row, extraReceived = 0) {
  const received = (parseSheetNum(row?.received_quantity) || 0) - extraReceived
  return Math.round((approvedQty(row) - received) * 10000) / 10000
}

function materialRate(row) {
  const rate = parseSheetNum(row?.unit_rate)
  if (rate != null) return rate
  const qty = parseSheetNum(row?.quantity ?? row?.total_quantity)
  const amount = parseSheetNum(row?.total_amount ?? row?.basic_amount ?? row?.calculated_total)
  if (qty && qty > 0 && amount != null) return Math.round((amount / qty) * 100) / 100
  return null
}

function rowAmount(row) {
  const qty = parseSheetNum(row?.quantity)
  const rate = materialRate(row)
  if (qty != null && rate != null) return Math.round(qty * rate * 100) / 100
  return parseSheetNum(row?.total_amount)
}

function rowsAmountTotal(rows) {
  return Math.round((rows || []).reduce((s, r) => s + (rowAmount(r) || 0), 0) * 100) / 100
}

function AmountTotalFooter({ rows, colSpan, extraCols = 0, sundryPercent, onSundryPercentChange, sundryReadOnly = true, sundryError }) {
  const total = rowsAmountTotal(rows)
  if (sundryPercent == null && !onSundryPercentChange) {
    return (
      <tfoot>
        <tr>
          <td colSpan={colSpan}><strong>Total Amount (₹)</strong></td>
          <td className="num"><strong>{inr2(total)}</strong></td>
          {Array.from({ length: extraCols }, (_, i) => <td key={i} />)}
        </tr>
      </tfoot>
    )
  }
  return (
    <tfoot>
      <tr>
        <td colSpan={colSpan + 1 + extraCols}>
          <SundryChargesFooter
            totalAmount={total}
            percent={sundryPercent}
            onPercentChange={onSundryPercentChange}
            readOnly={sundryReadOnly}
            error={sundryError}
          />
        </td>
      </tr>
    </tfoot>
  )
}

function isoToDisplay(iso) {
  if (!iso) return ''
  const text = String(iso)
  if (/^\d{2}[-/]\d{2}[-/]\d{4}$/.test(text)) return text.replace(/\//g, '-')
  const shown = fmtDate(text.slice(0, 10))
  return shown === '—' ? text : shown
}

function displayToIso(value) {
  const v = String(value || '').trim()
  if (!v) return ''
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return v
  const m = v.match(/^(\d{2})[-/](\d{2})[-/](\d{4})$/)
  if (m) return `${m[3]}-${m[2]}-${m[1]}`
  return v
}

function gridFieldIndex(grid, field) {
  const mapping = grid?.mapping || {}
  const key = Object.keys(mapping).find((k) => mapping[k] === field)
  return key == null ? -1 : Number(key)
}

function applyLineCalcs(grid) {
  const qtyIdx = gridFieldIndex(grid, 'quantity')
  const rateIdx = gridFieldIndex(grid, 'unit_rate')
  const amtIdx = gridFieldIndex(grid, 'total_amount')
  const approvedIdx = gridFieldIndex(grid, 'approved_quantity')
  const receivedIdx = gridFieldIndex(grid, 'received_quantity')
  const remainingIdx = gridFieldIndex(grid, 'remaining_quantity')
  const headers = grid?.headers || []
  const rows = (grid.rows || []).map((row) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const qty = qtyIdx >= 0 ? parseSheetNum(next[qtyIdx]) : null
    const rate = rateIdx >= 0 ? parseSheetNum(next[rateIdx]) : null
    if (amtIdx >= 0 && qty != null && rate != null) next[amtIdx] = (Math.round(qty * rate * 100) / 100).toFixed(2)
    if (remainingIdx >= 0) {
      const approved = approvedIdx >= 0 ? (parseSheetNum(next[approvedIdx]) ?? 0) : 0
      const received = receivedIdx >= 0 ? (parseSheetNum(next[receivedIdx]) || 0) : 0
      next[remainingIdx] = Math.round((approved - received) * 10000) / 10000
    }
    return next
  })
  return { ...grid, rows }
}

function receiptLineRows(receipts) {
  return (receipts || []).flatMap((r) => (r.lines || []).map((line) => ({
    ...line,
    receipt_id: r.id,
    receipt_number: r.receipt_number,
    receipt_date: isoToDisplay(r.receipt_date),
    recorded_by: r.recorded_by,
    note_remarks: r.remarks,
  })))
}

function EditableSheetCard({
  title, count, emptyIcon: Icon, emptyTitle, emptyMessage, hint,
  editing, busy, error, grid, onGrid, onEdit, onCancel, onSave,
  readOnlyCols, cellErrors, children, footer, hideAdd,
  showSundry = false, sundryPercent = 0, onSundryPercentChange, sundryReadOnly = false, sundryError,
}) {
  return (
    <Card style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>{title}</h3>
        <div className="page-actions">
          <Badge tone="neutral">{count}</Badge>
          {editing ? (
            <>
              <button type="button" className="btn btn-ghost btn-sm no-print" onClick={onCancel} disabled={busy}>Cancel</button>
              <button type="button" className="btn btn-primary btn-sm no-print" onClick={onSave} disabled={busy}>
                {busy ? <Spinner size={14} /> : null} Save Changes
              </button>
            </>
          ) : (
            <button type="button" className="btn btn-ghost btn-sm no-print" onClick={onEdit}>
              <Pencil size={14} /> Edit Table
            </button>
          )}
        </div>
      </div>
      {error && <div className="alert alert-danger" style={{ margin: '8px 16px 0' }}>{error}</div>}
      {editing ? (
        <div className="card-body" style={{ paddingTop: 8, paddingBottom: 12 }}>
          {hint && <p className="muted small" style={{ marginBottom: 10 }}>{hint}</p>}
          <SheetGrid
            grid={grid}
            onChange={onGrid}
            emptyTitle={emptyTitle}
            emptyMessage={emptyMessage}
            readOnlyCols={readOnlyCols}
            cellErrors={cellErrors}
            hideAdd={hideAdd}
            showSundry={showSundry}
            sundryPercent={sundryPercent}
            onSundryPercentChange={onSundryPercentChange}
            sundryReadOnly={sundryReadOnly}
            sundryError={sundryError}
          />
        </div>
      ) : children}
      {!editing && footer}
    </Card>
  )
}

function normalizeReturnDesc(value) {
  return String(value || '').replace(/\s+/g, ' ').trim().toLowerCase()
}

function matchReturnSource(code, desc, orderMaterials = []) {
  const mats = (orderMaterials || []).filter((r) => (r.kind || '') === 'material_description')
  const key = String(code || '').replace(/\s+/g, '').toUpperCase()
  if (key) {
    const hits = mats.filter((r) => String(r.material_code || '').replace(/\s+/g, '').toUpperCase() === key)
    if (hits.length) return hits[0]
  }
  const needle = normalizeReturnDesc(desc)
  if (!needle) return null
  const named = mats.filter((r) => normalizeReturnDesc(r.material_description || r.description) === needle)
  return named[0] || null
}

function applyReturnCalcs(grid, orderMaterials = []) {
  const mapping = grid?.mapping || {}
  const idx = (field) => {
    const key = Object.keys(mapping).find((k) => mapping[k] === field)
    return key == null ? -1 : Number(key)
  }
  const qtyIdx = idx('quantity')
  const rateIdx = idx('unit_rate')
  const amtIdx = idx('total_amount')
  const codeIdx = idx('material_code')
  const descIdx = idx('material_description') >= 0 ? idx('material_description') : idx('description')
  const unitIdx = idx('unit')
  const totIdx = idx('total_quantity')
  const headers = grid?.headers || []
  const metas = [...(grid.rowMeta || [])]
  const rows = (grid.rows || []).map((row, rowIdx) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const code = codeIdx >= 0 ? next[codeIdx] : ''
    const desc = descIdx >= 0 ? next[descIdx] : ''
    const src = matchReturnSource(code, desc, orderMaterials)
    const meta = { ...(metas[rowIdx] || {}) }
    if (src) {
      meta.order_material_id = src.id
      if (rateIdx >= 0 && !String(next[rateIdx] || '').trim()) {
        const srcRate = materialRate(src)
        if (srcRate != null) next[rateIdx] = String(srcRate)
      }
      if (unitIdx >= 0 && !String(next[unitIdx] || '').trim() && src.unit) next[unitIdx] = src.unit
      if (descIdx >= 0 && !String(next[descIdx] || '').trim()) next[descIdx] = src.material_description || src.description || ''
      if (totIdx >= 0 && !String(next[totIdx] || '').trim() && src.total_quantity != null) next[totIdx] = String(src.total_quantity)
      const eligible = Math.round(Math.max(0, (Number(src.received_quantity) || 0) - (Number(src.returned_quantity) || 0)) * 10000) / 10000
      const qtyNow = qtyIdx >= 0 ? parseSheetNum(next[qtyIdx]) : null
      if (qtyIdx >= 0 && qtyNow != null && qtyNow > eligible) next[qtyIdx] = eligible > 0 ? String(eligible) : ''
    } else if (meta.order_material_id) {
      delete meta.order_material_id
    }
    metas[rowIdx] = meta
    let qty = qtyIdx >= 0 ? parseSheetNum(next[qtyIdx]) : null
    let rate = rateIdx >= 0 ? parseSheetNum(next[rateIdx]) : null
    const amount = amtIdx >= 0 ? parseSheetNum(next[amtIdx]) : null
    if (rate == null && qty && qty > 0 && amount != null) {
      rate = Math.round((amount / qty) * 100) / 100
      if (rateIdx >= 0) next[rateIdx] = String(rate)
    }
    if (amtIdx >= 0 && qty != null && rate != null) next[amtIdx] = (Math.round(qty * rate * 100) / 100).toFixed(2)
    return next
  })
  while (metas.length < rows.length) metas.push({})
  return { ...grid, rows, rowMeta: metas.slice(0, rows.length) }
}

function ReturnMaterialPanel({
  order, editing, grid, returnDate, returnNumber, busy, error, onDate, onNumber, onGrid, onCancel, onSave,
}) {
  const preview = applyReturnCalcs(grid, order.order_materials || [])
  const lines = rowsFromGrid(preview, 'material_description')
  const qtyTotal = lines.reduce((s, r) => s + (parseSheetNum(r.quantity) || 0), 0)
  const amtTotal = lines.reduce((s, r) => s + (parseSheetNum(r.total_amount) || 0), 0)
  return (
    <Card className="no-print" style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>{editing ? 'Edit Return' : 'Return Material'}</h3>
        <Badge tone="neutral">{lines.length} row{lines.length === 1 ? '' : 's'}</Badge>
      </div>
      <div className="card-body" style={{ paddingBottom: 12 }}>
        <p className="muted small" style={{ marginBottom: 10 }}>
          Paste rows from Excel into the grid, or click Add Other Material for items not on the original order. Quantity for original-order materials cannot exceed received minus already returned. Amount is Returned Quantity x Rate.
        </p>
        {error && <div className="alert alert-danger mb-16">{error}</div>}
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <Field label="Return date" required>
            <input type="date" className="input" value={returnDate} onChange={(e) => onDate(e.target.value)} />
          </Field>
          <Field label="SRN / Reference" hint="Auto-generated if left as suggested">
            <input className="input" value={returnNumber} onChange={(e) => onNumber(e.target.value)} placeholder="SRN-0001" />
          </Field>
        </div>
        <SheetGrid
          grid={preview}
          onChange={(next) => onGrid(applyReturnCalcs(next, order.order_materials || []))}
          emptyTitle="Return Material"
          emptyMessage="Paste Description of Material rows from Excel, or add other material, then click Save Return."
        />
        <div className="flex-between" style={{ marginTop: 12, gap: 12, flexWrap: 'wrap' }}>
          <div className="small muted">Returned qty {qtyTotal} · Value {inr(amtTotal)}</div>
          <div className="page-actions">
            <button type="button" className="btn btn-ghost" onClick={() => {
              const headers = preview.headers || []
              const pad = (row) => headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
              onGrid(applyReturnCalcs({
                ...preview,
                rows: [...(preview.rows || []).map(pad), headers.map(() => '')],
                rowMeta: [...(preview.rowMeta || []), {}],
              }, order.order_materials || []))
            }} disabled={busy}>
              <Plus size={14} /> Add Other Material
            </button>
            <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={busy}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={onSave} disabled={busy}>
              {busy ? <Spinner size={15} /> : null} {editing ? 'Save Changes' : 'Save Return'}
            </button>
          </div>
        </div>
      </div>
    </Card>
  )
}

function ReturnedMaterialTable({ orderId, orderMaterials, rows, totalQty, totalAmount, onSaved, onDelete }) {
  const toast = useToast()
  const [editing, setEditing] = useState(false)
  const [grid, setGrid] = useState(emptySheet('return'))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const qty = (v) => (v == null || v === '' ? '—' : v)
  const money = (v) => (v == null || v === '' ? '—' : inr(v))
  const rate = (v) => (v == null || v === '' ? '—' : inr2(v))
  const mapped = (rows || []).map((r) => ({ ...r, return_date: isoToDisplay(r.return_date) }))
  const preview = applyReturnCalcs(grid, orderMaterials)
  const startEdit = () => {
    setGrid(applyReturnCalcs(gridFromMappedRows(mapped, 'return'), orderMaterials))
    setError('')
    setEditing(true)
  }
  const save = async () => {
    if (busy) return
    const next = applyReturnCalcs(grid, orderMaterials)
    const payload = numericRowsFromGrid(next, 'material_description').map((r) => {
      const qty = r.quantity
      const amount = r.total_amount
      let rate = r.unit_rate
      if ((rate == null || Number.isNaN(rate)) && qty && amount != null) rate = Math.round((amount / qty) * 100) / 100
      return {
        ...r,
        unit_rate: rate,
        description: r.description || r.material_description,
        return_date: displayToIso(r.return_date),
      }
    }).filter((r) => r.quantity != null && !Number.isNaN(r.quantity) && r.quantity > 0)
    if (!payload.length) { setError('Enter at least one return row with quantity'); return }
    const badRate = payload.find((r) => r.unit_rate == null || Number.isNaN(r.unit_rate) || r.unit_rate < 0)
    if (badRate) { setError('Rate must be a valid non-negative number'); return }
    const badDate = payload.find((r) => r.return_date && !/^\d{4}-\d{2}-\d{2}$/.test(r.return_date))
    if (badDate) { setError('Return date must be dd-mm-yyyy'); return }
    setBusy(true); setError('')
    try {
      await api.put(`/orders/${orderId}/returns`, { rows: payload })
      toast.success('Return table saved')
      setEditing(false)
      onSaved?.()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <EditableSheetCard
      title="Returned Material"
      count={`${rows.length} row${rows.length === 1 ? '' : 's'}`}
      emptyTitle="No returned material"
      emptyMessage="Click Return Material to record materials returned from this work order."
      hint="Edit this table like Excel. Amount is Returned Quantity x Rate. Recorded By is kept. Dates use dd-mm-yyyy."
      editing={editing}
      busy={busy}
      error={error}
      grid={preview}
      onGrid={(next) => setGrid(applyReturnCalcs(next, orderMaterials))}
      onEdit={startEdit}
      onCancel={() => { setEditing(false); setError('') }}
      onSave={save}
      readOnlyCols={[9, 10]}
      footer={rows.length > 0 && !editing ? (
        <div className="card-body" style={{ paddingTop: 10, paddingBottom: 12 }}>
          <div className="flex-between small">
            <span className="muted">Total returned quantity {totalQty}</span>
            <strong>Total returned value {inr(totalAmount)}</strong>
          </div>
        </div>
      ) : null}
    >
      {rows.length === 0 ? (
        <Empty icon={Undo2} title="No returned material"
          message="Click Return Material to record materials returned from this work order." />
      ) : (
        <div className="table-wrap extract-table">
          <table className="data">
            <thead><tr>
              <th>Sl No</th><th>SRN / Ref</th><th>Return Date</th><th>Material Code</th><th>Description</th>
              <th>Unit</th><th className="num">Rate</th><th className="num">Returned Quantity</th>
              <th className="num">Total Quantity</th><th className="num">Amount</th>
              <th>Recorded By</th><th>Return Note</th><th></th>
            </tr></thead>
            <tbody>
              {rows.map((m, i) => (
                <tr key={m.id || `ret-${i}`}>
                  <td>{m.serial_no || i + 1}</td>
                  <td className="mono">{m.return_number || '—'}</td>
                  <td className="nowrap">{fmtDate(m.return_date)}</td>
                  <td className="mono">{m.material_code || '—'}</td>
                  <td style={{ maxWidth: 280, whiteSpace: 'normal' }}>
                    <div>{m.description || '—'}</div>
                    {(m.not_on_original_order || m.order_material_id == null) ? (
                      <Badge tone="warn">Not Part of Original Order</Badge>
                    ) : null}
                  </td>
                  <td>{m.unit || '—'}</td>
                  <td className="num">{rate(m.unit_rate)}</td>
                  <td className="num">{qty(m.quantity)}</td>
                  <td className="num">{qty(m.total_quantity)}</td>
                  <td className="num"><strong>{money(m.total_amount)}</strong></td>
                  <td>{m.recorded_by || '—'}</td>
                  <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.remarks || '—'}</td>
                  <td>
                    <div className="cell-actions">
                      <button type="button" className="icon-btn" title="Remove return" onClick={() => onDelete(m)}>
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </EditableSheetCard>
  )
}

function OrderMaterialsView({ order, orderId, rows, onSaved }) {
  const toast = useToast()
  const service = rows.filter((r) => (r.kind || 'material_service') !== 'material_description')
  const desc = rows.filter((r) => r.kind === 'material_description')
  const fallback = !desc.length && !rows.some((r) => r.kind === 'material_description')
  const serviceRows = fallback ? rows : service
  const descRows = fallback
    ? rows.filter((r) => r.material_description).map((r) => ({
      ...r, id: `${r.id}-desc`,
    }))
    : desc
  const qty = (v) => (v == null || v === '' ? '—' : v)
  const money = (v) => (v == null || v === '' ? '—' : inr2(v))
  const [svcEdit, setSvcEdit] = useState(false)
  const [descEdit, setDescEdit] = useState(false)
  const [svcGrid, setSvcGrid] = useState(emptySheet('service_order'))
  const [descGrid, setDescGrid] = useState(emptySheet('description_order'))
  const [svcBusy, setSvcBusy] = useState(false)
  const [descBusy, setDescBusy] = useState(false)
  const [svcError, setSvcError] = useState('')
  const [descError, setDescError] = useState('')
  const [sundryPercent, setSundryPercent] = useState(order?.sundry_charges_percent ?? 0)

  useEffect(() => {
    setSundryPercent(order?.sundry_charges_percent ?? 0)
  }, [order?.sundry_charges_percent, order?.id])

  const saveKind = async (kind, grid, setBusy, setError, setEditing) => {
    const payload = numericRowsFromGrid(applyLineCalcs(grid), kind)
    const badQty = payload.find((r) => r.quantity != null && (Number.isNaN(r.quantity) || r.quantity < 0))
    if (badQty) { setError('Quantity must be a valid non-negative number'); return }
    const badRate = payload.find((r) => r.unit_rate != null && (Number.isNaN(r.unit_rate) || r.unit_rate < 0))
    if (badRate) { setError('Rate must be a valid non-negative number'); return }
    const badApproved = payload.find((r) => r.approved_quantity != null && (Number.isNaN(r.approved_quantity) || r.approved_quantity < 0))
    if (badApproved) { setError('Approved quantity must be a valid non-negative number'); return }
    if (kind === 'material_description' && parseSundryPercent(sundryPercent) == null) {
      setError('Sundry charges cannot be negative'); return
    }
    setBusy(true); setError('')
    try {
      const body = kind === 'material_description'
        ? { description_materials: payload, sundry_charges_percent: parseSundryPercent(sundryPercent) ?? 0 }
        : { service_materials: payload }
      await api.put(`/orders/${orderId}`, body)
      toast.success(kind === 'material_description' ? 'Description of Material saved' : 'Material / Service saved')
      setEditing(false)
      onSaved?.()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginBottom: 16 }}>
      <EditableSheetCard
        title="Material / Service Details"
        count={`${serviceRows.length} row${serviceRows.length === 1 ? '' : 's'}`}
        emptyTitle="No material / service rows"
        emptyMessage="Rows pasted or uploaded in Create Work Order appear here."
        hint="Edit this table like Excel. Amount is Qnty x Rate. Save keeps existing line IDs."
        editing={svcEdit}
        busy={svcBusy}
        error={svcError}
        grid={applyLineCalcs(svcGrid)}
        onGrid={(next) => setSvcGrid(applyLineCalcs(next))}
        onEdit={() => {
          setSvcGrid(applyLineCalcs(gridFromMappedRows(serviceRows, 'service_order')))
          setSvcError('')
          setSvcEdit(true)
        }}
        onCancel={() => { setSvcEdit(false); setSvcError('') }}
        onSave={() => saveKind('material_service', svcGrid, setSvcBusy, setSvcError, setSvcEdit)}
        readOnlyCols={[5]}
      >
        {serviceRows.length === 0 ? (
          <Empty icon={Package} title="No material / service rows"
            message="Rows pasted or uploaded in Create Work Order appear here." />
        ) : (
          <div className="table-wrap extract-table">
            <table className="data">
              <thead><tr>
                <th>GL Code</th><th>Description</th>
                <th>UoM</th><th className="num">Rate</th><th className="num">Qnty</th>
                <th className="num">Amount</th>
              </tr></thead>
              <tbody>
                {serviceRows.map((m, i) => (
                  <tr key={m.id || `svc-${i}`}>
                    <td className="mono">{m.material_code || '—'}</td>
                    <td style={{ maxWidth: 320, whiteSpace: 'normal' }}>{m.description || '—'}</td>
                    <td>{m.unit || '—'}</td>
                    <td className="num">{money(materialRate(m))}</td>
                    <td className="num">{qty(m.quantity)}</td>
                    <td className="num"><strong>{money(rowAmount(m))}</strong></td>
                  </tr>
                ))}
              </tbody>
              <AmountTotalFooter rows={serviceRows} colSpan={5} />
            </table>
          </div>
        )}
      </EditableSheetCard>
      <EditableSheetCard
        title="Description of Material"
        count={`${descRows.length} row${descRows.length === 1 ? '' : 's'}`}
        emptyTitle="No description rows"
        emptyMessage="Rows pasted or uploaded in Create Work Order appear here."
        hint="Edit this table like Excel. Amount is Quantity x Rate. Remaining is Approved Quantity minus Received. Paste an Approved Quantity column onto matching rows. Req No, Project Id, Order No, Network No, PO No and Reservation No are editable per row. Received, Remaining, Returned and Status stay calculated."
        editing={descEdit}
        busy={descBusy}
        error={descError}
        grid={applyLineCalcs(descGrid)}
        onGrid={(next) => setDescGrid(applyLineCalcs(next))}
        onEdit={() => {
          setDescGrid(applyLineCalcs(gridFromMappedRows(descRows.filter((r) => !String(r.id).includes('-desc')), 'description_order')))
          setDescError('')
          setDescEdit(true)
        }}
        onCancel={() => { setDescEdit(false); setDescError('') }}
        onSave={() => saveKind('material_description', descGrid, setDescBusy, setDescError, setDescEdit)}
        readOnlyCols={[5, 13, 14, 15, 16, 17]}
        showSundry
        sundryPercent={sundryPercent}
        onSundryPercentChange={setSundryPercent}
        sundryError={descError && descError.toLowerCase().includes('sundry') ? descError : ''}
      >
        {descRows.length === 0 ? (
          <>
            <Empty icon={Package} title="No description rows"
              message="Rows pasted or uploaded in Create Work Order appear here." />
            <div className="sundry-charges-panel">
              <SundryChargesFooter totalAmount={0} percent={sundryPercent} readOnly />
            </div>
          </>
        ) : (
          <>
            <div className="table-wrap extract-table">
              <table className="data">
                <thead><tr>
                  <th>Material Code</th><th>Description</th>
                  <th>Unit</th><th className="num">Rate</th><th className="num">Quantity</th>
                   <th className="num">Amount</th>
                   <th>Req No</th><th>Project Id</th><th>Order No</th>
                   <th>Network No</th><th>PO No</th><th>Reservation No</th>
                   <th className="num">Approved Quantity</th>
                   <th className="num">Received</th><th className="num">Remaining</th>
                  <th className="num">Returned</th><th className="num">Net</th><th>Status</th>
                </tr></thead>
                <tbody>
                  {descRows.map((m, i) => (
                    <tr key={m.id || `desc-${i}`}>
                      <td className="mono">{m.material_code || '—'}</td>
                      <td style={{ maxWidth: 320, whiteSpace: 'normal' }}>{m.material_description || m.description || '—'}</td>
                      <td>{m.unit || '—'}</td>
                      <td className="num">{money(materialRate(m))}</td>
                      <td className="num">{qty(m.quantity)}</td>
                       <td className="num"><strong>{money(rowAmount(m))}</strong></td>
                       <td className="mono">{m.req_no || '—'}</td>
                       <td className="mono">{m.project_id || '—'}</td>
                       <td className="mono">{m.order_no || '—'}</td>
                       <td className="mono">{m.network_number || '—'}</td>
                       <td className="mono">{m.po_number || '—'}</td>
                       <td className="mono">{m.reservation_number || '—'}</td>
                       <td className="num">{qty(m.approved_quantity)}</td>
                       <td className="num">{qty(m.received_quantity)}</td>
                      <td className="num">{qty(m.remaining_quantity)}</td>
                      <td className="num">{qty(m.returned_quantity)}</td>
                      <td className="num">{qty(m.net_retained_quantity)}</td>
                      <td><Badge tone={statusTone(m.receipt_status || 'Not Received')} dot>{m.receipt_status || 'Not Received'}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="sundry-charges-panel">
              <SundryChargesFooter
                totalAmount={rowsAmountTotal(descRows)}
                percent={sundryPercent}
                readOnly
              />
            </div>
          </>
        )}
      </EditableSheetCard>
    </div>
  )
}
