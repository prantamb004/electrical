import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Plus, Pencil, Trash2, Receipt, IndianRupee, Wallet, TrendingDown, Paperclip,
  Download, ArrowUpDown, Eye,
} from 'lucide-react'
import { api, downloadAttachment, openAttachmentPreview } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, Modal, Field, Spinner,
  ConfirmDialog, Tabs, Tabs as T,
} from '../components/ui'
import { inr, fmtDate, todayISO, monthStart, statusTone, siteLabel } from '../utils'
import { OrgSiteFilters } from '../components/OrgSiteFields'

const CATEGORIES = ['Labour', 'Material', 'Transportation', 'Equipment Rental', 'Tools', 'Food & Accommodation', 'Miscellaneous']
const METHODS = ['Cash', 'UPI', 'Bank Transfer', 'Cheque', 'Credit']

export default function Expenses() {
  const [rows, setRows] = useState([])
  const [totals, setTotals] = useState({ estimated: 0, actual: 0, paid: 0 })
  const [loading, setLoading] = useState(true)
  const [meta, setMeta] = useState(null)
  const [divisions, setDivisions] = useState([])
  const [orders, setOrders] = useState([])
  const [assignments, setAssignments] = useState([])
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [paymentMethod, setPaymentMethod] = useState('')
  const [orgFilters, setOrgFilters] = useState({ division_id: '', supply_id: '', substation_id: '' })
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(15)
  const [sort, setSort] = useState({ key: 'expense_date', dir: 'desc' })
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(null)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const toast = useToast()
  const navigate = useNavigate()

  const load = () => {
    setLoading(true)
    const qs = new URLSearchParams()
    if (category) qs.set('category', category)
    if (orgFilters.division_id) qs.set('division_id', orgFilters.division_id)
    if (orgFilters.supply_id) qs.set('supply_id', orgFilters.supply_id)
    if (orgFilters.substation_id) qs.set('substation_id', orgFilters.substation_id)
    if (fromDate) qs.set('from_date', fromDate)
    if (toDate) qs.set('to_date', toDate)
    if (paymentMethod) qs.set('payment_method', paymentMethod)
    if (search) qs.set('search', search)
    api.get(`/expenses?${qs}`)
      .then((d) => { setRows(d.items); setTotals(d.totals) })
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    Promise.all([api.get('/meta'), api.get('/divisions'), api.get('/orders'), api.get('/assignments')])
      .then(([m, d, o, a]) => { setMeta(m); setDivisions(d); setOrders(o); setAssignments(a) })
      .catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const t = setTimeout(load, 220)
    return () => clearTimeout(t)
  }, [category, orgFilters, fromDate, toDate, paymentMethod, search]) // eslint-disable-line react-hooks/exhaustive-deps

  const openForm = (e) => {
    setEditing(e || null)
    setErrors({}); setServerError('')
    setForm(e ? {
      expense_date: e.expense_date, category: e.category, description: e.description,
      estimated_amount: e.estimated_amount, actual_amount: e.actual_amount,
      paid_amount: e.paid_amount, payment_method: e.payment_method, notes: e.notes,
      assignment_id: e.assignment_id || '', order_id: e.order_id || '', division_id: e.division_id || '',
    } : {
      expense_date: todayISO(), category: 'Material', description: '', estimated_amount: '',
      actual_amount: '', paid_amount: '', payment_method: 'Cash', notes: '',
      assignment_id: '', order_id: '', division_id: '',
    })
    setOpen(true)
  }

  const save = async () => {
    const err = {}
    if (!form.description.trim()) err.description = 'Description is required'
    if (Number(form.actual_amount) < 0) err.actual_amount = 'Amount cannot be negative'
    if (!form.expense_date) err.expense_date = 'Expense date is required'
    if (Number(form.paid_amount) > Number(form.actual_amount)) err.paid_amount = 'Paid cannot exceed actual amount'
    setErrors(err)
    if (Object.keys(err).length) return
    setBusy(true); setServerError('')
    try {
      const payload = {
        ...form, assignment_id: form.assignment_id || null, order_id: form.order_id || null,
        division_id: form.division_id || null,
        estimated_amount: Number(form.estimated_amount) || 0,
        actual_amount: Number(form.actual_amount) || 0,
        paid_amount: Number(form.paid_amount) || 0,
      }
      if (editing) await api.put(`/expenses/${editing.id}`, payload)
      else await api.post('/expenses', payload)
      toast.success(editing ? 'Expense updated' : 'Expense recorded')
      setOpen(false); load()
    } catch (e) { setServerError(e.message) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/expenses/${deleting.id}`)
      toast.success('Expense removed'); setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const filtered = useMemo(() => {
    let out = [...rows]
    out.sort((a, b) => {
      const av = a[sort.key]; const bv = b[sort.key]
      if (typeof av === 'string') return sort.dir === 'asc' ? av.localeCompare(bv || '') : (bv || '').localeCompare(av)
      return sort.dir === 'asc' ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
    })
    return out
  }, [rows, sort])

  useEffect(() => { setPage(1) }, [category, orgFilters, fromDate, toDate, paymentMethod, search])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))
  const clearFilters = () => {
    setSearch(''); setCategory(''); setOrgFilters({ division_id: '', supply_id: '', substation_id: '' }); setFromDate(''); setToDate(''); setPaymentMethod('')
  }
  const balance = totals.actual - totals.paid

  return (
    <>
      <div className="page-head">
        <div><h1>Cost & Expense Management</h1><p>Record labour, material, transport and other costs with payment tracking.</p></div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => openForm(null)}><Plus size={16} /> Record expense</button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Estimated expenses</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totals.estimated)}</div>
          <div className="stat-foot"><span className="stat-sub">{filtered.length} expense records</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Actual incurred</span><span className="stat-icon"><Receipt size={17} /></span></div>
          <div className="stat-value">{inr(totals.actual)}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.estimated ? Math.round((totals.actual / totals.estimated) * 100) : 0}% of estimate</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Payments made</span><span className="stat-icon"><Wallet size={17} /></span></div>
          <div className="stat-value">{inr(totals.paid)}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.actual ? Math.round((totals.paid / totals.actual) * 100) : 0}% settled</span></div>
        </div>
        <div className={`stat-card ${balance > 0 ? 'stat-danger' : 'stat-success'}`}>
          <div className="stat-top"><span className="stat-label">Outstanding balance</span><span className="stat-icon"><TrendingDown size={17} /></span></div>
          <div className="stat-value">{inr(balance)}</div>
          <div className="stat-foot"><span className="stat-sub">{balance > 0 ? 'Still to be paid' : 'Fully settled'}</span></div>
        </div>
      </div>

      <Card>
        <Tabs active={category} onChange={setCategory} tabs={[
          { key: '', label: 'All categories' },
          ...CATEGORIES.map((c) => ({ key: c, label: c })),
        ]} />
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search description or notes..." />
          <OrgSiteFilters filters={orgFilters} setFilters={setOrgFilters} divisions={divisions} />
          <select className="select" value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}>
            <option value="">All payment methods</option>
            {METHODS.map((m) => <option key={m}>{m}</option>)}
          </select>
          <input type="date" className="input" style={{ width: 148 }} value={fromDate} onChange={(e) => setFromDate(e.target.value)} title="From date" />
          <input type="date" className="input" style={{ width: 148 }} value={toDate} onChange={(e) => setToDate(e.target.value)} title="To date" />
          <button className="btn btn-ghost btn-sm" onClick={clearFilters}>Clear</button>
          <button className="btn btn-ghost btn-sm" onClick={() => { setFromDate(monthStart()); setToDate(todayISO()) }}>This month</button>
        </div>

        {loading ? <Loading label="Loading expenses..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr>
                  <th className="sortable" onClick={() => toggleSort('expense_date')}>Date <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('category')}>Category</th>
                  <th>Description</th>
                  <th>Linked to</th>
                  <th>Division</th>
                  <th className="sortable num" onClick={() => toggleSort('estimated_amount')}>Estimated</th>
                  <th className="sortable num" onClick={() => toggleSort('actual_amount')}>Actual</th>
                  <th className="num">Paid</th>
                  <th>Method</th>
                  <th></th>
                </tr></thead>
                <tbody>
                  {paged.map((e) => (
                    <tr key={e.id}>
                      <td className="nowrap">{fmtDate(e.expense_date)}</td>
                      <td><Badge tone={e.category === 'Labour' ? 'info' : e.category === 'Material' ? 'violet' : e.category === 'Transportation' ? 'warn' : 'neutral'}>{e.category}</Badge></td>
                      <td style={{ maxWidth: 230 }}>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 500, whiteSpace: 'normal' }}>{e.description}</strong>
                          {e.notes && <small>{e.notes}</small>}
                        </div>
                      </td>
                      <td>
                        {e.assignment_id ? (
                          <button className="btn-link mono" onClick={() => navigate(`/assignments/${e.assignment_id}`)}>{e.assignment_code}</button>
                        ) : e.order_number ? <span className="mono small">{e.order_number}</span> : <span className="muted small">General</span>}
                      </td>
                      <td className="small">{e.division_name || '—'}<div className="muted">{siteLabel(e)}</div></td>
                      <td className="num">{inr(e.estimated_amount)}</td>
                      <td className="num"><strong>{inr(e.actual_amount)}</strong></td>
                      <td className="num">{inr(e.paid_amount)}</td>
                      <td className="small">{e.payment_method}</td>
                      <td><div className="cell-actions">
                        {e.attachment_count > 0 && <span className="small muted" style={{ display: 'flex', alignItems: 'center', gap: 2 }}><Paperclip size={12} />{e.attachment_count}</span>}
                        <button className="icon-btn" title="Edit" onClick={() => openForm(e)}><Pencil size={14} /></button>
                        <button className="icon-btn" title="Delete" onClick={() => setDeleting(e)}><Trash2 size={14} /></button>
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && <Empty icon={Receipt} title="No expenses recorded"
                message="Record labour payments, purchases, transport and other costs."
                action={<button className="btn btn-primary btn-sm" onClick={() => openForm(null)}><Plus size={14} /> Record expense</button>} />}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} size="lg"
        title={editing ? 'Edit expense' : 'Record expense'}
        subtitle="Keep estimates, incurred amounts and payments separate."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>
            {busy ? <Spinner size={15} /> : editing ? 'Save changes' : 'Record expense'}
          </button>
        </>}>
        {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
        {form && (
          <div className="form-grid cols-3">
            <Field label="Expense date" required error={errors.expense_date}>
              <input type="date" className={`input ${errors.expense_date ? 'invalid' : ''}`} value={form.expense_date}
                onChange={(e) => setForm({ ...form, expense_date: e.target.value })} />
            </Field>
            <Field label="Category">
              <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Payment method">
              <select className="select" value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })}>
                {METHODS.map((m) => <option key={m}>{m}</option>)}
              </select>
            </Field>
            <Field label="Description" required className="span-3" error={errors.description}>
              <input className={`input ${errors.description ? 'invalid' : ''}`} value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder="What was this expense for?" />
            </Field>
            <Field label="Link to assignment" className="span-2" hint="Linking auto-fills order and division">
              <select className="select" value={form.assignment_id} onChange={(e) => {
                const a = assignments.find((x) => String(x.id) === e.target.value)
                setForm({ ...form, assignment_id: e.target.value, order_id: a?.order_id || form.order_id, division_id: a?.division_id || form.division_id })
              }}>
                <option value="">Not linked to an assignment</option>
                {assignments.slice(0, 200).map((a) => <option key={a.id} value={a.id}>{a.assignment_code} — {a.project_description}</option>)}
              </select>
            </Field>
            <Field label="Division">
              <select className="select" value={form.division_id} onChange={(e) => setForm({ ...form, division_id: e.target.value })}>
                <option value="">No division</option>
                {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </Field>
            <Field label="Estimated amount (₹)">
              <input type="number" min="0" className="input" value={form.estimated_amount}
                onChange={(e) => setForm({ ...form, estimated_amount: e.target.value })} />
            </Field>
            <Field label="Actual incurred (₹)" error={errors.actual_amount}>
              <input type="number" min="0" className={`input ${errors.actual_amount ? 'invalid' : ''}`} value={form.actual_amount}
                onChange={(e) => setForm({ ...form, actual_amount: e.target.value })} />
            </Field>
            <Field label="Paid amount (₹)" error={errors.paid_amount}>
              <input type="number" min="0" className={`input ${errors.paid_amount ? 'invalid' : ''}`} value={form.paid_amount}
                onChange={(e) => setForm({ ...form, paid_amount: e.target.value })} />
            </Field>
            <Field label="Notes" className="span-3">
              <textarea className="textarea" style={{ minHeight: 60 }} value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
                placeholder="Invoice number, vendor, payment reference..." />
            </Field>
          </div>
        )}
      </Modal>

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete expense?" message={deleting ? `${deleting.description} — ${inr(deleting.actual_amount)} will be removed.` : ''} />
    </>
  )
}
