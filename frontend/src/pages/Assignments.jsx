import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Plus, Eye, Pencil, Trash2, CalendarCheck, AlertTriangle, ArrowUpDown,
  Printer, FilterX, MapPin, Banknote, FileSpreadsheet, Search, CheckCircle2,
} from 'lucide-react'
import { api, downloadAssignmentExport } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, ConfirmDialog, Tabs, Spinner, Modal, Field,
} from '../components/ui'
import AssignmentForm from '../components/AssignmentForm'
import PersonAvatar from '../components/PersonAvatar'
import {
  inr, fmtDate, statusTone, isOverdue, todayISO, siteLabel, assignmentType,
} from '../utils'
import { OrgSiteFilters } from '../components/OrgSiteFields'

const STATUSES = ['Not Started', 'In Progress', 'On Hold', 'Completed', 'Cancelled']
const PAY_METHODS = ['Cash', 'UPI', 'Bank Transfer', 'Cheque']
const blankPay = { amount: '', payment_date: todayISO(), method: 'Cash', reference_number: '', remarks: '', confirmed_payable: '', mark_paid: false }

export function PaymentModal({ open, onClose, assignment, mode, busy, onSave }) {
  const [form, setForm] = useState(blankPay)
  const [error, setError] = useState('')
  const remaining = Math.max(0, Number(assignment?.balance_due) || 0)
  const payable = Number(assignment?.payable_amount) || 0
  const needsPayable = !payable

  useEffect(() => {
    if (!open || !assignment) return
    setError('')
    setForm({
      amount: mode === 'paid' ? (remaining || payable || '') : (remaining || ''),
      payment_date: todayISO(),
      method: 'Cash',
      reference_number: '',
      remarks: '',
      confirmed_payable: payable || '',
      mark_paid: mode === 'paid',
    })
  }, [open, assignment, mode, remaining, payable])

  const submit = () => {
    const amount = Number(form.amount)
    if (!form.payment_date) { setError('Payment date is required'); return }
    if (!Number.isFinite(amount) || amount <= 0) { setError('Enter a valid payment amount'); return }
    if (needsPayable && !(Number(form.confirmed_payable) > 0)) {
      setError('Confirm the payable amount before recording a full payment')
      return
    }
    onSave({
      amount,
      payment_date: form.payment_date,
      method: form.method,
      reference_number: form.reference_number,
      remarks: form.remarks,
      confirmed_payable: form.confirmed_payable || undefined,
      mark_paid: mode === 'paid',
      idempotency_key: `${assignment.id}-${form.payment_date}-${amount}-${form.method}-${form.reference_number || 'none'}`,
    })
  }

  return (
    <Modal open={open} onClose={onClose}
      title={mode === 'paid' ? 'Mark as paid' : 'Record payment'}
      subtitle={assignment ? `${assignment.assignment_code} · Outstanding ${inr(remaining)}` : ''}
      footer={<>
        <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" onClick={submit} disabled={busy}>
          {busy ? <Spinner size={15} /> : mode === 'paid' ? 'Mark as paid' : 'Save payment'}
        </button>
      </>}>
      {error && <div className="alert alert-danger mb-16">{error}</div>}
      {assignment && (
        <div className="info-list" style={{ marginBottom: 14 }}>
          <div className="info-row"><span>Payable</span><span>{inr(payable)}</span></div>
          <div className="info-row"><span>Already paid</span><span>{inr(assignment.paid_amount)}</span></div>
          <div className="info-row total"><span>Balance due</span><span>{inr(remaining)}</span></div>
        </div>
      )}
      <div className="form-grid">
        {needsPayable && (
          <Field label="Confirm payable amount (₹)" required className="span-2"
            hint="Required before a full payment can be recorded.">
            <input type="number" min="0.01" step="0.01" className="input" value={form.confirmed_payable}
              onChange={(e) => setForm({ ...form, confirmed_payable: e.target.value })} />
          </Field>
        )}
        <Field label="Amount received (₹)" required>
          <input type="number" min="0.01" step="0.01" className="input" value={form.amount}
            onChange={(e) => setForm({ ...form, amount: e.target.value })} />
        </Field>
        <Field label="Payment date" required>
          <input type="date" className="input" value={form.payment_date}
            onChange={(e) => setForm({ ...form, payment_date: e.target.value })} />
        </Field>
        <Field label="Payment method">
          <select className="select" value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>
            {PAY_METHODS.map((m) => <option key={m}>{m}</option>)}
          </select>
        </Field>
        <Field label="Transaction / reference">
          <input className="input" value={form.reference_number}
            onChange={(e) => setForm({ ...form, reference_number: e.target.value })} placeholder="Optional" />
        </Field>
        <Field label="Remarks" className="span-2">
          <input className="input" value={form.remarks}
            onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
        </Field>
      </div>
    </Modal>
  )
}

