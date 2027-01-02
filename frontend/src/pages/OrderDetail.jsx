import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Pencil, Plus, Printer, Download, Eye, Trash2, ClipboardList,
  IndianRupee, Wallet, TrendingUp, CalendarDays, MapPin, Package, FileText,
  Receipt, Upload, CheckCircle2, AlertTriangle, Undo2, FileSpreadsheet, ChevronDown,
} from 'lucide-react'
import {
  api, downloadAttachment, openAttachmentPreview, openOrderPdf, downloadOrderPdf,
  downloadWorkOrderReport, openReturnSlipPdf,
} from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, Empty, Progress, Tabs, Spinner, Field } from '../components/ui'
import { OrderForm } from './Orders'
import AssignmentForm from '../components/AssignmentForm'
import FileUpload from '../components/FileUpload'
import PersonAvatar from '../components/PersonAvatar'
import { useSettings } from '../settings'
import { inr, inr2, fmtDate, todayISO, statusTone, isOverdue, fileSize, siteLabel } from '../utils'
import { previewExtractJob, emptySheet, SheetGrid, rowsFromGrid, gridFromMappedRows, numericRowsFromGrid, SundryChargesFooter, parseSundryPercent, applyAmountCalcs, orderValueCalcs, gridAmountTotal, assetIdsFromCell, assetIdsIssue, requiredAssetCount } from './OrderExtract'
import { useAuth } from '../auth'
import DateInput from '../components/DateInput'

const RETURN_CATEGORY_OPTIONS = ['Scrap', 'Damaged Material', 'Recovered Material', 'Unused Material', 'Other']
const RETURN_CONDITION_OPTIONS = ['Good', 'Usable', 'Damaged', 'Scrap', 'Not Specified']
const roundQty = (value) => {
  const n = Number(value)
  return Number.isNaN(n) ? 0 : Math.round(n * 10000) / 10000
}
const newScrapRow = (date, overrides = {}) => ({
  return_category: 'Scrap',
  material_code: '',
  description: '',
  quantity: '',
  unit: '',
  material_condition: 'Not Specified',
  return_date: date || '',
  remarks: '',
  ...overrides,
})

