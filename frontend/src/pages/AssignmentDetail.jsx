import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams, Link } from 'react-router-dom'
import {
  ArrowLeft, Pencil, Plus, Trash2, Printer, MapPin, CalendarDays, User,
  ClipboardList, Package, Receipt, Users, AlertTriangle, CheckCircle2, Upload,
  Eye, Download, FileText, Image as ImageIcon, Wallet, TrendingUp, X, FileSpreadsheet,
  Banknote,
} from 'lucide-react'
import { api, downloadAttachment, openAttachmentPreview } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, Modal, Field, Spinner, Empty, ConfirmDialog, Tabs,
} from '../components/ui'
import AssignmentForm from '../components/AssignmentForm'
import AssignmentSheet from '../components/AssignmentSheet'
import { PaymentModal } from './Assignments'
import FileUpload from '../components/FileUpload'
import PersonAvatar from '../components/PersonAvatar'
import {
  inr, inr2, fmtDate, fmtDateTime, statusTone, isOverdue, fileSize, siteLabel, assignmentType, todayISO,
} from '../utils'
import { consolidateLots, findLot, lotValue, matchingLots, remainingOnLot, sourceDisplayName, sourceTone } from '../inventory'
import DateInput from '../components/DateInput'

const blankMaterial = {
  name: '', material_code: '', category: 'Electrical', specification: '', qty_required: '', unit: 'piece',
  estimated_unit_price: '', qty_used: '', actual_unit_price: '', supplier_name: '',
  status: 'Required', remarks: '', stock_item_id: '', source_type: '', source_id: '',
}

const blankExpense = {
  expense_date: new Date().toISOString().slice(0, 10), category: 'Material', description: '',
  estimated_amount: '', actual_amount: '', paid_amount: '', payment_method: 'Cash', notes: '',
}