export default function Assignments() {
  const [rows, setRows] = useState([])
  const [divisions, setDivisions] = useState([])
  const [orders, setOrders] = useState([])
  const [labourers, setLabourers] = useState([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [sort, setSort] = useState({ key: 'work_date', dir: 'desc' })
  const [params, setParams] = useSearchParams()
  const [payTarget, setPayTarget] = useState(null)
  const [payMode, setPayMode] = useState('record')
  const toast = useToast()
  const navigate = useNavigate()

  const blankFilters = {
    search: '', status: '', assignment_type: '', division_id: params.get('division') || '',
    supply_id: '', substation_id: '', labourer_id: '', from_date: '', to_date: '',
    overdue: params.get('overdue') ? '1' : '',
  }
  const [draft, setDraft] = useState(blankFilters)
  const [filters, setFilters] = useState(blankFilters)

  const queryString = useMemo(() => {
    const qs = new URLSearchParams()
    Object.entries(filters).forEach(([k, v]) => {
      if (!v || k === 'overdue' || k === 'status') return
      qs.set(k, v)
    })
    if (filters.status) qs.set('status', filters.status)
    return qs.toString()
  }, [filters])

  const load = (qs = queryString) => {
    setLoading(true)
    api.get(`/assignments${qs ? `?${qs}` : ''}`)
      .then(setRows)
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load(queryString)
  }, [queryString]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    Promise.all([api.get('/divisions'), api.get('/orders'), api.get('/labourers?active=true')])
      .then(([d, o, l]) => { setDivisions(d); setOrders(o); setLabourers(l) })
      .catch(() => {})
    if (params.get('new') === '1') {
      setFormOpen(true)
      params.delete('new')
      setParams(params, { replace: true })
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = useMemo(() => {
    let out = rows.filter((a) => {
      if (filters.overdue === '1' && !isOverdue(a)) return false
      return true
    })
    out = [...out].sort((x, y) => {
      const k = sort.key
      let a = x[k]
      let b = y[k]
      if (k === 'total_estimated') { a = x.total_estimated; b = y.total_estimated }
      if (k === 'assignment_type') { a = assignmentType(x); b = assignmentType(y) }
      if (typeof a === 'string') return sort.dir === 'asc' ? a.localeCompare(b || '') : (b || '').localeCompare(a)
      return sort.dir === 'asc' ? (a || 0) - (b || 0) : (b || 0) - (a || 0)
    })
    return out
  }, [rows, filters.overdue, sort])

  useEffect(() => { setPage(1) }, [filters, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const counts = useMemo(() => ({
    all: rows.length,
    ...Object.fromEntries(STATUSES.map((s) => [s, rows.filter((r) => r.status === s).length])),
  }), [rows])

  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))

  const applyFilters = () => setFilters({ ...draft })
  const clearFilters = () => {
    setDraft(blankFilters)
    setFilters(blankFilters)
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/assignments/${deleting.id}`)
      toast.success(`${deleting.assignment_code} deleted`)
      setDeleting(null)
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const savePayment = async (payload) => {
    setBusy(true)
    try {
      const path = payload.mark_paid
        ? `/assignments/${payTarget.id}/mark-paid`
        : `/assignments/${payTarget.id}/payments`
      const saved = await api.post(path, payload)
      toast.success(saved.reused ? 'Payment already recorded' : (payload.mark_paid ? 'Marked as paid' : 'Payment recorded'))
      setPayTarget(null)
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const exportExcel = async () => {
    if (!filtered.length) {
      toast.error('No assignments match the selected filters')
      return
    }
    setExporting(true)
    try {
      const params = {}
      Object.entries(filters).forEach(([k, v]) => { if (v && k !== 'overdue' && k !== 'status') params[k] = v })
      if (filters.status) params.status = filters.status
      await downloadAssignmentExport(params)
      toast.success('Excel report downloaded')
    } catch (e) { toast.error(e.message) } finally { setExporting(false) }
  }

  const totalEst = filtered.reduce((s, a) => s + a.total_estimated, 0)
  const totalPaid = filtered.reduce((s, a) => s + (a.paid_amount || 0), 0)
  const totalDue = filtered.reduce((s, a) => s + (a.balance_due || 0), 0)
  const dateHint = 'Uses completion date for completed work, otherwise the assignment work date'

  return (
    <>
      <div className="page-head no-print">
        <div>
          <h1>Daily Work Assignments</h1>
          <p>Plan work, assign crews, filter Adhoc or With Order, and track payments.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={() => navigate('/reports')}>
            <Printer size={15} /> Reports
          </button>
          <button className="btn btn-ghost" onClick={exportExcel} disabled={exporting}>
            {exporting ? <Spinner size={15} /> : <FileSpreadsheet size={15} />} Export to Excel
          </button>
          <button className="btn btn-primary" onClick={() => { setEditing(null); setFormOpen(true) }}>
            <Plus size={16} /> New assignment
          </button>
        </div>
      </div>

      <div className="stats-grid" style={{ marginBottom: 14 }}>
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Filtered assignments</span><span className="stat-icon"><CalendarCheck size={17} /></span></div>
          <div className="stat-value">{filtered.length}</div>
          <div className="stat-foot"><span className="stat-sub">{counts['In Progress']} in progress · {counts.Completed} completed</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Estimated cost</span></div>
          <div className="stat-value">{inr(totalEst)}</div>
          <div className="stat-foot"><span className="stat-sub">Across filtered work</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Received</span></div>
          <div className="stat-value">{inr(totalPaid)}</div>
          <div className="stat-foot"><span className="stat-sub">Recorded assignment payments</span></div>
        </div>
        <div className={`stat-card ${totalDue > 0 ? 'stat-warn' : 'stat-success'}`}>
          <div className="stat-top"><span className="stat-label">Outstanding</span></div>
          <div className="stat-value">{inr(totalDue)}</div>
          <div className="stat-foot"><span className="stat-sub">{filtered.filter((a) => a.payment_status === 'Paid').length} paid</span></div>
        </div>
      </div>

      <Card>
        <div style={{ padding: '0 4px' }}>
          <Tabs
            active={draft.status}
            onChange={(k) => { setDraft({ ...draft, status: k }); setFilters({ ...draft, status: k }) }}
            tabs={[{ key: '', label: 'All', count: counts.all },
              ...STATUSES.map((s) => ({ key: s, label: s, count: counts[s] }))]}
          />
        </div>
        <div className="toolbar">
          <SearchBox value={draft.search} onChange={(v) => setDraft({ ...draft, search: v })}
            placeholder="Assignment no., labourer, division, supply, substation..." />
          <select className="select" value={draft.assignment_type} onChange={(e) => setDraft({ ...draft, assignment_type: e.target.value })}>
            <option value="">All Types</option>
            <option value="With Order">With Order</option>
            <option value="Adhoc">Adhoc</option>
          </select>
          <OrgSiteFilters filters={draft} setFilters={setDraft} divisions={divisions} />
          <select className="select" value={draft.labourer_id} onChange={(e) => setDraft({ ...draft, labourer_id: e.target.value })}>
            <option value="">All labourers</option>
            {labourers.map((l) => <option key={l.id} value={l.id}>{l.full_name}</option>)}
          </select>
          <label className="filter-date">
            <span>From date</span>
            <input type="date" className="input" value={draft.from_date}
              onChange={(e) => setDraft({ ...draft, from_date: e.target.value })} />
          </label>
          <label className="filter-date">
            <span>To date</span>
            <input type="date" className="input" value={draft.to_date}
              onChange={(e) => setDraft({ ...draft, to_date: e.target.value })} />
          </label>
          <button className={`btn btn-sm ${draft.overdue === '1' ? 'btn-danger-soft' : 'btn-ghost'}`}
            onClick={() => setDraft({ ...draft, overdue: draft.overdue === '1' ? '' : '1' })}>
            <AlertTriangle size={13} /> Overdue only
          </button>
          <button className="btn btn-primary btn-sm" onClick={applyFilters}><Search size={13} /> Search</button>
          <button className="btn btn-ghost btn-sm" onClick={clearFilters}><FilterX size={13} /> Reset</button>
        </div>
        <p className="field-hint" style={{ padding: '0 16px 10px' }}>{dateHint}. Inclusive of From and To dates.</p>

        {loading ? <Loading label="Loading assignments..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th className="sortable" onClick={() => toggleSort('assignment_code')}>Assignment <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                    <th>Work & site</th>
                    <th>Division / site</th>
                    <th>Labourers</th>
                    <th className="sortable" onClick={() => toggleSort('assignment_type')}>Type</th>
                    <th className="sortable" onClick={() => toggleSort('status')}>Status</th>
                    <th>Payment</th>
                    <th className="sortable num" onClick={() => toggleSort('total_estimated')}>Estimated</th>
                    <th className="num">Balance</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {paged.map((a) => (
                    <tr key={a.id} className="clickable" onClick={() => navigate(`/assignments/${a.id}`)}>
                      <td>
                        <div className="cell-main">
                          <strong className="mono">{a.assignment_code}</strong>
                          <small>{fmtDate(a.report_date || a.work_date)}</small>
                        </div>
                      </td>
                      <td style={{ maxWidth: 250 }}>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 550, whiteSpace: 'normal' }}>{a.project_description}</strong>
                          <small style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                            <MapPin size={10} /> {a.site_location || 'No site'}
                          </small>
                        </div>
                      </td>
                      <td>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 500 }}>{a.division_name || '—'}</strong>
                          <small>{siteLabel(a)} · {a.order_number || 'Adhoc'}</small>
                        </div>
                      </td>
                      <td>
                        <div className="avatar-stack">
                          {a.labourers.slice(0, 3).map((l) => (
                            <PersonAvatar key={l.id} name={l.full_name} photoUrl={l.photo_url} className="mini-avatar" />
                          ))}
                          {a.labourers.length > 3 && <div className="avatar-more">+{a.labourers.length - 3}</div>}
                          {a.labourers.length === 0 && <span className="muted small">Unassigned</span>}
                        </div>
                      </td>
                      <td><Badge tone={statusTone(assignmentType(a))}>{assignmentType(a)}</Badge></td>
                      <td>
                        <Badge tone={statusTone(a.status)} dot>{a.status}</Badge>
                        {isOverdue(a) && <div style={{ marginTop: 4 }}><Badge tone="danger">Overdue</Badge></div>}
                      </td>
                      <td>
                        <Badge tone={statusTone(a.payment_status)}>{a.payment_status || 'Unpaid'}</Badge>
                        <div className="small muted">{inr(a.paid_amount || 0)} received</div>
                      </td>
                      <td className="num">
                        <strong>{inr(a.total_estimated)}</strong>
                        <div className="small muted">{a.material_count} materials</div>
                      </td>
                      <td className="num">
                        <span style={{ color: (a.balance_due || 0) > 0 ? 'var(--warn)' : 'var(--success)', fontWeight: 600 }}>
                          {inr(a.balance_due || 0)}
                        </span>
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="cell-actions">
                          <button className="icon-btn" title="View" onClick={() => navigate(`/assignments/${a.id}`)}><Eye size={15} /></button>
                          {(a.balance_due || 0) > 0 && (
                            <button className="icon-btn" title="Record payment" onClick={() => { setPayMode('record'); setPayTarget(a) }}><Banknote size={15} /></button>
                          )}
                          {(a.balance_due || 0) > 0 && a.payment_status !== 'Paid' && (
                            <button className="icon-btn" title="Mark as paid" onClick={() => { setPayMode('paid'); setPayTarget(a) }}><CheckCircle2 size={15} /></button>
                          )}
                          <button className="icon-btn" title="Edit" onClick={() => { setEditing(a); setFormOpen(true) }}><Pencil size={15} /></button>
                          <button className="icon-btn" title="Delete" onClick={() => setDeleting(a)}><Trash2 size={15} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && (
                <Empty icon={CalendarCheck} title="No assignments found"
                  message="Adjust your filters or create a new daily work assignment."
                  action={<button className="btn btn-primary btn-sm" onClick={() => { setEditing(null); setFormOpen(true) }}><Plus size={14} /> New assignment</button>} />
              )}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length}
                onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <AssignmentForm open={formOpen} onClose={() => setFormOpen(false)} initial={editing}
        orders={orders} divisions={divisions} labourers={labourers}
        onSaved={(saved) => {
          setFormOpen(false)
          toast.success(editing ? 'Assignment updated' : `${saved.assignment_code} created`)
          load()
        }} />

      <PaymentModal open={!!payTarget} onClose={() => setPayTarget(null)} assignment={payTarget}
        mode={payMode} busy={busy} onSave={savePayment} />

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete assignment?"
        message={deleting ? `${deleting.assignment_code} — ${deleting.project_description}. This also removes its materials and attachments. Assignments with expenses or payments cannot be deleted.` : ''} />
    </>
  )
}