function HeroMenu({ label, icon: Icon, items }) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    const onDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false)
    }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className="hero-menu-wrap" ref={wrapRef}>
      <button type="button" className={`btn btn-ghost ${open ? 'is-open' : ''}`}
        aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <Icon size={15} /> {label} <ChevronDown size={13} />
      </button>
      {open && (
        <div className="hero-menu" role="menu">
          {(items || []).map((item) => {
            const ItemIcon = item.icon
            return (
              <button key={item.key} type="button" role="menuitem" className="hero-menu-item"
                disabled={item.disabled}
                onClick={() => { setOpen(false); item.onSelect?.() }}>
                {ItemIcon ? <ItemIcon size={15} /> : null}
                <span>{item.label}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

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
  const [tab, setTab] = useState(() => {
    const requested = new URLSearchParams(window.location.search).get('tab')
    const allowed = ['overview', 'materials', 'description', 'receipts', 'assignments', 'expenses', 'files']
    return allowed.includes(requested) ? requested : 'overview'
  })
  const [pdfBusy, setPdfBusy] = useState(false)
  const [returnOpen, setReturnOpen] = useState(false)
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

  const openReturnPanel = (row = null) => {
    setReturnError('')
    setEditingReturn(row)
    setReturnDate(row?.return_date || todayISO())
    setReturnNumber(row?.return_number || o.next_return_number || '')
    setReturnOpen(true)
    setReceiptOpen(false)
    setEditingReceipt(null)
  }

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

      <div className="detail-hero od-hero">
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
          <button className="btn btn-primary" onClick={() => setAssignOpen(true)}><Plus size={15} /> Add assignment</button>
          <button className="btn btn-ghost" onClick={() => setEditOpen(true)}><Pencil size={15} /> Edit order</button>
          <HeroMenu label="Export / Print" icon={FileSpreadsheet} items={[
            {
              key: 'export',
              icon: FileSpreadsheet,
              label: exportBusy ? 'Exporting...' : 'Export work order report',
              disabled: exportBusy,
              onSelect: async () => {
                if (exportBusy) return
                setExportBusy(true)
                try {
                  await downloadWorkOrderReport(o.id, o.order_number)
                  toast.success('Work order report downloaded')
                } catch (e) { toast.error(e.message || 'Unable to export work order report') }
                finally { setExportBusy(false) }
              },
            },
            { key: 'print', icon: Printer, label: 'Print / Save as PDF', onSelect: () => window.print() },
          ]} />
          <HeroMenu label="Material Actions" icon={ClipboardList} items={[
            {
              key: 'receipt',
              icon: ClipboardList,
              label: editingReceipt ? 'Edit receipt' : 'Record receipt',
              onSelect: () => {
                setReceiptError('')
                setEditingReceipt(null)
                setReceiptDate(todayISO())
                setReceiptNumber(o.next_receipt_number || '')
                setReceiptRemarks('')
                setReceiptQty({})
                setReceiptOpen(true)
                setReturnOpen(false)
                setEditingReturn(null)
                setTab('receipts')
              },
            },
            {
              key: 'return',
              icon: Plus,
              label: 'Return material',
              onSelect: () => {
                openReturnPanel()
                setTab('receipts')
              },
            },
          ]} />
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
          editing={editingReturn}
          returnDate={returnDate}
          returnNumber={returnNumber}
          busy={returnBusy}
          error={returnError}
          onDate={setReturnDate}
          onNumber={setReturnNumber}
          onCancel={() => {
            setReturnOpen(false)
            setEditingReturn(null)
            setReturnError('')
          }}
          onSave={async (payload) => {
            if (returnLock.current || returnBusy) return
            returnLock.current = true
            setReturnBusy(true); setReturnError('')
            try {
              if (editingReturn) {
                const row = payload.rows[0]
                const saved = await api.put(`/orders/${o.id}/returns/${editingReturn.id}`, {
                  ...row,
                  return_date: payload.return_date || row.return_date || editingReturn.return_date || todayISO(),
                  return_number: payload.return_number || editingReturn.return_number,
                })
                toast.success(`${saved.return_number || editingReturn.return_number || 'Return'} updated`)
              } else {
                const saved = await api.post(`/orders/${o.id}/returns`, {
                  return_date: payload.return_date || todayISO(),
                  return_number: payload.return_number,
                  rows: payload.rows,
                })
                const count = saved.count || payload.rows.length
                const savedNumber = saved.rows?.[0]?.return_number || payload.return_number
                toast.success(`${savedNumber || 'Return'} · ${count} row${count === 1 ? '' : 's'} saved`)
              }
              setReturnOpen(false)
              setEditingReturn(null)
              setReturnError('')
              load()
            } catch (e) { setReturnError(e.message) } finally {
              returnLock.current = false
              setReturnBusy(false)
            }
          }}
        />
      )}

      <div className="stats-grid od-kpi-strip">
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

      <Card className="od-tabs-card">
        <Tabs active={tab} onChange={setTab} tabs={[
          { key: 'overview', label: 'Overview' },
          { key: 'materials', label: 'Material / Service', count: (o.order_materials || []).filter((r) => (r.kind || 'material_service') !== 'material_description').length },
          { key: 'description', label: 'Description of Material', count: (o.order_materials || []).filter((r) => (r.kind || '') === 'material_description').length },
          { key: 'receipts', label: 'Receipts & Returns', count: (o.material_receipts || []).length + (o.material_returns || []).length },
          { key: 'assignments', label: 'Assignments', count: o.assignments.length },
          { key: 'expenses', label: 'Expenses', count: o.expenses.length },
          { key: 'files', label: 'Documents', count: o.attachments.length },
        ]} />

        {tab === 'overview' && (
      <div className="grid-1-2 od-overview" style={{ marginBottom: 16 }}>
        <Card className="od-info-card">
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
              {o.tax_amount > 0 && <div className="kv"><span className="kv-label">GST @ {o.gst_rate ?? 18}% on Labour</span><span className="kv-value money">{inr2(o.tax_amount)}</span></div>}
              {(o.supervision_charges_percent || 0) > 0 && <div className="kv"><span className="kv-label">Supervision Charges</span><span className="kv-value">{o.supervision_charges_percent}%</span></div>}
              {(o.cess_percent || 0) > 0 && <div className="kv"><span className="kv-label">Cess</span><span className="kv-value">{o.cess_percent}%</span></div>}
              <div className="kv"><span className="kv-label">Scheme value</span><span className="kv-value money">{inr(o.scheme_value)}</span></div>
              {o.contractor_name && <div className="kv"><span className="kv-label">Contractor</span><span className="kv-value">{o.contractor_name}</span></div>}
              {o.plant && <div className="kv"><span className="kv-label">Plant</span><span className="kv-value">{o.plant}</span></div>}
              {o.store_name && <div className="kv"><span className="kv-label">Store</span><span className="kv-value">{o.store_name}</span></div>}
              {o.req_no && <div className="kv"><span className="kv-label">Req No</span><span className="kv-value">{o.req_no}</span></div>}
              {o.po_number && <div className="kv"><span className="kv-label">PO number</span><span className="kv-value">{o.po_number}{o.po_date ? ` · ${fmtDate(o.po_date)}` : ''}</span></div>}
              {o.memo_number && <div className="kv"><span className="kv-label">Memo number</span><span className="kv-value">{o.memo_number}{o.memo_date ? ` · ${fmtDate(o.memo_date)}` : ''}</span></div>}
              {o.wbs_number && <div className="kv"><span className="kv-label">E Office Number</span><span className="kv-value">{o.wbs_number}</span></div>}
              {(o.asset_id || (o.material_asset_ids || []).length > 0) && (
                <div className="kv"><span className="kv-label">Asset ID</span><span className="kv-value">{(o.asset_id || (o.material_asset_ids || []).join(', '))}</span></div>
              )}
              {(o.loi_number || o.invoice_loi_number) && (
                <div className="kv"><span className="kv-label">L.O.I. No</span><span className="kv-value">{o.loi_number || o.invoice_loi_number}{(o.loi_date || o.invoice_loi_date) ? ` · ${fmtDate(o.loi_date || o.invoice_loi_date)}` : ''}</span></div>
              )}
              {(o.note_sheet_no || o.note_sheet_date) && (
                <div className="kv"><span className="kv-label">Note Sheet No &amp; Date</span><span className="kv-value">{o.note_sheet_no || ''}{o.note_sheet_no && o.note_sheet_date ? ' · ' : ''}{o.note_sheet_date ? fmtDate(o.note_sheet_date) : ''}</span></div>
              )}
              {o.bill_sent_company_memo && <div className="kv"><span className="kv-label">Bill Sent Co. Memo</span><span className="kv-value">{o.bill_sent_company_memo}</span></div>}
              {o.bill_sent_memo_no && <div className="kv"><span className="kv-label">Bill Sent &amp; Memo No</span><span className="kv-value">{o.bill_sent_memo_no}</span></div>}
              {o.division_memo_no && <div className="kv"><span className="kv-label">Division Memo No</span><span className="kv-value">{o.division_memo_no}</span></div>}
              {o.mb_no && <div className="kv"><span className="kv-label">M.B. No.</span><span className="kv-value">{o.mb_no}</span></div>}
              {o.br_no && <div className="kv"><span className="kv-label">BR No.</span><span className="kv-value">{o.br_no}</span></div>}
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
          <Card className="od-scheme-calc-card">
            <div className="card-head"><h3>Scheme cost calculation</h3></div>
            <div className="card-body" style={{ paddingTop: 12 }}>
              {(() => {
                const c = o.scheme_calc || {}
                return (
                  <div className="scheme-calc">
                    <div className="form-grid cols-2">
                      <div className="reg-edit-static">
                        <span>Material Cost (₹)</span>
                        <strong>{inr2(c.material_cost)}</strong>
                        <em className="reg-edit-preview">Description of Material total including {c.sundry_charges_percent || 0}% sundry charges ({inr2(c.sundry_charges_amount)})</em>
                      </div>
                      <div className="reg-edit-static">
                        <span>Labour Cost (₹)</span>
                        <strong>{inr2(c.material_service_total)}</strong>
                        <em className="reg-edit-preview">Sum of Material / Service Details amounts</em>
                      </div>
                      <div className="reg-edit-static">
                        <span>Supervision Charges @ {c.supervision_charges_percent || 0}%</span>
                        <strong>{inr2(c.supervision_charges_amount)}</strong>
                        <em className="reg-edit-preview">On Material + Labour</em>
                      </div>
                      <div className="reg-edit-static">
                        <span>Cess @ {c.cess_percent || 0}%</span>
                        <strong>{inr2(c.cess_amount)}</strong>
                        <em className="reg-edit-preview">On Material + Labour + Supervision</em>
                      </div>
                      <div className="reg-edit-static">
                        <span>GST @ {c.gst_rate_percent ?? 18}% on Labour (₹)</span>
                        <strong>{inr2(c.tax_amount)}</strong>
                        <em className="reg-edit-preview">On Labour Cost</em>
                      </div>
                      <div className="reg-edit-static">
                        <span>Total Scheme Value (₹)</span>
                        <strong>{inr2(c.scheme_value ?? o.scheme_value)}</strong>
                        <em className="reg-edit-preview">Material + Labour + Supervision + Cess + GST</em>
                      </div>
                    </div>
                  </div>
                )
              })()}
            </div>
          </Card>

          <Card>
            <div className="card-head"><h3>Cost breakdown</h3></div>
            <div className="card-body" style={{ paddingTop: 10 }}>
              <div className="info-list">
                <div className="info-row"><span>Labour value</span><span>{inr(o.labour_value)}</span></div>
                <div className="info-row"><span>Scheme value</span><span>{inr(o.scheme_value)}</span></div>
                <div className="info-row"><span>Estimated cost (all assignments)</span><span>{inr(o.estimated_cost)}</span></div>
                <div className="info-row"><span>Estimated material</span><span>{inr(o.material_estimated)}</span></div>
                <div className="info-row"><span>Actual material used</span><span>{inr(o.material_actual)}</span></div>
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
        )}

        {tab === 'materials' && (
          <div className="od-tab-section">
            <OrderMaterialsView order={o} orderId={o.id} rows={o.order_materials || []} onSaved={load} onReturn={() => openReturnPanel()} section="service" />
          </div>
        )}

        {tab === 'description' && (
          <div className="od-tab-section">
            <OrderMaterialsView order={o} orderId={o.id} rows={o.order_materials || []} onSaved={load} onReturn={() => openReturnPanel()} section="description" />
          </div>
        )}

        {tab === 'receipts' && (
          <div className="od-tab-section">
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
              rows={o.material_returns || []}
              totalQty={o.material_return_qty || 0}
              onEdit={(row) => openReturnPanel(row)}
              onDelete={async (row) => {
                try {
                  await api.del(`/orders/${o.id}/returns/${row.id}`)
                  toast.success('Return row removed')
                  load()
                } catch (e) { toast.error(e.message) }
              }}
            />
          </div>
        )}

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
            ? 'Update Issue Qty against Description of Material. Remaining excludes this issue so you can change quantities without exceeding the order.'
            : 'Enter Issue Qty against Description of Material. Remaining = Approved Quantity minus previously issued. Save only if at least one quantity is greater than 0.'}
        </p>
        {error && <div className="alert alert-danger mb-16">{error}</div>}
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <Field label="Receipt date" required>
            <DateInput className="input" value={receiptDate} onChange={(_v) => onDate(_v)} />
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
                 <th className="num">Issue Qty</th><th className="num">Remaining</th>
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
    if (badQty) { setError('Issue quantity must be a number greater than 0'); return }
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
      hint="Edit this table like Excel. Amount is Issue Qty x Rate. Recorded By is kept. Dates use dd-mm-yyyy."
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
            <span className="muted">Total issue quantity {totalQty}</span>
            <strong>Total issue value {inr(totalAmount)}</strong>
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
              <th>Unit</th><th className="num">Rate</th><th className="num">Issue Qty</th>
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

function receivePending(row) {
  const approved = parseSheetNum(row?.approved_quantity)
  if (approved == null) return null
  const issued = parseSheetNum(row?.received_quantity) || 0
  const diff = Math.round((approved - issued) * 1000) / 1000
  return Object.is(diff, -0) ? 0 : diff
}

function pendingToneClass(value) {
  if (value == null) return ''
  if (value === 0) return 'receive-pending-zero'
  return value > 0 ? 'receive-pending-positive' : 'receive-pending-negative'
}

function formatPending(value) {
  if (value == null) return '—'
  if (value === 0) return '0'
  return String(value)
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
  const kind = grid?.headers?.includes('Material Code') ? 'material_description' : 'material_service'
  const applied = applyAmountCalcs(grid, { kind })
  const approvedIdx = gridFieldIndex(grid, 'approved_quantity')
  const consumptionIdx = gridFieldIndex(grid, 'consumption')
  const netQtyIdx = gridFieldIndex(grid, 'net_quantity')
  const receivedIdx = gridFieldIndex(grid, 'received_quantity')
  const pendingIdx = gridFieldIndex(grid, 'receive_pending')
  const returnedIdx = gridFieldIndex(grid, 'returned_quantity')
  const availableIdx = gridFieldIndex(grid, 'available_return_quantity')
  const qtyIdx = gridFieldIndex(grid, 'quantity')
  const headers = grid?.headers || []
  const rows = (applied.rows || []).map((row) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const consumption = consumptionIdx >= 0 ? (parseSheetNum(next[consumptionIdx]) ?? 0) : 0
    if (availableIdx >= 0) {
      const received = receivedIdx >= 0 ? (parseSheetNum(next[receivedIdx]) || 0) : 0
      const returned = returnedIdx >= 0 ? (parseSheetNum(next[returnedIdx]) || 0) : 0
      next[availableIdx] = Math.max(0, Math.round((received - consumption - returned) * 10000) / 10000)
    }
    if (netQtyIdx >= 0) {
      let approved = approvedIdx >= 0 ? parseSheetNum(next[approvedIdx]) : null
      if (approved == null && qtyIdx >= 0) approved = parseSheetNum(next[qtyIdx])
      if (approved != null) next[netQtyIdx] = Math.round((approved - consumption) * 10000) / 10000
    }
    if (pendingIdx >= 0) {
      const approved = approvedIdx >= 0 ? parseSheetNum(next[approvedIdx]) : null
      if (approved == null) {
        next[pendingIdx] = ''
      } else {
        const issued = receivedIdx >= 0 ? (parseSheetNum(next[receivedIdx]) || 0) : 0
        const pending = Math.round((approved - issued) * 1000) / 1000
        next[pendingIdx] = Object.is(pending, -0) || pending === 0 ? '0' : String(pending)
      }
    }
    return next
  })
  return { ...applied, rows }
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
  readOnlyCols, cellErrors, children, footer, hideAdd, headerAction,
  showSundry = false, sundryPercent = 0, onSundryPercentChange, sundryReadOnly = false, sundryError,
  onCellInvalid,
}) {
  return (
    <Card style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>{title}</h3>
        <div className="page-actions">
          <Badge tone="neutral">{count}</Badge>
          {headerAction}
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
            onCellInvalid={onCellInvalid}
          />
        </div>
      ) : children}
      {!editing && footer}
    </Card>
  )
}