export default function AssignmentDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [a, setA] = useState(null)
  const [loading, setLoading] = useState(true)
  const [meta, setMeta] = useState(null)
  const [orders, setOrders] = useState([])
  const [divisions, setDivisions] = useState([])
  const [labourers, setLabourers] = useState([])
  const [lots, setLots] = useState([])
  const [tab, setTab] = useState('materials')
  const [editOpen, setEditOpen] = useState(false)
  const [matOpen, setMatOpen] = useState(false)
  const [editMat, setEditMat] = useState(null)
  const [expOpen, setExpOpen] = useState(false)
  const [editExp, setEditExp] = useState(null)
  const [delMat, setDelMat] = useState(null)
  const [delExp, setDelExp] = useState(null)
  const [delAtt, setDelAtt] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [payOpen, setPayOpen] = useState(false)
  const [payMode, setPayMode] = useState('record')

  const loadLots = useCallback(() => {
    return api.get(`/inventory-lots?exclude_assignment_id=${id}`).then(setLots).catch(() => setLots([]))
  }, [id])

  const load = useCallback(() => {
    return api.get(`/assignments/${id}`)
      .then((row) => { setA(row); loadLots() })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [id, loadLots])

  useEffect(() => {
    load()
    Promise.all([
      api.get('/meta'), api.get('/orders'), api.get('/divisions'), api.get('/labourers'),
      api.get(`/inventory-lots?exclude_assignment_id=${id}`).catch(() => []),
    ]).then(([m, o, d, l, inventory]) => {
      setMeta(m); setOrders(o); setDivisions(d); setLabourers(l); setLots(inventory || [])
    }).catch(() => {})
  }, [load])

  if (loading) return <Loading label="Loading assignment..." />
  if (error || !a) return <div className="alert alert-danger">{error || 'Assignment not found'}</div>

  const saveMaterial = async (form) => {
    setBusy(true)
    try {
      const payload = {
        ...form,
        qty_required: Number(form.qty_required) || 0,
        estimated_unit_price: form.estimated_unit_price === '' || form.estimated_unit_price == null ? null : Number(form.estimated_unit_price),
        qty_used: Number(form.qty_used) || 0,
        actual_unit_price: Number(form.actual_unit_price) || 0,
        stock_item_id: form.source_type === 'stock' ? form.source_id : null,
        source_type: form.source_type || '',
        source_id: form.source_id || null,
      }
      if (editMat) await api.put(`/materials/${editMat.id}`, payload)
      else await api.post(`/assignments/${a.id}/materials`, payload)
      toast.success(editMat ? 'Material updated' : 'Material added')
      setMatOpen(false); setEditMat(null)
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const saveExpense = async (form) => {
    setBusy(true)
    try {
      const payload = {
        ...form, assignment_id: a.id, order_id: a.order_id, division_id: a.division_id,
        estimated_amount: Number(form.estimated_amount) || 0,
        actual_amount: Number(form.actual_amount) || 0,
        paid_amount: Number(form.paid_amount) || 0,
      }
      if (editExp) await api.put(`/expenses/${editExp.id}`, payload)
      else await api.post('/expenses', payload)
      toast.success(editExp ? 'Expense updated' : 'Expense recorded')
      setExpOpen(false); setEditExp(null)
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const removeMaterial = async () => {
    setBusy(true)
    try {
      await api.del(`/materials/${delMat.id}`)
      toast.success('Material removed'); setDelMat(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const removeExpense = async () => {
    setBusy(true)
    try {
      await api.del(`/expenses/${delExp.id}`)
      toast.success('Expense removed'); setDelExp(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const printSheet = () => {
    document.body.classList.add('printing-assignment')
    const cleanup = () => {
      document.body.classList.remove('printing-assignment')
      window.removeEventListener('afterprint', cleanup)
    }
    window.addEventListener('afterprint', cleanup)
    window.print()
    window.setTimeout(cleanup, 1500)
  }

  const removeAttachment = async () => {
    setBusy(true)
    try {
      await api.del(`/attachments/${delAtt.id}`)
      toast.success('Attachment removed'); setDelAtt(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const updateStatus = async (status) => {
    try {
      await api.put(`/assignments/${a.id}`, { status })
      toast.success(`Status changed to ${status}`)
      load()
    } catch (e) { toast.error(e.message) }
  }

  const savePayment = async (payload) => {
    setBusy(true)
    try {
      const path = payload.mark_paid ? `/assignments/${a.id}/mark-paid` : `/assignments/${a.id}/payments`
      const saved = await api.post(path, payload)
      toast.success(saved.reused ? 'Payment already recorded' : (payload.mark_paid ? 'Marked as paid' : 'Payment recorded'))
      setPayOpen(false)
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const matEst = a.materials.reduce((s, m) => s + m.estimated_total, 0)
  const matAct = a.materials.reduce((s, m) => s + m.actual_total, 0)
  const expenseActual = a.expenses.reduce((s, e) => s + e.actual_amount, 0)
  const expensePaid = a.expenses.reduce((s, e) => s + e.paid_amount, 0)
  const budgetUsed = a.total_estimated ? Math.round((a.total_actual / a.total_estimated) * 100) : 0

  return (
    <>
      <div className="breadcrumb no-print">
        <Link to="/assignments">Daily Assignments</Link>
        <span>/</span>
        <span>{a.assignment_code}</span>
      </div>

      <div className="detail-hero no-print">
        <div>
          <div className="code">{a.assignment_code}</div>
          <h1>{a.project_description}</h1>
          <div className="detail-meta">
            <Badge tone={statusTone(a.status)} dot>{a.status}</Badge>
            <Badge tone={statusTone(assignmentType(a))}>{assignmentType(a)}</Badge>
            <Badge tone={statusTone(a.payment_status)}>{a.payment_status || 'Unpaid'}</Badge>
            {a.order_number && <Badge tone="primary">{a.order_number}</Badge>}
            {a.division_name && <Badge tone="neutral">{a.division_name}</Badge>}
            <Badge tone="neutral">{siteLabel(a)}</Badge>
            {isOverdue(a) && <Badge tone="danger">Overdue</Badge>}
            <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <CalendarDays size={13} /> {fmtDate(a.work_date)}
            </span>
          </div>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={printSheet}><Printer size={15} /> Print sheet</button>
          <button className="btn btn-ghost" onClick={() => { setPayMode('record'); setPayOpen(true) }}><Banknote size={15} /> Record payment</button>
          {(a.balance_due || 0) > 0 && (
            <button className="btn btn-primary" onClick={() => { setPayMode('paid'); setPayOpen(true) }}>Mark as paid</button>
          )}
          <button className="btn btn-ghost" onClick={() => setEditOpen(true)}><Pencil size={15} /> Edit</button>
          <select className="select" style={{ width: 152, height: 36 }} value={a.status}
            onChange={(e) => updateStatus(e.target.value)} aria-label="Change status">
            {['Not Started', 'In Progress', 'On Hold', 'Completed', 'Cancelled'].map((s) => <option key={s}>{s}</option>)}
          </select>
        </div>
      </div>

      <div className={`alert ${budgetUsed > 100 ? 'alert-danger' : 'alert-info'} mb-16 no-print`}>
        {budgetUsed > 100 ? <AlertTriangle size={16} /> : <TrendingUp size={16} />}
        <span className="flex-between" style={{ flex: 1, flexWrap: 'wrap', gap: 8 }}>
          <span>
            {budgetUsed > 100
              ? `Actual cost is ${inr(a.total_actual - a.total_estimated)} over the estimate (${budgetUsed}% used).`
              : `${budgetUsed}% of the estimated budget used. ${inr(a.variance)} remaining.`}
          </span>
          <span style={{ minWidth: 150 }}>
            <div className="budget-track">
              <div className={`budget-fill ${budgetUsed > 100 ? 'danger' : budgetUsed > 85 ? 'warn' : 'ok'}`}
                style={{ width: `${Math.min(100, Math.max(2, budgetUsed))}%` }} />
            </div>
          </span>
        </span>
      </div>

      <div className="grid-1-2 no-print" style={{ marginBottom: 16 }}>
        <Card>
          <div className="card-head"><h3>Assignment details</h3>
            {a.order_id && <Link className="btn-link" to={`/orders/${a.order_id}`}>Open order</Link>}</div>
          <div className="card-body">
            <div className="kv-grid">
              <div className="kv"><span className="kv-label">Work date</span><span className="kv-value">{fmtDate(a.work_date)}</span></div>
              <div className="kv"><span className="kv-label">Start date</span><span className="kv-value">{fmtDate(a.start_date)}</span></div>
              <div className="kv"><span className="kv-label">Expected completion</span><span className="kv-value">{fmtDate(a.expected_completion)}</span></div>
              <div className="kv"><span className="kv-label">Division</span><span className="kv-value">{a.division_name || '—'}</span></div>
              <div className="kv"><span className="kv-label">Supply / Substation</span><span className="kv-value">{siteLabel(a)}</span></div>
              <div className="kv"><span className="kv-label">Assignment type</span><span className="kv-value">{assignmentType(a)}</span></div>
              <div className="kv"><span className="kv-label">Order number</span><span className="kv-value mono">{a.order_number || 'Adhoc'}</span></div>
              <div className="kv"><span className="kv-label">Completed on</span><span className="kv-value">{fmtDate(a.completed_at)}</span></div>
              <div className="kv"><span className="kv-label">Site location</span><span className="kv-value">{a.site_location || '—'}</span></div>
            </div>
            <div className="divider" />
            <div className="kv"><span className="kv-label">Work instructions & scope</span>
              <span className="kv-value" style={{ fontWeight: 400, whiteSpace: 'pre-wrap', lineHeight: 1.6 }}>
                {a.instructions || 'No special instructions recorded.'}
              </span></div>
            {a.remarks && (<><div className="divider" />
              <div className="kv"><span className="kv-label">Remarks</span>
                <span className="kv-value" style={{ fontWeight: 400 }}>{a.remarks}</span></div></>)}
          </div>
        </Card>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card>
            <div className="card-head"><h3>Assigned labourers</h3><Badge tone="info">{(a.labour_allocations || a.labourers).length}</Badge></div>
            <div className="card-body" style={{ paddingTop: 10, paddingBottom: 12 }}>
              {(a.labour_allocations || a.labourers).length === 0 && <p className="muted small">No labourers assigned to this work.</p>}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {(a.labour_allocations || a.labourers.map((l) => ({ ...l, labourer_id: l.id, days: 1, line_cost: 0 }))).map((l) => (
                  <Link key={l.labourer_id || l.id} to={`/labourers/${l.labourer_id || l.id}`} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <PersonAvatar name={l.full_name} photoUrl={l.photo_url} className="mini-avatar" />
                    <div className="cell-main" style={{ flex: 1 }}>
                      <strong>{l.full_name}</strong>
                      <small>
                        {l.labour_code} · {l.category}
                        {l.salary_type === 'other'
                          ? ` · ${l.quantity || 0} ${l.unit || ''} × ${inr(l.rate_per_unit || 0)}`
                          : ` · ${l.attendance_status || 'Not Marked'} · ${l.actual_days ?? 0} payable day${(l.actual_days || 0) === 1 ? '' : 's'}`}
                      </small>
                    </div>
                    <span className="small" style={{ fontWeight: 600, textAlign: 'right' }}>
                      {l.monthly_excluded ? 'Monthly' : inr(l.line_cost ?? 0)}
                      <div className="muted">
                        {l.salary_type === 'other'
                          ? (l.payment_status || 'Unpaid')
                          : l.salary_type === 'monthly' ? 'salary' : `${inr(l.daily_wage)}/day`}
                      </div>
                    </span>
                  </Link>
                ))}
              </div>
            </div>
          </Card>
          <Card className="no-print">
            <div className="card-head"><h3>Cost summary</h3></div>
            <div className="card-body" style={{ paddingTop: 12 }}>
              <div className="info-list">
                <div className="info-row"><span>Estimated labour</span><span>{inr(a.estimated_labour_cost)}</span></div>
                <div className="info-row"><span>Estimated material</span><span>{inr(a.estimated_material_cost)}</span></div>
                <div className="info-row"><span>Other estimated</span><span>{inr(a.other_estimated_expenses)}</span></div>
                <div className="info-row total"><span>Total estimated</span><span>{inr(a.total_estimated)}</span></div>
                <div className="info-row"><span>Actual labour</span><span>{inr(a.labour_actual)}</span></div>
                <div className="info-row"><span>Actual material</span><span>{inr(matAct)}</span></div>
                <div className="info-row"><span>Other actual expenses</span><span>{inr(expenseActual)}</span></div>
                <div className="info-row total"><span>Total actual</span><span style={{ color: a.total_actual > a.total_estimated ? 'var(--danger)' : 'var(--success)' }}>{inr(a.total_actual)}</span></div>
                <div className="info-row"><span>Variance</span>
                  <span style={{ color: a.variance >= 0 ? 'var(--success)' : 'var(--danger)' }}>
                    {a.variance >= 0 ? 'Under by ' : 'Over by '}{inr(Math.abs(a.variance))}
                  </span></div>
                 <div className="info-row"><span>Expense payments</span><span>{inr(expensePaid)}</span></div>
                 <div className="info-row"><span>Assignment payable</span><span>{inr(a.payable_amount)}</span></div>
                 <div className="info-row"><span>Assignment received</span><span>{inr(a.paid_amount)}</span></div>
                 <div className="info-row total"><span>Outstanding balance</span>
                   <span style={{ color: (a.balance_due || 0) > 0 ? 'var(--warn)' : 'var(--success)' }}>{inr(a.balance_due)}</span></div>
              </div>
            </div>
          </Card>
        </div>
      </div>

      <Card className="no-print">
        <Tabs active={tab} onChange={setTab} tabs={[
          { key: 'materials', label: 'Materials', count: a.materials.length },
          { key: 'expenses', label: 'Expenses', count: a.expenses.length },
          { key: 'payments', label: 'Payments', count: (a.payments || []).length },
          { key: 'files', label: 'Documents & photos', count: a.attachments.length },
        ]} />

        {tab === 'materials' && (
          <>
            <div className="toolbar" style={{ borderRadius: 0, borderBottom: '1px solid var(--line-2)' }}>
              <div style={{ flex: 1 }}>
                <strong style={{ fontSize: 13.5 }}>Material requirements</strong>
                <div className="small muted">Estimated {inr(matEst)} · Actual used {inr(matAct)}</div>
              </div>
              <button className="btn btn-primary btn-sm" onClick={() => { setEditMat(null); setMatOpen(true) }}>
                <Plus size={14} /> Add material
              </button>
            </div>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr><th>Material</th><th>Source</th><th>Code</th><th>Category</th><th className="num">Required</th><th className="num">Est. price</th>
                    <th className="num">Est. total</th><th className="num">Used</th><th className="num">Actual total</th>
                    <th>Supplier</th><th>Status</th><th></th></tr>
                </thead>
                <tbody>
                  {a.materials.map((m) => (
                    <tr key={m.id}>
                      <td>
                        <div className="cell-main">
                          <strong>{m.name}</strong>
                          <small>{m.specification || 'No specification'}</small>
                        </div>
                      </td>
                      <td>{m.source ? <Badge tone={sourceTone(m.source)}>{m.source_label || m.source}</Badge> : '—'}</td>
                      <td className="mono">{m.material_code || '—'}</td>
                      <td><Badge tone="neutral">{m.category}</Badge></td>
                      <td className="num">{m.qty_required} {m.unit}</td>
                      <td className="num">{m.estimated_unit_price == null || m.estimated_unit_price === '' ? '—' : inr2(m.estimated_unit_price)}</td>
                      <td className="num"><strong>{inr(m.estimated_total)}</strong></td>
                      <td className="num">{m.qty_used} {m.unit}</td>
                      <td className="num">{inr(m.actual_total)}</td>
                      <td>{m.supplier_name || '—'}</td>
                      <td><Badge tone={statusTone(m.status)} dot>{m.status}</Badge></td>
                      <td>
                        <div className="cell-actions">
                          <button className="icon-btn" title="Edit" onClick={() => { setEditMat(m); setMatOpen(true) }}><Pencil size={14} /></button>
                          <button className="icon-btn" title="Remove" onClick={() => setDelMat(m)}><Trash2 size={14} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
                {a.materials.length > 0 && (
                  <tfoot>
                    <tr style={{ background: 'var(--surface-2)' }}>
                      <td colSpan={6} style={{ fontWeight: 650, fontSize: 12.5 }}>Totals</td>
                      <td className="num" style={{ fontWeight: 700 }}>{inr(matEst)}</td>
                      <td></td>
                      <td className="num" style={{ fontWeight: 700 }}>{inr(matAct)}</td>
                      <td colSpan={3}></td>
                    </tr>
                  </tfoot>
                )}
              </table>
              {a.materials.length === 0 && (
                <Empty icon={Package} title="No materials added"
                  message="Add the materials required for this assignment to track estimated and actual material cost." />
              )}
            </div>
          </>
        )}

        {tab === 'expenses' && (
          <>
            <div className="toolbar" style={{ borderRadius: 0 }}>
              <div style={{ flex: 1 }}>
                <strong style={{ fontSize: 13.5 }}>Expenses recorded</strong>
                <div className="small muted">Actual {inr(expenseActual)} · Paid {inr(expensePaid)} · Balance {inr(expenseActual - expensePaid)}</div>
              </div>
              <button className="btn btn-primary btn-sm" onClick={() => { setEditExp(null); setExpOpen(true) }}>
                <Plus size={14} /> Record expense
              </button>
            </div>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Date</th><th>Category</th><th>Description</th><th className="num">Estimated</th>
                  <th className="num">Actual</th><th className="num">Paid</th><th>Method</th><th></th></tr></thead>
                <tbody>
                  {a.expenses.map((e) => (
                    <tr key={e.id}>
                      <td className="nowrap">{fmtDate(e.expense_date)}</td>
                      <td><Badge tone={e.category === 'Labour' ? 'info' : 'neutral'}>{e.category}</Badge></td>
                      <td><div className="cell-main"><strong style={{ fontWeight: 500 }}>{e.description}</strong>{e.notes && <small>{e.notes}</small>}</div></td>
                      <td className="num">{inr(e.estimated_amount)}</td>
                      <td className="num"><strong>{inr(e.actual_amount)}</strong></td>
                      <td className="num">{inr(e.paid_amount)}</td>
                      <td>{e.payment_method}</td>
                      <td><div className="cell-actions">
                        <button className="icon-btn" onClick={() => { setEditExp(e); setExpOpen(true) }}><Pencil size={14} /></button>
                        <button className="icon-btn" onClick={() => setDelExp(e)}><Trash2 size={14} /></button>
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {a.expenses.length === 0 && (
                <Empty icon={Receipt} title="No expenses recorded"
                  message="Record transportation, equipment rental, labour payments and other costs here." />
              )}
            </div>
          </>
        )}

        {tab === 'payments' && (
          <>
            <div className="toolbar" style={{ borderRadius: 0 }}>
              <div style={{ flex: 1 }}>
                <strong style={{ fontSize: 13.5 }}>Assignment payments</strong>
                <div className="small muted">Payable {inr(a.payable_amount)} · Received {inr(a.paid_amount)} · Balance {inr(a.balance_due)}</div>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={() => { setPayMode('record'); setPayOpen(true) }}>
                <Plus size={14} /> Record payment
              </button>
              {(a.balance_due || 0) > 0 && (
                <button className="btn btn-primary btn-sm" onClick={() => { setPayMode('paid'); setPayOpen(true) }}>Mark as paid</button>
              )}
            </div>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Date</th><th className="num">Amount</th><th>Method</th><th>Reference</th><th>Remarks</th><th>Recorded by</th></tr></thead>
                <tbody>
                  {(a.payments || []).map((p) => (
                    <tr key={p.id}>
                      <td className="nowrap">{fmtDate(p.payment_date)}</td>
                      <td className="num"><strong>{inr(p.amount)}</strong></td>
                      <td>{p.method}</td>
                      <td className="mono">{p.reference_number || '—'}</td>
                      <td>{p.remarks || '—'}</td>
                      <td><div className="cell-main"><strong style={{ fontWeight: 500 }}>{p.created_by}</strong><small>{fmtDateTime(p.created_at)}</small></div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!(a.payments || []).length && (
                <Empty icon={Wallet} title="No payments recorded"
                  message="Record cash, UPI or bank receipts against this assignment. Partial payments stay until the balance is zero." />
              )}
            </div>
          </>
        )}

        {tab === 'files' && (
          <div className="card-body">
            <FileUpload assignmentId={a.id} orderId={a.order_id} divisionId={a.division_id}
              categories={meta?.attachment_categories || []} onUploaded={load} />
            <div className="divider" />
            {a.attachments.length === 0 ? (
              <Empty icon={Upload} title="No documents uploaded"
                message="Upload site photos, purchase bills, material lists or completion reports." />
            ) : (
              <div className="file-grid">
                {a.attachments.map((f) => (
                  <div key={f.id} className="file-card">
                    <div className={`file-thumb ${f.kind && f.kind !== 'image' ? 'file-thumb-icon' : ''}`}>
                      {f.kind === 'excel' || f.original_name?.match(/\.xlsx?$/i)
                        ? <FileSpreadsheet size={30} className="xlsx-icon" />
                        : (f.kind === 'pdf' || f.mime_type?.includes('pdf')
                          ? <FileText size={30} className="pdf-icon" />
                          : <img src={`/api/attachments/${f.id}/preview?token=${encodeURIComponent(localStorage.getItem('sep_token') || '')}`} alt={f.original_name} loading="lazy" />)}
                      <span className="cat-tag">{f.category}</span>
                    </div>
                    <div className="file-info">
                      <strong title={f.original_name}>{f.original_name}</strong>
                      <small>{fileSize(f.size_bytes)} · {fmtDate(f.created_at?.slice(0, 10))}</small>
                    </div>
                    <div className="file-actions">
                      <button className="icon-btn" title="Preview" onClick={() => openAttachmentPreview(f.id).catch((e) => toast.error(e.message))}><Eye size={13} /></button>
                      <button className="icon-btn" title="Download" onClick={() => downloadAttachment(f.id, f.original_name).catch((e) => toast.error(e.message))}><Download size={13} /></button>
                      <button className="icon-btn" title="Delete" onClick={() => setDelAtt(f)}><Trash2 size={13} /></button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      <AssignmentSheet assignment={a} />

      <AssignmentForm open={editOpen} onClose={() => setEditOpen(false)} initial={a}
        orders={orders} divisions={divisions} labourers={labourers}
        onSaved={() => { setEditOpen(false); toast.success('Assignment updated'); load() }} />

      <PaymentModal open={payOpen} onClose={() => setPayOpen(false)} assignment={a}
        mode={payMode} busy={busy} onSave={savePayment} />

      <MaterialModal open={matOpen} onClose={() => { setMatOpen(false); setEditMat(null) }}
        initial={editMat} meta={meta} lots={lots} busy={busy} onSave={saveMaterial} />

      <ExpenseModal open={expOpen} onClose={() => { setExpOpen(false); setEditExp(null) }}
        initial={editExp} meta={meta} busy={busy} onSave={saveExpense} />

      <ConfirmDialog open={!!delMat} onClose={() => setDelMat(null)} onConfirm={removeMaterial} busy={busy}
        title="Remove material?" message={delMat ? `${delMat.name} will be removed from this assignment. Issued stock is returned automatically.` : ''} />
      <ConfirmDialog open={!!delExp} onClose={() => setDelExp(null)} onConfirm={removeExpense} busy={busy}
        title="Remove expense?" message={delExp ? `${delExp.description} — ${inr(delExp.actual_amount)} will be removed.` : ''} />
      <ConfirmDialog open={!!delAtt} onClose={() => setDelAtt(null)} onConfirm={removeAttachment} busy={busy}
        title="Delete attachment?" message={delAtt ? `${delAtt.original_name} will be permanently deleted.` : ''} />
    </>
  )
}

function MaterialModal({ open, onClose, initial, meta, lots = [], busy, onSave }) {
  const blank = { ...blankMaterial }
  const [form, setForm] = useState(blank)
  const [error, setError] = useState('')
  const [liveLots, setLiveLots] = useState(lots)

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(initial ? {
      name: initial.name, material_code: initial.material_code || '', category: initial.category, specification: initial.specification,
      qty_required: initial.qty_required, unit: initial.unit,
      estimated_unit_price: initial.estimated_unit_price ?? '', qty_used: initial.qty_used,
      actual_unit_price: initial.actual_unit_price, supplier_name: initial.supplier_name,
      status: initial.status, remarks: initial.remarks, stock_item_id: initial.stock_item_id || '',
      source_type: initial.source_type || '', source_id: initial.source_id || '',
    } : blank)
    const params = new URLSearchParams()
    if (initial?.id) params.set('exclude_material_id', initial.id)
    api.get(`/inventory-lots?${params.toString()}`).then(setLiveLots).catch(() => setLiveLots(lots || []))
  }, [open, initial]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  const groups = consolidateLots(liveLots)
  const options = matchingLots(liveLots, form)
  const pickGroup = (key) => {
    const group = groups.find((g) => g.key === key)
    if (!group) {
      setForm((f) => ({ ...f, source_type: '', source_id: '', stock_item_id: '' }))
      return
    }
    const only = group.lots.length === 1 ? group.lots[0] : null
    setForm((f) => ({
      ...f,
      name: group.name || f.name,
      material_code: group.material_code || f.material_code,
      unit: group.unit || f.unit,
      estimated_unit_price: only?.rate ?? f.estimated_unit_price,
      source_type: only?.source_type || '',
      source_id: only?.source_id || '',
      stock_item_id: only?.source_type === 'stock' ? only.source_id : '',
    }))
  }
  const pickSource = (value) => {
    if (!value) {
      setForm((f) => ({ ...f, source_type: '', source_id: '', stock_item_id: '' }))
      return
    }
    const [sourceType, sourceId] = value.split(':')
    const lot = findLot(liveLots, sourceType, sourceId)
    setForm((f) => ({
      ...f,
      source_type: sourceType,
      source_id: sourceId ? Number(sourceId) : '',
      stock_item_id: sourceType === 'stock' ? Number(sourceId) : '',
      name: f.name || lot?.name || '',
      material_code: f.material_code || lot?.material_code || '',
      unit: lot?.unit || f.unit,
      estimated_unit_price: lot?.rate ?? f.estimated_unit_price,
      actual_unit_price: lot?.rate ?? f.actual_unit_price,
    }))
  }

  const submit = () => {
    if (!form.name.trim()) { setError('Material name is required'); return }
    if (options.length && !form.source_type) { setError('Select a source'); return }
    const lot = findLot(liveLots, form.source_type, form.source_id)
    const left = remainingOnLot(lot, [], null)
    if (lot && Number(form.qty_required) - left > 0.0001) {
      const unit = lot.unit || form.unit || ''
      setError(`Insufficient stock. ${sourceDisplayName(lot.source)} available quantity: ${left}${unit ? ` ${unit}` : ''}. Requested quantity: ${form.qty_required}${unit ? ` ${unit}` : ''}.`)
      return
    }
    onSave(form)
  }
  const selectedGroup = groups.find((g) => (
    (form.material_code && (g.material_code || '').trim().toUpperCase() === (form.material_code || '').trim().toUpperCase())
    || ((g.name || '').trim().toLowerCase() === (form.name || '').trim().toLowerCase() && (g.unit || '').trim().toUpperCase() === (form.unit || '').trim().toUpperCase())
  ))

  const estTotal = (Number(form.qty_required) || 0) * (Number(form.estimated_unit_price) || 0)
  const actTotal = (Number(form.qty_used) || 0) * (Number(form.actual_unit_price) || 0)

  return (
    <Modal open={open} onClose={onClose} title={initial ? 'Edit material' : 'Add material requirement'}
      subtitle="Track quantity, estimated price and actual usage." size="lg"
      footer={<>
        <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" onClick={submit} disabled={busy}>{busy ? <Spinner size={15} /> : initial ? 'Save changes' : 'Add material'}</button>
      </>}>
      {error && <div className="alert alert-danger mb-16">{error}</div>}
      <div className="form-grid cols-3">
        <Field label="Total Material" className="span-3" hint="Materials are listed once from Order, Purchased and Stock.">
          <select className="select" value={selectedGroup?.key || ''} onChange={(e) => pickGroup(e.target.value)}>
            <option value="">Select material</option>
            {groups.map((g) => (
              <option key={g.key} value={g.key}>
                {g.name} · {g.material_code || 'No code'} · Available {g.total_available} {g.unit || ''}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Source" className="span-3" hint="Deducts quantity from the selected Order, Purchased or Stock lot only.">
          <select className="select" value={lotValue(form)} onChange={(e) => pickSource(e.target.value)}>
            <option value="">{options.length ? 'Select source' : 'No matching source'}</option>
            {options.map((lot) => {
              const left = remainingOnLot(lot, [], null)
              return (
                <option key={lot.key} value={lotValue(lot)}>
                  {sourceDisplayName(lot.source)} — {left} {lot.unit || ''} available
                </option>
              )
            })}
          </select>
        </Field>
        <Field label="Material name" required className="span-2">
          <input className="input" value={form.name} onChange={(e) => set('name', e.target.value)} placeholder="e.g. PVC Conduit 25mm" />
        </Field>
        <Field label="Category">
          <select className="select" value={form.category} onChange={(e) => set('category', e.target.value)}>
            {(meta?.material_categories || ['Electrical']).map((c) => <option key={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Specification / description" className="span-3">
          <input className="input" value={form.specification} onChange={(e) => set('specification', e.target.value)}
            placeholder="Brand, grade, size or other detail" />
        </Field>
        <Field label="Quantity required">
          <input type="number" min="0" step="0.01" className="input" value={form.qty_required} onChange={(e) => set('qty_required', e.target.value)} />
        </Field>
        <Field label="Unit">
          <select className="select" value={form.unit} onChange={(e) => set('unit', e.target.value)}>
            {(meta?.units || ['piece']).map((u) => <option key={u}>{u}</option>)}
          </select>
        </Field>
        <Field label="Estimated unit price (₹)">
          <input type="number" min="0" step="0.01" className="input" value={form.estimated_unit_price} onChange={(e) => set('estimated_unit_price', e.target.value)} />
        </Field>
        <div className="field span-3">
          <div className="alert alert-info" style={{ justifyContent: 'space-between' }}>
            <span>Estimated material total</span><strong>{inr(estTotal)}</strong>
          </div>
        </div>
        <Field label="Quantity actually used">
          <input type="number" min="0" step="0.01" className="input" value={form.qty_used} onChange={(e) => set('qty_used', e.target.value)} />
        </Field>
        <Field label="Actual unit price (₹)">
          <input type="number" min="0" step="0.01" className="input" value={form.actual_unit_price} onChange={(e) => set('actual_unit_price', e.target.value)} />
        </Field>
        <Field label="Material status">
          <select className="select" value={form.status} onChange={(e) => set('status', e.target.value)}>
            {(meta?.material_statuses || ['Required']).map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Supplier name" className="span-2">
          <input className="input" value={form.supplier_name} onChange={(e) => set('supplier_name', e.target.value)} placeholder="Where it was purchased" />
        </Field>
        <div className="field">
          <span className="field-label">Actual total</span>
          <div className="alert alert-warn" style={{ justifyContent: 'space-between', padding: '9px 11px' }}>
            <strong>{inr(actTotal)}</strong>
          </div>
        </div>
        <Field label="Remarks" className="span-3">
          <input className="input" value={form.remarks} onChange={(e) => set('remarks', e.target.value)} />
        </Field>
      </div>
    </Modal>
  )
}

function ExpenseModal({ open, onClose, initial, meta, busy, onSave }) {
  const [form, setForm] = useState(blankExpense)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(initial ? {
      expense_date: initial.expense_date, category: initial.category, description: initial.description,
      estimated_amount: initial.estimated_amount, actual_amount: initial.actual_amount,
      paid_amount: initial.paid_amount, payment_method: initial.payment_method, notes: initial.notes,
    } : blankExpense)
  }, [open, initial])

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const submit = () => {
    if (!form.description.trim()) { setError('Description is required'); return }
    if (Number(form.actual_amount) < 0) { setError('Amount cannot be negative'); return }
    onSave(form)
  }

  return (
    <Modal open={open} onClose={onClose} title={initial ? 'Edit expense' : 'Record expense'}
      subtitle="Capture estimated, incurred and paid amounts separately."
      footer={<>
        <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" onClick={submit} disabled={busy}>{busy ? <Spinner size={15} /> : initial ? 'Save changes' : 'Record expense'}</button>
      </>}>
      {error && <div className="alert alert-danger mb-16">{error}</div>}
      <div className="form-grid">
        <Field label="Expense date" required>
          <DateInput className="input" value={form.expense_date} onChange={(_v) => set('expense_date', _v)} />
        </Field>
        <Field label="Category">
          <select className="select" value={form.category} onChange={(e) => set('category', e.target.value)}>
            {(meta?.expense_categories || ['Miscellaneous']).map((c) => <option key={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Description" required className="span-2">
          <input className="input" value={form.description} onChange={(e) => set('description', e.target.value)}
            placeholder="e.g. Material transport from store to site" />
        </Field>
        <Field label="Estimated amount (₹)">
          <input type="number" min="0" step="0.01" className="input" value={form.estimated_amount} onChange={(e) => set('estimated_amount', e.target.value)} />
        </Field>
        <Field label="Actual / incurred amount (₹)">
          <input type="number" min="0" step="0.01" className="input" value={form.actual_amount} onChange={(e) => set('actual_amount', e.target.value)} />
        </Field>
        <Field label="Amount actually paid (₹)">
          <input type="number" min="0" step="0.01" className="input" value={form.paid_amount} onChange={(e) => set('paid_amount', e.target.value)} />
        </Field>
        <Field label="Payment method">
          <select className="select" value={form.payment_method} onChange={(e) => set('payment_method', e.target.value)}>
            {(meta?.payment_methods || ['Cash']).map((p) => <option key={p}>{p}</option>)}
          </select>
        </Field>
        <Field label="Notes" className="span-2">
          <textarea className="textarea" style={{ minHeight: 60 }} value={form.notes} onChange={(e) => set('notes', e.target.value)} />
        </Field>
      </div>
    </Modal>
  )
}