function ReturnMaterialPanel({
  order, editing, returnDate, returnNumber, busy, error, onDate, onNumber, onCancel, onSave,
}) {
  const editingId = editing?.id ?? null
  const editingType = editing?.return_type || null
  const editingMaterialId = editing?.order_material_id ?? null
  const isScrapEditing = !!editing && (editingType === 'scrap' || editingMaterialId == null)
  const [mode, setMode] = useState(editing ? (isScrapEditing ? 'scrap' : 'original') : 'original')
  const [originalQty, setOriginalQty] = useState(() => {
    const init = {}
    if (editing && editingMaterialId != null) init[editingMaterialId] = String(editing.quantity ?? '')
    return init
  })
  const [originalRemarks, setOriginalRemarks] = useState(() => (editing && editingMaterialId != null ? (editing.remarks || '') : ''))
  const [scrapRows, setScrapRows] = useState(() => (
    isScrapEditing
      ? [newScrapRow(editing.return_date || returnDate, {
          return_category: editing.return_category || 'Scrap',
          material_code: editing.material_code || '',
          description: editing.description || '',
          quantity: editing.quantity == null ? '' : String(editing.quantity),
          unit: editing.unit || '',
          material_condition: editing.material_condition || 'Not Specified',
          return_date: editing.return_date || returnDate || '',
          remarks: editing.remarks || '',
        })]
      : [newScrapRow(returnDate)]
  ))
  const [localError, setLocalError] = useState('')

  useEffect(() => {
    if (!editing) {
      setMode('original')
      setOriginalQty({})
      setOriginalRemarks('')
      setScrapRows([newScrapRow(returnDate)])
      setLocalError('')
      return
    }
    const scrap = editingType === 'scrap' || editingMaterialId == null
    setMode(scrap ? 'scrap' : 'original')
    setOriginalQty(editingMaterialId != null ? { [editingMaterialId]: String(editing.quantity ?? '') } : {})
    setOriginalRemarks(editingMaterialId != null ? (editing.remarks || '') : '')
    setScrapRows(scrap ? [newScrapRow(editing.return_date || returnDate, {
      return_category: editing.return_category || 'Scrap',
      material_code: editing.material_code || '',
      description: editing.description || '',
      quantity: editing.quantity == null ? '' : String(editing.quantity),
      unit: editing.unit || '',
      material_condition: editing.material_condition || 'Not Specified',
      return_date: editing.return_date || returnDate || '',
      remarks: editing.remarks || '',
    })] : [newScrapRow(returnDate)])
    setLocalError('')
  }, [editingId, editingType, editingMaterialId, returnDate])

  const descMaterials = (order.order_materials || []).filter((r) => (r.kind || '') === 'material_description')
  const visibleMaterials = editing && !isScrapEditing
    ? descMaterials.filter((r) => r.id === editingMaterialId)
    : descMaterials
  const categories = order.material_return_categories?.length ? order.material_return_categories : RETURN_CATEGORY_OPTIONS
  const conditions = order.material_return_conditions?.length ? order.material_return_conditions : RETURN_CONDITION_OPTIONS

  const consumptionFor = (m) => {
    const rows = order.order_materials || []
    const matched = m?.id != null ? rows.find((r) => r.id === m.id) : null
    const source = matched || m
    return roundQty(Number(source?.consumption) || 0)
  }

  const alreadyReturnedFor = (m) => {
    let returned = Number(m.returned_quantity) || 0
    if (editing && editingMaterialId === m.id) {
      returned = Math.max(0, returned - (Number(editing.quantity) || 0))
    }
    return roundQty(returned)
  }

  const consumptionExceedsReceived = (m) => consumptionFor(m) - (Number(m.received_quantity) || 0) > 0.0001

  const availableFromRow = (m) => {
    const received = Number(m.received_quantity) || 0
    const consumed = consumptionFor(m)
    const returned = alreadyReturnedFor(m)
    return roundQty(Math.max(0, received - consumed - returned))
  }

  const availableFor = (m) => {
    if (!editing && m.available_return_quantity != null) {
      const received = Number(m.received_quantity) || 0
      const consumed = consumptionFor(m)
      const returned = alreadyReturnedFor(m)
      const computed = roundQty(Math.max(0, received - consumed - returned))
      const backend = roundQty(Number(m.available_return_quantity))
      return Math.abs(backend - computed) <= 0.0001 ? backend : computed
    }
    return availableFromRow(m)
  }

  const consumptionWarnings = visibleMaterials.filter((m) => consumptionExceedsReceived(m))

  const updateScrap = (idx, patch) => {
    setScrapRows((rows) => rows.map((row, i) => (i === idx ? { ...row, ...patch } : row)))
  }
  const addScrap = () => setScrapRows((rows) => [...rows, newScrapRow(returnDate)])
  const removeScrap = (idx) => setScrapRows((rows) => (rows.length > 1 ? rows.filter((_, i) => i !== idx) : rows))

  const submit = () => {
    if (!returnDate) { setLocalError('Return date is required'); return }
    if (mode === 'original') {
      const rows = []
      for (const m of visibleMaterials) {
        const raw = originalQty[m.id]
        if (raw == null || String(raw).trim() === '') continue
        const label = m.material_code || m.material_description || m.description || 'material'
        if (consumptionExceedsReceived(m)) {
          setLocalError(`Consumption (${consumptionFor(m)}) exceeds received quantity (${roundQty(m.received_quantity)}) for ${label}. Consumed material cannot be returned`)
          return
        }
        const qty = Number(String(raw).replace(/,/g, ''))
        if (Number.isNaN(qty)) {
          setLocalError(`Enter a valid return quantity for ${label}`)
          return
        }
        if (qty < 0) {
          setLocalError(`Return quantity for ${label} cannot be negative`)
          return
        }
        if (qty === 0) {
          setLocalError(`Return quantity for ${label} must be greater than 0`)
          return
        }
        const available = availableFor(m)
        if (qty - available > 0.0001) {
          setLocalError(`Return quantity for ${label} cannot exceed available return quantity ${available}`)
          return
        }
        rows.push({
          ...(editing && editing.id ? { id: editing.id } : {}),
          return_type: 'original',
          order_material_id: m.id,
          material_code: m.material_code || '',
          description: m.material_description || m.description || '',
          unit: m.unit || '',
          quantity: qty,
          total_quantity: m.total_quantity,
          remarks: originalRemarks || '',
        })
      }
      if (!rows.length) { setLocalError('Enter a return quantity for at least one Description of Material row'); return }
      setLocalError('')
      onSave({ return_date: returnDate, return_number: returnNumber, rows })
      return
    }
    const rows = []
    for (let i = 0; i < scrapRows.length; i += 1) {
      const r = scrapRows[i]
      const desc = String(r.description || '').trim()
      const code = String(r.material_code || '').trim()
      const rawQty = String(r.quantity ?? '').trim()
      if (!desc && !code && !rawQty) continue
      if (!desc) { setLocalError(`Row ${i + 1}: description is required for other / scrap material`); return }
      const qty = Number(rawQty.replace(/,/g, ''))
      if (Number.isNaN(qty) || qty <= 0) { setLocalError(`Row ${i + 1}: quantity must be greater than 0`); return }
      rows.push({
        ...(editing && editing.id ? { id: editing.id } : {}),
        return_type: 'scrap',
        return_category: String(r.return_category || 'Scrap').trim() || 'Scrap',
        material_code: code,
        description: desc,
        quantity: qty,
        unit: String(r.unit || '').trim(),
        material_condition: String(r.material_condition || 'Not Specified').trim() || 'Not Specified',
        return_date: r.return_date || returnDate,
        remarks: String(r.remarks || '').trim(),
      })
    }
    if (!rows.length) { setLocalError('Add at least one other / scrap material row'); return }
    setLocalError('')
    onSave({ return_date: returnDate, return_number: returnNumber, rows })
  }

  const shownError = localError || error

  return (
    <Card className="no-print" style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>{editing ? 'Edit Material Return' : 'Return Material'}</h3>
        <Badge tone={mode === 'scrap' ? 'warn' : 'info'}>
          {mode === 'scrap' ? 'Other / Scrap Material' : 'Original Order Material'}
        </Badge>
      </div>
      <div className="card-body" style={{ paddingBottom: 12 }}>
        <p className="muted small" style={{ marginBottom: 10 }}>
          Return original order material against issue quantity minus consumption and previously returned quantity, or record other / scrap material without linking it to the original Description of Material.
        </p>
        {shownError && <div className="alert alert-danger mb-16">{shownError}</div>}
        <div className="form-grid" style={{ marginBottom: 12 }}>
          <Field label="Return date" required>
            <DateInput className="input" value={returnDate} onChange={(_v) => onDate(_v)} />
          </Field>
          <Field label="SRN / Reference" hint="Auto-generated if left as suggested">
            <input className="input" value={returnNumber} onChange={(e) => onNumber(e.target.value)} placeholder="SRN-0001" />
          </Field>
        </div>

        {!editing && (
          <div className="page-actions" style={{ marginBottom: 12 }}>
            <button type="button" className={`btn ${mode === 'original' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => { setMode('original'); setLocalError('') }} disabled={busy}>
              Original Order Material
            </button>
            <button type="button" className={`btn ${mode === 'scrap' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => { setMode('scrap'); setLocalError('') }} disabled={busy}>
              Other / Scrap Material
            </button>
          </div>
        )}

        {mode === 'original' ? (
          <>
            <p className="muted small" style={{ marginBottom: 8 }}>
              Available Return Quantity = Issue Qty − Consumption − Previously Returned Quantity. Consumed material cannot be returned. Original approved quantities are never changed.
            </p>
            {consumptionWarnings.length > 0 && (
              <div className="alert alert-warn" style={{ marginBottom: 12 }}>
                <AlertTriangle size={15} />
                <span>
                  {consumptionWarnings.map((m) => `${m.material_code || m.material_description || m.description || 'Material'}: consumption ${consumptionFor(m)} exceeds received quantity ${roundQty(m.received_quantity)}`).join('; ')}. Consumed material cannot be returned.
                </span>
              </div>
            )}
            {visibleMaterials.length === 0 ? (
              <Empty icon={Package} title="No Description of Material rows"
                message="Save Description of Material rows on this work order before returning original material." />
            ) : (
              <div className="table-wrap extract-table">
                <table className="data">
                  <thead><tr>
                    <th>Sl No</th><th>Material Code</th><th>Description</th><th>Unit</th>
                    <th className="num">Approved Qty</th><th className="num">Issue Qty</th>
                    <th className="num">Consumption</th>
                    <th className="num">Already Returned</th><th className="num">Available Return Qty</th>
                    <th className="num">Return Qty</th>
                  </tr></thead>
                  <tbody>
                    {visibleMaterials.map((m, i) => {
                      const available = availableFor(m)
                      const consumed = consumptionFor(m)
                      const received = roundQty(m.received_quantity)
                      const alreadyReturned = alreadyReturnedFor(m)
                      const blocked = consumptionExceedsReceived(m)
                      return (
                        <tr key={m.id || `ret-mat-${i}`}>
                          <td>{m.serial_no || i + 1}</td>
                          <td className="mono">{m.material_code || '—'}</td>
                          <td style={{ maxWidth: 280, whiteSpace: 'normal' }}>{m.material_description || m.description || '—'}</td>
                          <td>{m.unit || '—'}</td>
                          <td className="num">{m.approved_quantity == null || m.approved_quantity === '' ? '—' : m.approved_quantity}</td>
                          <td className="num">{received}</td>
                          <td className="num">{consumed}</td>
                          <td className="num">{alreadyReturned}</td>
                          <td className="num">{available}</td>
                          <td className="num">
                            <input
                              className="input"
                              style={{ width: 90, textAlign: 'right' }}
                              value={originalQty[m.id] ?? ''}
                              onChange={(e) => setOriginalQty((prev) => ({ ...prev, [m.id]: e.target.value }))}
                              inputMode="decimal"
                              placeholder="0"
                              disabled={busy || blocked}
                              title={blocked ? 'Consumption exceeds received quantity' : undefined}
                            />
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <div className="form-grid" style={{ marginTop: 12 }}>
              <Field label="Remarks" className="span-2">
                <input className="input" value={originalRemarks} onChange={(e) => setOriginalRemarks(e.target.value)} placeholder="Optional return note" />
              </Field>
            </div>
          </>
        ) : (
          <>
            <p className="muted small" style={{ marginBottom: 8 }}>
              Other / scrap materials are recorded as independent returns linked to this work order. They are not added to Description of Material and do not require an approved quantity.
            </p>
            <div className="table-wrap extract-table">
              <table className="data">
                <thead><tr>
                  <th>Material Category</th><th>Material Code</th><th>Description</th>
                  <th className="num">Quantity</th><th>Unit</th><th>Material Condition</th>
                  <th>Return Date</th><th>Remarks</th><th></th>
                </tr></thead>
                <tbody>
                  {scrapRows.map((r, i) => (
                    <tr key={`scrap-${i}`}>
                      <td>
                        <select className="input" value={r.return_category} onChange={(e) => updateScrap(i, { return_category: e.target.value })} disabled={busy}>
                          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                        </select>
                      </td>
                      <td>
                        <input className="input" value={r.material_code} onChange={(e) => updateScrap(i, { material_code: e.target.value })} placeholder="Optional" disabled={busy} />
                      </td>
                      <td style={{ minWidth: 180 }}>
                        <input className="input" value={r.description} onChange={(e) => updateScrap(i, { description: e.target.value })} placeholder="Material description" disabled={busy} />
                      </td>
                      <td className="num">
                        <input className="input" style={{ width: 80, textAlign: 'right' }} value={r.quantity} onChange={(e) => updateScrap(i, { quantity: e.target.value })} inputMode="decimal" placeholder="0" disabled={busy} />
                      </td>
                      <td>
                        <input className="input" style={{ width: 70 }} value={r.unit} onChange={(e) => updateScrap(i, { unit: e.target.value })} placeholder="Unit" disabled={busy} />
                      </td>
                      <td>
                        <select className="input" value={r.material_condition} onChange={(e) => updateScrap(i, { material_condition: e.target.value })} disabled={busy}>
                          {conditions.map((c) => <option key={c} value={c}>{c}</option>)}
                        </select>
                      </td>
                      <td>
                        <DateInput className="input" value={r.return_date || returnDate} onChange={(_v) => updateScrap(i, { return_date: _v })} disabled={busy} />
                      </td>
                      <td>
                        <input className="input" value={r.remarks} onChange={(e) => updateScrap(i, { remarks: e.target.value })} placeholder="Optional" disabled={busy} />
                      </td>
                      <td>
                        {!editing && (
                          <button type="button" className="icon-btn" title="Remove row" onClick={() => removeScrap(i)} disabled={busy || scrapRows.length <= 1}>
                            <Trash2 size={14} />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!editing && (
              <div style={{ marginTop: 10 }}>
                <button type="button" className="btn btn-ghost btn-sm" onClick={addScrap} disabled={busy}>
                  <Plus size={14} /> Add Material
                </button>
              </div>
            )}
          </>
        )}

        <div className="flex-between" style={{ marginTop: 12, gap: 12, flexWrap: 'wrap' }}>
          <div className="small muted">
            {mode === 'original' ? 'Original order material return' : `${scrapRows.length} other / scrap row${scrapRows.length === 1 ? '' : 's'}`}
          </div>
          <div className="page-actions">
            <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={busy}>Cancel</button>
            <button type="button" className="btn btn-primary" onClick={submit} disabled={busy}>
              {busy ? <Spinner size={15} /> : null} {editing ? 'Save Changes' : 'Save Return'}
            </button>
          </div>
        </div>
      </div>
    </Card>
  )
}

function ReturnedMaterialTable({ orderId, rows, totalQty, onEdit, onDelete }) {
  const toast = useToast()
  const qty = (v) => (v == null || v === '' ? '—' : v)
  const typeLabel = (r) => r.return_type_label || (r.return_type === 'scrap' ? 'Other / Scrap Material' : 'Original Order Material')
  const isScrap = (r) => (r.return_type || (r.order_material_id == null ? 'scrap' : 'original')) === 'scrap'
  return (
    <Card style={{ marginBottom: 16 }}>
      <div className="card-head">
        <h3>Material Return History</h3>
        <Badge tone="neutral">{rows.length} row{rows.length === 1 ? '' : 's'}</Badge>
      </div>
      {rows.length === 0 ? (
        <Empty icon={Undo2} title="No returned material"
          message="Click Return Material to record original order material or other / scrap material returned from this work order." />
      ) : (
        <>
          <div className="table-wrap extract-table">
            <table className="data">
              <thead><tr>
                <th>Sl No</th><th>SRN / Reference</th><th>Return Date</th><th>Material Code</th>
                <th>Description</th><th>Return Type</th><th>Category</th><th>Unit</th>
                <th className="num">Returned Quantity</th><th>Recorded By</th><th>Remarks</th>
                <th>View / Print</th><th></th>
              </tr></thead>
              <tbody>
                {rows.map((m, i) => (
                  <tr key={m.id || `ret-${i}`}>
                    <td>{i + 1}</td>
                    <td className="mono">{m.return_number || '—'}</td>
                    <td className="nowrap">{fmtDate(m.return_date)}</td>
                    <td className="mono">{m.material_code || '—'}</td>
                    <td style={{ maxWidth: 260, whiteSpace: 'normal' }}>
                      <div>{m.description || '—'}</div>
                      {m.material_condition && isScrap(m) ? <small className="muted">Condition: {m.material_condition}</small> : null}
                    </td>
                    <td><Badge tone={isScrap(m) ? 'warn' : 'info'}>{typeLabel(m)}</Badge></td>
                    <td>{isScrap(m) ? (m.return_category || 'Scrap') : '—'}</td>
                    <td>{m.unit || '—'}</td>
                    <td className="num">{qty(m.quantity)}</td>
                    <td>{m.recorded_by || '—'}</td>
                    <td style={{ maxWidth: 220, whiteSpace: 'normal' }}>{m.remarks || '—'}</td>
                    <td>
                      <button type="button" className="btn btn-ghost btn-sm" title="View / Print return slip PDF"
                        onClick={() => openReturnSlipPdf(orderId, m.id).catch((e) => toast.error(e.message))}>
                        <Printer size={14} /> View / Print
                      </button>
                    </td>
                    <td>
                      <div className="cell-actions">
                        <button type="button" className="icon-btn" title="Edit return" onClick={() => onEdit(m)}>
                          <Pencil size={14} />
                        </button>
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
          <div className="card-body" style={{ paddingTop: 10, paddingBottom: 12 }}>
            <div className="flex-between small">
              <span className="muted">Total returned quantity {totalQty}</span>
            </div>
          </div>
        </>
      )}
    </Card>
  )
}

function AssetIdsView({ material }) {
  const [expanded, setExpanded] = useState(false)
  const ids = assetIdsFromCell(material.asset_ids)
  const consumption = Number(material.consumption) || 0
  const required = requiredAssetCount(consumption)
  if (required <= 0) return <span className="muted small">—</span>
  if (!ids.length) return <span className="muted small">0 of {required} Asset ID{required === 1 ? '' : 's'} added</span>
  const shown = expanded ? ids : ids.slice(0, 2)
  const hidden = ids.length - shown.length
  return (
    <div className="asset-cell">
      <div className="asset-chips">
        {shown.map((id) => <span key={id} className="chip asset-chip" title={id}><span className="asset-chip-text">{id}</span></span>)}
        {hidden > 0 && (
          <button type="button" className="asset-more-btn" onClick={() => setExpanded(true)}>
            +{hidden} more
          </button>
        )}
        {expanded && ids.length > 2 && (
          <button type="button" className="asset-more-btn" onClick={() => setExpanded(false)}>Show less</button>
        )}
      </div>
      <small className={`asset-count${ids.length === required ? ' ok' : ''}`}>
        {ids.length} of {required} Asset ID{required === 1 ? '' : 's'} added
      </small>
    </div>
  )
}

function OrderMaterialsView({ order, orderId, rows, onSaved, onReturn, section = 'both' }) {
  const toast = useToast()
  const { user } = useAuth()
  const isAdmin = (user?.role || '').toLowerCase() === 'admin'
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
  const [supervisionPercent, setSupervisionPercent] = useState(order?.supervision_charges_percent ?? 0)
  const [cessPercent, setCessPercent] = useState(order?.cess_percent ?? 0)
  const [gstPercent, setGstPercent] = useState(order?.gst_rate ?? 18)

  useEffect(() => {
    setSundryPercent(order?.sundry_charges_percent ?? 0)
    setSupervisionPercent(order?.supervision_charges_percent ?? 0)
    setCessPercent(order?.cess_percent ?? 0)
    setGstPercent(order?.gst_rate ?? 18)
  }, [order?.sundry_charges_percent, order?.supervision_charges_percent, order?.cess_percent, order?.gst_rate, order?.id])

  const saveKind = async (kind, grid, setBusy, setError, setEditing) => {
    const payload = numericRowsFromGrid(applyLineCalcs(grid), kind)
    const badQty = payload.find((r) => r.quantity != null && (Number.isNaN(r.quantity) || r.quantity < 0))
    if (badQty) { setError('Quantity must be a valid non-negative number'); return }
    const badRate = payload.find((r) => r.unit_rate != null && (Number.isNaN(r.unit_rate) || r.unit_rate < 0))
    if (badRate) { setError('Rate must be a valid non-negative number'); return }
    const badApproved = payload.find((r) => r.approved_quantity != null && (Number.isNaN(r.approved_quantity) || r.approved_quantity < 0))
    if (badApproved) { setError('Approved quantity must be a valid non-negative number'); return }
    const badConsumption = payload.find((r) => r.consumption != null && (Number.isNaN(r.consumption) || r.consumption < 0))
    if (badConsumption) { setError('Consumption must be a valid non-negative number'); return }
    const badNet = payload.find((r) => {
      if (r.consumption == null) return false
      let approved = r.approved_quantity
      if (approved == null && kind !== 'material_description') approved = r.quantity
      if (approved == null) return r.consumption > 0
      return r.consumption - approved > 0.0001
    })
    if (badNet) { setError('Consumption cannot exceed the approved quantity'); return }
    if (kind === 'material_description') {
      let assetProblem = ''
      payload.some((r) => {
        const label = r.material_code || r.material_description || r.description || 'this material'
        const ids = assetIdsFromCell(r.asset_ids)
        const seen = new Set()
        for (const id of ids) {
          const key = id.toLowerCase()
          if (seen.has(key)) { assetProblem = `Duplicate Asset ID ${id} is not allowed for ${label}`; return true }
          seen.add(key)
        }
        const consumption = r.consumption == null || Number.isNaN(r.consumption) ? 0 : r.consumption
        assetProblem = assetIdsIssue(ids, consumption, label)
        return !!assetProblem
      })
      if (assetProblem) { setError(assetProblem); return }
    }
    if (kind === 'material_description' && parseSundryPercent(sundryPercent) == null) {
      setError('Sundry charges cannot be negative'); return
    }
    if (parseSundryPercent(supervisionPercent) == null) { setError('Supervision charges cannot be negative'); return }
    if (parseSundryPercent(cessPercent) == null) { setError('Cess cannot be negative'); return }
    if (kind !== 'material_description' && parseSundryPercent(gstPercent) == null) {
      setError('GST rate cannot be negative'); return
    }
    setBusy(true); setError('')
    try {
      const body = kind === 'material_description'
        ? {
          description_materials: payload,
          sundry_charges_percent: parseSundryPercent(sundryPercent) ?? 0,
          supervision_charges_percent: parseSundryPercent(supervisionPercent) ?? 0,
          cess_percent: parseSundryPercent(cessPercent) ?? 0,
        }
        : {
          service_materials: payload,
          gst_rate: parseSundryPercent(gstPercent) ?? 18,
          supervision_charges_percent: parseSundryPercent(supervisionPercent) ?? 0,
          cess_percent: parseSundryPercent(cessPercent) ?? 0,
        }
      await api.put(`/orders/${orderId}`, body)
      toast.success(kind === 'material_description' ? 'Description of Material saved' : 'Material / Service saved')
      setEditing(false)
      onSaved?.()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const percentEdit = svcEdit || descEdit
  const svcGridForCalc = svcEdit ? applyLineCalcs(svcGrid) : gridFromMappedRows(serviceRows, 'service')
  const descGridForCalc = descEdit ? applyLineCalcs(descGrid) : gridFromMappedRows(descRows, 'description')
  const valueCalcs = svcEdit || descEdit
    ? orderValueCalcs(svcGridForCalc, descGridForCalc, {
      sundryPercent,
      supervisionPercent,
      cessPercent,
      gstPercent,
    })
    : (() => {
      const c = order?.scheme_calc || {}
      return {
        labour_value: c.material_service_total ?? order?.labour_value ?? 0,
        tax_amount: c.tax_amount ?? order?.tax_amount ?? 0,
        supervision_amount: c.supervision_charges_amount ?? 0,
        cess_amount: c.cess_amount ?? 0,
        material_cost: c.material_cost ?? 0,
        scheme_value: c.scheme_value ?? order?.scheme_value ?? 0,
      }
    })()

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginBottom: 16 }}>
      {section !== 'description' && (
      <>
      <EditableSheetCard
        title="Material / Service Details"
        count={`${serviceRows.length} row${serviceRows.length === 1 ? '' : 's'}`}
        emptyTitle="No material / service rows"
        emptyMessage="Rows pasted or uploaded in Create Work Order appear here."
        hint="Edit this table like Excel. Amount is Qnty x Rate. Consumption is admin-only and cannot exceed the approved quantity. Net Quantity is calculated automatically. Save keeps existing line IDs."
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
        readOnlyCols={isAdmin ? [5, 7] : [5, 6, 7]}
      >
        {serviceRows.length === 0 ? (
          <Empty icon={Package} title="No material / service rows"
            message="Rows pasted or uploaded in Create Work Order appear here." />
        ) : (
          <div className="table-wrap extract-table">
            <table className="data">
              <thead><tr>
                <th>HSN/SAC</th><th>Description</th>
                <th>UoM</th><th className="num">Rate</th><th className="num">Qnty</th>
                <th className="num">Amount</th>
                <th className="num">Consumption</th><th className="num">Net Quantity</th>
              </tr></thead>
              <tbody>
                {serviceRows.map((m, i) => (
                  <tr key={m.id || `svc-${i}`}>
                    <td className="mono">{m.hsn_sac || (!m.material_code ? '—' : m.material_code)}</td>
                    <td style={{ maxWidth: 320, whiteSpace: 'normal' }}>{m.description || '—'}</td>
                    <td>{m.unit || '—'}</td>
                    <td className="num">{money(materialRate(m))}</td>
                    <td className="num">{qty(m.quantity)}</td>
                    <td className="num"><strong>{money(rowAmount(m))}</strong></td>
                    <td className="num">{qty(m.consumption)}</td>
                    <td className="num">{qty(m.net_quantity)}</td>
                  </tr>
                ))}
              </tbody>
              <AmountTotalFooter rows={serviceRows} colSpan={5} extraCols={2} />
            </table>
          </div>
        )}
      </EditableSheetCard>
      <Card className="od-scheme-calc-card labour-tax-calc">
        <div className="card-head">
          <h3>Labour Value &amp; Tax Calculation</h3>
          <span className="muted small">Calculated from Material / Service Details</span>
        </div>
        <div className="card-body" style={{ paddingTop: 12 }}>
          <div className="scheme-calc">
            <div className="form-grid cols-2">
              <div className="reg-edit-static">
                <span>Labour Value (₹)</span>
                <strong>{inr2(valueCalcs.labour_value)}</strong>
                <em className="reg-edit-preview">Sum of Material / Service Details amounts</em>
              </div>
              <div className="reg-edit-static">
                <span>GST @ {percentEdit ? (gstPercent === '' ? 0 : gstPercent) : (order?.gst_rate ?? 18)}% on Labour (₹)</span>
                {percentEdit ? (
                  <span className="sundry-charges-pct">
                    <input type="number" min="0" step="0.01" className="input input-sm" aria-label="GST rate percent"
                      value={gstPercent} onChange={(e) => setGstPercent(e.target.value)} />
                    <span>%</span>
                    <strong>{inr2(valueCalcs.tax_amount)}</strong>
                  </span>
                ) : (
                  <strong>{inr2(valueCalcs.tax_amount)}</strong>
                )}
                <em className="reg-edit-preview">On Labour Value</em>
              </div>
              <div className="reg-edit-static">
                <span>Supervision @ {percentEdit ? (supervisionPercent === '' ? 0 : supervisionPercent) : (order?.supervision_charges_percent ?? 0)}% (₹)</span>
                {percentEdit ? (
                  <span className="sundry-charges-pct">
                    <input type="number" min="0" step="0.01" className="input input-sm" aria-label="Supervision percent"
                      value={supervisionPercent} onChange={(e) => setSupervisionPercent(e.target.value)} />
                    <span>%</span>
                    <strong>{inr2(valueCalcs.supervision_amount)}</strong>
                  </span>
                ) : (
                  <strong>{inr2(valueCalcs.supervision_amount)}</strong>
                )}
                <em className="reg-edit-preview">On Material + Labour</em>
              </div>
              <div className="reg-edit-static">
                <span>Cess @ {percentEdit ? (cessPercent === '' ? 0 : cessPercent) : (order?.cess_percent ?? 0)}% (₹)</span>
                {percentEdit ? (
                  <span className="sundry-charges-pct">
                    <input type="number" min="0" step="0.01" className="input input-sm" aria-label="Cess percent"
                      value={cessPercent} onChange={(e) => setCessPercent(e.target.value)} />
                    <span>%</span>
                    <strong>{inr2(valueCalcs.cess_amount)}</strong>
                  </span>
                ) : (
                  <strong>{inr2(valueCalcs.cess_amount)}</strong>
                )}
                <em className="reg-edit-preview">On Material + Labour + Supervision</em>
              </div>
              <div className="reg-edit-static">
                <span>Material Cost (₹)</span>
                <strong>{inr2(valueCalcs.material_cost)}</strong>
                <em className="reg-edit-preview">Description of Material incl. {(descEdit ? sundryPercent : order?.sundry_charges_percent) ?? 0}% sundry charges</em>
              </div>
              <div className="reg-edit-static">
                <span>Total Scheme Value (₹)</span>
                <strong>{inr2(valueCalcs.scheme_value)}</strong>
                <em className="reg-edit-preview">Material + Labour + Supervision + Cess + GST</em>
              </div>
            </div>
          </div>
        </div>
      </Card>
      </>
      )}
      {section !== 'service' && (
      <EditableSheetCard
        title="Description of Material"
        count={`${descRows.length} row${descRows.length === 1 ? '' : 's'}`}
        headerAction={descEdit ? null : (
          <button type="button" className="btn btn-primary btn-sm no-print" onClick={onReturn}>
            <Plus size={14} /> Return Material
          </button>
        )}
        emptyTitle="No description rows"
        emptyMessage="Rows pasted or uploaded in Create Work Order appear here."
        hint="Edit this table like Excel. Amount is Quantity x Rate. Consumption is admin-only and cannot exceed the approved quantity. Asset IDs appear when Consumption is above zero: add up to one Asset ID per consumed unit; they are optional and can be filled in later, but excess IDs must be removed before saving if consumption is reduced. Available Return Qty is Issue Qty minus Consumption minus Returned Quantity and is calculated automatically. Paste an Approved Quantity column onto matching rows. Req No, Project Id, Order No, Network No, PO No and Reservation No are editable per row. Issue Qty, Returned, Available Return Qty and Status stay calculated."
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
        readOnlyCols={isAdmin ? [5, 14, 17, 18, 19] : [5, 13, 14, 15, 16, 17, 18, 19]}
        onCellInvalid={(msg) => setDescError(msg || '')}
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
              <SundryChargesFooter totalAmount={0} percent={sundryPercent} readOnly={!descEdit}
                onPercentChange={descEdit ? setSundryPercent : undefined} />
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
                   <th className="num">Issue Qty</th>
                   <th className="num">PENDING TO RECEIVE</th>
                   <th className="num">Consumption</th>
                   <th>Asset IDs</th>
                   <th className="num">Returned</th>
                   <th className="num">Available Return Qty</th>
                   <th>Status</th>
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
                       <td className={`num ${pendingToneClass(receivePending(m))}`}>{formatPending(receivePending(m))}</td>
                       <td className="num">{qty(m.consumption)}</td>
                       <td className="asset-view-cell"><AssetIdsView material={m} /></td>
                       <td className="num">{qty(m.returned_quantity)}</td>
                       <td className="num">{qty(m.available_return_quantity)}</td>
                      <td><Badge tone={statusTone(m.receipt_status || 'Not Received')} dot>{m.receipt_status || 'Not Received'}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="sundry-charges-panel">
              <SundryChargesFooter
                totalAmount={descEdit ? gridAmountTotal(applyLineCalcs(descGrid)) : rowsAmountTotal(descRows)}
                percent={sundryPercent}
                onPercentChange={descEdit ? setSundryPercent : undefined}
                readOnly={!descEdit}
              />
            </div>
          </>
        )}
      </EditableSheetCard>
      )}
    </div>
  )
}
