import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  Pencil, Phone, CalendarDays, Briefcase, IndianRupee, CheckCircle2,
  Upload, FileText, Eye, Download, Printer, Camera, X, Wallet, Plus,
  Search, FilterX, UserCheck,
} from 'lucide-react'
import { api, downloadAttachment, openAttachmentPreview } from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, Empty, Modal, Field, Spinner, Progress, Tabs } from '../components/ui'
import FileUpload from '../components/FileUpload'
import PersonAvatar from '../components/PersonAvatar'
import AttendanceCalendar from '../components/AttendanceCalendar'
import { useSettings } from '../settings'
import { inr, fmtDate, statusTone, fileSize, isOverdue, salaryTypeLabel, rateLabel, todayISO } from '../utils'

const CATEGORIES = ['Skilled', 'Unskilled', 'Superviser', 'Other']

export default function LabourDetail() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const { companyName } = useSettings()
  const toast = useToast()
  const [l, setL] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [meta, setMeta] = useState(null)
  const [editOpen, setEditOpen] = useState(false)
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)
  const [serverError, setServerError] = useState('')
  const [tab, setTab] = useState(params.get('tab') === 'pay' ? 'pay' : 'history')
  const [photoBusy, setPhotoBusy] = useState(false)
  const [advanceOpen, setAdvanceOpen] = useState(false)
  const [advanceForm, setAdvanceForm] = useState({ amount: '', advance_date: todayISO(), payment_method: 'Cash', reference_number: '', notes: '' })
  const [advanceFile, setAdvanceFile] = useState(null)
  const [advanceBusy, setAdvanceBusy] = useState(false)
  const [advanceView, setAdvanceView] = useState(null)
  const [advanceFilters, setAdvanceFilters] = useState({ from_date: '', to_date: '', status: '' })
  const advanceKey = useRef('')
  const [historyDraft, setHistoryDraft] = useState({ from_date: '', to_date: '' })
  const [historyFilters, setHistoryFilters] = useState({ from_date: '', to_date: '' })
  const [calOpen, setCalOpen] = useState(false)
  const photoInput = useRef(null)

  const load = useCallback(() => {
    return api.get(`/labourers/${id}`).then(setL).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [id])

  useEffect(() => {
    load()
    api.get('/meta').then(setMeta).catch(() => {})
  }, [load])

  useEffect(() => {
    if (params.get('tab') === 'pay') setTab('pay')
  }, [params])

  const uploadPhoto = async (file) => {
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/jpg', 'image/gif', 'image/webp'].includes(file.type)) {
      toast.error('Photo must be a PNG, JPG, GIF or WEBP image'); return
    }
    if (file.size > 10 * 1024 * 1024) { toast.error('Photo exceeds the 10 MB limit'); return }
    setPhotoBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      await api.upload(`/labourers/${id}/photo`, fd)
      toast.success('Photo updated')
      load()
    } catch (e) { toast.error(e.message) } finally {
      setPhotoBusy(false)
      if (photoInput.current) photoInput.current.value = ''
    }
  }

  const removePhoto = async () => {
    setPhotoBusy(true)
    try {
      await api.del(`/labourers/${id}/photo`)
      toast.success('Photo removed')
      load()
    } catch (e) { toast.error(e.message) } finally { setPhotoBusy(false) }
  }

  const openEdit = () => {
    setForm({
      full_name: l.full_name, mobile: l.mobile, address: l.address, category: l.category,
      salary_type: l.salary_type || 'daily', daily_wage: l.daily_wage || '',
      monthly_salary: l.monthly_salary || '', leave_policy: l.leave_policy || 'fixed',
      overtime_rate: l.overtime_rate || '', joining_date: l.joining_date || '',
      active: l.active, remarks: l.remarks, rate_effective_from: todayISO(), rate_notes: '',
    })
    setServerError('')
    setEditOpen(true)
  }

  const save = async () => {
    if (!form.full_name.trim()) { setServerError('Full name is required'); return }
    setBusy(true); setServerError('')
    try {
      await api.put(`/labourers/${l.id}`, {
        ...form,
        daily_wage: form.salary_type === 'other' ? 0 : Number(form.daily_wage) || 0,
        monthly_salary: form.salary_type === 'other' ? 0 : Number(form.monthly_salary) || 0,
        overtime_rate: form.salary_type === 'other' ? 0 : Number(form.overtime_rate) || 0,
      })
      toast.success('Labourer updated')
      setEditOpen(false); load()
    } catch (e) { setServerError(e.message) } finally { setBusy(false) }
  }

  const advanceStatusLabel = (status) => ({
    open: 'Pending',
    partial: 'Partially Adjusted',
    recovered: 'Fully Adjusted',
    reversed: 'Reversed',
    pending: 'Pending',
    outstanding: 'Outstanding',
  }[status] || status || 'Pending')

  const openAdvance = () => {
    if (!l) return
    advanceKey.current = `${l.id}-${Date.now()}-${Math.random().toString(16).slice(2)}`
    setAdvanceFile(null)
    setAdvanceForm({ amount: '', advance_date: todayISO(), payment_method: 'Cash', reference_number: '', notes: '' })
    setTab('pay')
    setParams({ tab: 'pay' })
    setAdvanceOpen(true)
  }

  useEffect(() => {
    if (!l || params.get('record') !== '1') return
    advanceKey.current = `${l.id}-${Date.now()}-${Math.random().toString(16).slice(2)}`
    setAdvanceFile(null)
    setAdvanceForm({ amount: '', advance_date: todayISO(), payment_method: 'Cash', reference_number: '', notes: '' })
    setTab('pay')
    setAdvanceOpen(true)
    const next = new URLSearchParams(params)
    next.delete('record')
    next.set('tab', 'pay')
    setParams(next, { replace: true })
  }, [l, params, setParams])

  const filteredAdvances = useMemo(() => (l?.advances || []).filter((a) => {
    const workDate = a.advance_date || ''
    if (advanceFilters.from_date && workDate < advanceFilters.from_date) return false
    if (advanceFilters.to_date && workDate > advanceFilters.to_date) return false
    if (advanceFilters.status && a.status !== advanceFilters.status) return false
    return true
  }), [l, advanceFilters])

  const filteredHistory = useMemo(() => (l?.history || []).filter((h) => {
    const workDate = h.work_date || ''
    if (historyFilters.from_date && workDate < historyFilters.from_date) return false
    if (historyFilters.to_date && workDate > historyFilters.to_date) return false
    return true
  }), [l, historyFilters])

  if (loading) return <Loading label="Loading labourer profile..." />
  if (error || !l) return <div className="alert alert-danger">{error || 'Labourer not found'}</div>

  const completed = l.history.filter((h) => h.status === 'Completed')
  const activeWork = l.history.filter((h) => ['In Progress', 'Not Started', 'On Hold'].includes(h.status))
  const totalEarned = l.history.reduce((s, h) => s + (h.labour_actual || 0), 0)

  return (
    <>
      <div className="breadcrumb no-print">
        <Link to="/labourers">Labourers</Link><span>/</span><span>{l.full_name}</span>
      </div>

      <div className="print-head">
        <h2>{l.full_name} — {l.labour_code}</h2>
        <p>{companyName} · Work history statement</p>
      </div>

      <div className="detail-hero">
        <div style={{ display: 'flex', gap: 16, alignItems: 'flex-start' }}>
          <div className="profile-photo-wrap">
            <PersonAvatar name={l.full_name} photoUrl={l.photo_url} size={58} radius={14}
              className="profile-photo" />
            <button type="button" className="photo-badge no-print" title={l.photo_url ? 'Change photo' : 'Upload photo'}
              onClick={() => photoInput.current?.click()} disabled={photoBusy}>
              {photoBusy ? <Spinner size={12} /> : <Camera size={13} />}
            </button>
            {l.photo_url && (
              <button type="button" className="photo-badge photo-badge-danger no-print" title="Remove photo"
                onClick={removePhoto} disabled={photoBusy}><X size={12} /></button>
            )}
            <input ref={photoInput} type="file" accept="image/png,image/jpeg,image/jpg,image/gif,image/webp"
              style={{ display: 'none' }} onChange={(e) => uploadPhoto(e.target.files?.[0])} />
          </div>
          <div>
            <div className="code">{l.labour_code}</div>
            <h1>{l.full_name}</h1>
            <div className="detail-meta">
              <Badge tone={l.active ? 'success' : 'neutral'} dot>{l.active ? 'Active' : 'Inactive'}</Badge>
              <Badge tone="primary">{l.category}</Badge>
              <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <Phone size={13} /> {l.mobile || 'No mobile'}
              </span>
              <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <CalendarDays size={13} /> Joined {fmtDate(l.joining_date)}
              </span>
            </div>
          </div>
        </div>
        <div className="page-actions no-print">
          <button className="btn btn-ghost" onClick={() => setCalOpen(true)}><CalendarDays size={15} /> Attendance</button>
          <button className="btn btn-primary" onClick={openAdvance}><Wallet size={15} /> Record Advance</button>
          <button className="btn btn-ghost" onClick={() => window.print()}><Printer size={15} /> Print history</button>
          <button className="btn btn-ghost" onClick={openEdit}><Pencil size={15} /> Edit profile</button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">{salaryTypeLabel(l.salary_type)}</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{rateLabel(l)}</div>
          <div className="stat-foot"><span className="stat-sub">{l.salary_type === 'monthly' ? (l.leave_policy === 'pro_rata' ? 'Pro-rata by payable days' : 'Fixed monthly salary') : l.salary_type === 'other' ? 'Paid from assignment quantity × rate' : 'Paid from payable-day records'}</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">This month attendance</span><span className="stat-icon"><UserCheck size={17} /></span></div>
          <div className="stat-value">{l.stats?.present_days ?? l.attendance?.present_days ?? 0}</div>
          <div className="stat-foot"><span className="stat-sub">{l.stats?.absent_days ?? 0} absent · {l.stats?.unmarked_days ?? 0} not marked</span></div>
        </div>
        <div className="stat-card stat-success" style={{ cursor: 'pointer' }} onClick={() => { setTab('pay'); setParams({ tab: 'pay' }) }}>
          <div className="stat-top"><span className="stat-label">Remaining advance</span><span className="stat-icon"><Wallet size={17} /></span></div>
          <div className="stat-value">{inr(l.advance_outstanding || l.stats?.advance_outstanding)}</div>
          <div className="stat-foot"><span className="stat-sub">Click to open Pay & Advances</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Labour paid</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{inr(totalEarned)}</div>
          <div className="stat-foot"><span className="stat-sub">Recorded actual labour cost</span></div>
        </div>
      </div>

      <div className="grid-1-2" style={{ marginBottom: 16 }}>
        <Card>
          <div className="card-head"><h3>Personal information</h3></div>
          <div className="card-body">
            <div className="kv-grid">
              <div className="kv"><span className="kv-label">Labour ID</span><span className="kv-value mono">{l.labour_code}</span></div>
              <div className="kv"><span className="kv-label">Category</span><span className="kv-value">{l.category}</span></div>
              <div className="kv"><span className="kv-label">Mobile</span><span className="kv-value">{l.mobile || '—'}</span></div>
              <div className="kv"><span className="kv-label">Joining date</span><span className="kv-value">{fmtDate(l.joining_date)}</span></div>
              <div className="kv"><span className="kv-label">Status</span><span className="kv-value">{l.active ? 'Active' : 'Inactive'}</span></div>
              <div className="kv"><span className="kv-label">Salary type</span><span className="kv-value">{salaryTypeLabel(l.salary_type)}</span></div>
              <div className="kv"><span className="kv-label">Current rate</span><span className="kv-value money">{rateLabel(l)}</span></div>
              {l.salary_type === 'monthly' && (
                <div className="kv"><span className="kv-label">Leave policy</span><span className="kv-value">{l.leave_policy === 'pro_rata' ? 'Pro-rata by payable days' : 'Fixed monthly'}</span></div>
              )}
              {l.salary_type !== 'other' && (
                <div className="kv"><span className="kv-label">Overtime rate</span><span className="kv-value money">{inr(l.overtime_rate)}</span></div>
              )}
            </div>
            <div className="divider" />
            <div className="kv"><span className="kv-label">Address</span>
              <span className="kv-value" style={{ fontWeight: 400 }}>{l.address || 'No address recorded.'}</span></div>
            <div className="divider" />
            <div className="kv"><span className="kv-label">Remarks</span>
              <span className="kv-value" style={{ fontWeight: 400 }}>{l.remarks || 'No remarks.'}</span></div>
          </div>
        </Card>

        <Card>
          <div className="card-head"><h3>Current workload</h3><Badge tone="info">{activeWork.length} active</Badge></div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
            {activeWork.length === 0 && <p className="muted small">No active assignments. Labourer is available.</p>}
            {activeWork.slice(0, 5).map((h) => (
              <div key={h.id} onClick={() => navigate(`/assignments/${h.id}`)} style={{ cursor: 'pointer' }}>
                <div className="flex-between" style={{ marginBottom: 5 }}>
                  <div className="cell-main">
                    <strong style={{ fontWeight: 550 }}>{h.project_description}</strong>
                    <small className="mono">{h.assignment_code} · {fmtDate(h.work_date)}</small>
                  </div>
                  <Badge tone={statusTone(h.status)} dot>{h.status}</Badge>
                </div>
                {isOverdue(h) && <Badge tone="danger">Overdue since {fmtDate(h.expected_completion)}</Badge>}
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="no-print">
        <Tabs active={tab} onChange={(key) => { setTab(key); setParams(key === 'pay' ? { tab: 'pay' } : {}) }} tabs={[
          { key: 'history', label: 'Work history', count: l.history.length },
          { key: 'pay', label: 'Pay & Advances', count: (l.advances || []).length },
          { key: 'files', label: 'Documents', count: l.attachments.length },
        ]} />

        {tab === 'history' && (
          <>
            <div className="toolbar">
              <label className="filter-date">
                <span>From date</span>
                <input type="date" className="input" value={historyDraft.from_date}
                  onChange={(e) => setHistoryDraft({ ...historyDraft, from_date: e.target.value })} />
              </label>
              <label className="filter-date">
                <span>To date</span>
                <input type="date" className="input" value={historyDraft.to_date}
                  onChange={(e) => setHistoryDraft({ ...historyDraft, to_date: e.target.value })} />
              </label>
              <button className="btn btn-primary btn-sm" onClick={() => setHistoryFilters({ ...historyDraft })}>
                <Search size={13} /> Search
              </button>
              <button className="btn btn-ghost btn-sm" onClick={() => {
                setHistoryDraft({ from_date: '', to_date: '' })
                setHistoryFilters({ from_date: '', to_date: '' })
              }}>
                <FilterX size={13} /> Reset
              </button>
            </div>
            <p className="field-hint" style={{ padding: '0 16px 10px' }}>Filter by assignment work date. Inclusive of From and To dates.</p>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Assignment</th><th>Work date</th><th>Work / site</th><th>Division / order</th>
                  <th>Status</th><th>Attendance</th><th className="num">Days</th></tr></thead>
                <tbody>
                  {filteredHistory.map((h) => (
                    <tr key={h.id} className="clickable" onClick={() => navigate(`/assignments/${h.id}`)}>
                      <td><strong className="mono">{h.assignment_code}</strong></td>
                      <td className="nowrap">{fmtDate(h.work_date)}</td>
                      <td><div className="cell-main">
                        <strong style={{ fontWeight: 500, whiteSpace: 'normal' }}>{h.project_description}</strong>
                        <small>{h.site_location}</small>
                      </div></td>
                      <td><div className="cell-main">
                        <strong style={{ fontWeight: 500 }}>{h.division_name || '—'}</strong>
                        <small className="mono">{h.order_number || 'Adhoc'}</small>
                      </div></td>
                      <td><Badge tone={statusTone(h.status)} dot>{h.status}</Badge></td>
                      <td><Badge tone={statusTone((h.labour_allocations || []).find((r) => r.labourer_id === l.id)?.attendance_status || 'Not Marked')}>
                        {(h.labour_allocations || []).find((r) => r.labourer_id === l.id)?.attendance_status || 'Not Marked'}
                      </Badge></td>
                      <td className="num">{(h.labour_allocations || []).find((r) => r.labourer_id === l.id)?.actual_days ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {l.history.length === 0 && <Empty icon={Briefcase} title="No work history"
                message="Assign this labourer to daily work to build their history." />}
              {l.history.length > 0 && filteredHistory.length === 0 && (
                <Empty icon={Briefcase} title="No assignments in this date range"
                  message="Adjust the From and To dates, or reset the filter to see all work history." />
              )}
            </div>
          </>
        )}

        {tab === 'pay' && (
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div className="flex-between">
              <div>
                <h3 style={{ fontSize: 14 }}>Advances</h3>
                <p className="muted small">Independent of salary type. Recovery is capped at outstanding and posted on salary settlement finalize.</p>
              </div>
              <button className="btn btn-primary btn-sm" onClick={openAdvance}>
                <Plus size={14} /> Record Advance
              </button>
            </div>
            <div className="stats-grid">
              <div className="stat-card stat-info">
                <div className="stat-top"><span className="stat-label">Total advances given</span></div>
                <div className="stat-value">{inr(l.advance_summary?.total_given)}</div>
              </div>
              <div className="stat-card stat-success">
                 <div className="stat-top"><span className="stat-label">Total adjusted</span></div>
                 <div className="stat-value">{inr(l.advance_summary?.total_recovered)}</div>
               </div>
               <div className="stat-card stat-warn">
                 <div className="stat-top"><span className="stat-label">Remaining advance</span></div>
                <div className="stat-value">{inr(l.advance_summary?.total_outstanding || l.advance_outstanding)}</div>
              </div>
            </div>
            <div className="toolbar">
              <label className="filter-date">
                <span>From date</span>
                <input type="date" className="input" value={advanceFilters.from_date}
                  onChange={(e) => setAdvanceFilters({ ...advanceFilters, from_date: e.target.value })} />
              </label>
              <label className="filter-date">
                <span>To date</span>
                <input type="date" className="input" value={advanceFilters.to_date}
                  onChange={(e) => setAdvanceFilters({ ...advanceFilters, to_date: e.target.value })} />
              </label>
              <select className="select" value={advanceFilters.status} onChange={(e) => setAdvanceFilters({ ...advanceFilters, status: e.target.value })}>
                <option value="">All statuses</option>
                <option value="open">Pending</option>
                <option value="partial">Partially Adjusted</option>
                <option value="recovered">Fully Adjusted</option>
                <option value="reversed">Reversed</option>
              </select>
              <button className="btn btn-ghost btn-sm" onClick={() => setAdvanceFilters({ from_date: '', to_date: '', status: '' })}>
                <FilterX size={13} /> Reset
              </button>
            </div>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Advance ID</th><th>Date</th><th className="num">Amount</th><th className="num">Adjusted</th>
                  <th className="num">Remaining</th><th>Payment Method</th><th>Status</th><th>Remarks</th><th></th></tr></thead>
                <tbody>
                  {filteredAdvances.map((a) => (
                    <tr key={a.id}>
                      <td className="mono">{a.advance_code || `ADV-${String(a.id).padStart(4, '0')}`}</td>
                      <td className="nowrap">{fmtDate(a.advance_date)}</td>
                      <td className="num">{inr(a.amount)}</td>
                      <td className="num">{inr(a.recovered)}</td>
                      <td className="num"><strong>{inr(a.outstanding)}</strong></td>
                      <td>{a.payment_method || 'Cash'}</td>
                      <td><Badge tone={statusTone(a.status)}>{a.status_label || advanceStatusLabel(a.status)}</Badge></td>
                      <td>{a.notes || '—'}</td>
                      <td>
                        <button className="icon-btn" title="View details" onClick={() => setAdvanceView(a)}><Eye size={15} /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {(l.advances || []).length === 0 && (
                <Empty icon={Wallet} title="No advances"
                  message="Record an advance any time. Remaining advance is adjusted from salary and carried forward if it exceeds net pay."
                  action={<button className="btn btn-primary btn-sm" onClick={openAdvance}><Plus size={14} /> Record Advance</button>} />
              )}
              {(l.advances || []).length > 0 && filteredAdvances.length === 0 && (
                <Empty icon={Wallet} title="No advances in this filter" message="Adjust the date range or recovery status." />
              )}
            </div>
          </div>
        )}

        {tab === 'files' && (
          <div className="card-body">
            <FileUpload labourerId={l.id} categories={['Other', 'Work Order', 'Completion Report']} onUploaded={load} />
            <div className="divider" />
            {l.attachments.length === 0 ? <Empty icon={Upload} title="No documents"
              message="Upload ID proof, certificates or other documents for this labourer." /> : (
              <div className="file-grid">
                {l.attachments.map((f) => (
                  <div key={f.id} className="file-card">
                    <div className="file-thumb">
                      {f.mime_type?.includes('pdf') ? <FileText size={30} className="pdf-icon" /> :
                        <img src={`/api/attachments/${f.id}/preview?token=${encodeURIComponent(localStorage.getItem('sep_token') || '')}`} alt={f.original_name} loading="lazy" />}
                      <span className="cat-tag">{f.category}</span>
                    </div>
                    <div className="file-info"><strong>{f.original_name}</strong>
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

      <Modal open={editOpen} onClose={() => setEditOpen(false)} title="Edit labourer"
        footer={<>
          <button className="btn btn-ghost" onClick={() => setEditOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={15} /> : 'Save changes'}</button>
        </>}>
        {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
        {form && (
          <div className="form-grid">
            <Field label="Full name" required>
              <input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </Field>
            <Field label="Mobile number">
              <input className="input" value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} />
            </Field>
            <Field label="Category">
              <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Salary type" required>
              <select className="select" value={form.salary_type} onChange={(e) => setForm({ ...form, salary_type: e.target.value, daily_wage: e.target.value === 'other' ? '' : form.daily_wage, monthly_salary: e.target.value === 'other' ? '' : form.monthly_salary, overtime_rate: e.target.value === 'other' ? '' : form.overtime_rate })}>
                <option value="daily">Daily Wage</option>
                <option value="monthly">Monthly Salary</option>
                <option value="other">Other</option>
              </select>
            </Field>
            {form.salary_type === 'daily' && (
              <Field label="Daily wage (₹)" required>
                <input type="number" min="0" className="input" value={form.daily_wage} onChange={(e) => setForm({ ...form, daily_wage: e.target.value })} />
              </Field>
            )}
            {form.salary_type === 'monthly' && (
              <Field label="Monthly salary (₹)" required>
                <input type="number" min="0" className="input" value={form.monthly_salary} onChange={(e) => setForm({ ...form, monthly_salary: e.target.value })} />
              </Field>
            )}
            {form.salary_type === 'other' && (
              <Field label="Pay basis" hint="Paid from assignment quantity × rate. No daily wage or monthly salary.">
                <input className="input" value="Assignment quantity × rate" readOnly />
              </Field>
            )}
            {form.salary_type === 'monthly' && (
              <Field label="Leave / attendance policy">
                <select className="select" value={form.leave_policy} onChange={(e) => setForm({ ...form, leave_policy: e.target.value })}>
                  <option value="fixed">Fixed monthly (do not multiply by attendance)</option>
                  <option value="pro_rata">Pro-rata by payable days</option>
                </select>
              </Field>
            )}
            {form.salary_type !== 'other' && (
              <Field label="Overtime rate / day (₹)">
                <input type="number" min="0" className="input" value={form.overtime_rate} onChange={(e) => setForm({ ...form, overtime_rate: e.target.value })} />
              </Field>
            )}
            <Field label="Rate effective from" hint="Earlier months keep the previous rate">
              <input type="date" className="input" value={form.rate_effective_from} onChange={(e) => setForm({ ...form, rate_effective_from: e.target.value })} />
            </Field>
            <Field label="Joining date">
              <input type="date" className="input" value={form.joining_date} onChange={(e) => setForm({ ...form, joining_date: e.target.value })} />
            </Field>
            <div className="field">
              <span className="field-label">Status</span>
              <label className="checkbox-row" style={{ height: 36 }}>
                <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />
                Active labourer
              </label>
            </div>
            <Field label="Address" className="span-2">
              <textarea className="textarea" style={{ minHeight: 60 }} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
            </Field>
            <Field label="Remarks" className="span-2">
              <input className="input" value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
            </Field>
          </div>
        )}
      </Modal>

      <Modal open={calOpen} onClose={() => setCalOpen(false)} title={`${l.full_name} attendance`}
        subtitle={`${l.labour_code} · click a day to mark Present, Absent or Not Marked`} size="lg"
        footer={<button className="btn btn-primary" onClick={() => setCalOpen(false)}>Close</button>}>
        <AttendanceCalendar labourerId={l.id} labourer={l} onChanged={() => load()} />
      </Modal>

      <Modal open={advanceOpen} onClose={() => setAdvanceOpen(false)} title="Record Advance"
        subtitle="Advances are independent of salary type and recovered on monthly settlement."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setAdvanceOpen(false)}>Cancel</button>
          <button className="btn btn-primary" disabled={advanceBusy} onClick={async () => {
            if (!(Number(advanceForm.amount) > 0)) { toast.error('Advance amount must be greater than zero'); return }
            if (!advanceForm.advance_date) { toast.error('Advance date is required'); return }
            if (['Bank Transfer', 'UPI'].includes(advanceForm.payment_method) && !(advanceForm.reference_number || '').trim()) {
              toast.error('Transaction / reference number is required for digital payments'); return
            }
            setAdvanceBusy(true)
            try {
              const saved = await api.post(`/labourers/${l.id}/advances`, {
                ...advanceForm,
                amount: Number(advanceForm.amount),
                idempotency_key: advanceKey.current,
              })
              if (advanceFile && saved?.id) {
                const fd = new FormData()
                fd.append('file', advanceFile)
                fd.append('category', 'Other')
                fd.append('advance_id', saved.id)
                fd.append('labourer_id', l.id)
                await api.upload('/attachments', fd)
              }
              toast.success(saved.reused ? 'Advance already recorded' : `Advance ${saved.advance_code || ''} saved`)
              setAdvanceOpen(false); setAdvanceFile(null); load()
            } catch (e) { toast.error(e.message) } finally { setAdvanceBusy(false) }
          }}>{advanceBusy ? <Spinner size={15} /> : 'Save Advance'}</button>
        </>}>
        <div className="form-grid">
          <Field label="Labour name">
            <input className="input" value={l.full_name} disabled />
          </Field>
          <Field label="Advance date" required>
            <input type="date" className="input" value={advanceForm.advance_date} onChange={(e) => setAdvanceForm({ ...advanceForm, advance_date: e.target.value })} />
          </Field>
          <Field label="Advance amount (₹)" required>
            <input type="number" min="0" className="input" value={advanceForm.amount} onChange={(e) => setAdvanceForm({ ...advanceForm, amount: e.target.value })} />
          </Field>
          <Field label="Payment method">
            <select className="select" value={advanceForm.payment_method} onChange={(e) => setAdvanceForm({ ...advanceForm, payment_method: e.target.value })}>
              {['Cash', 'Bank Transfer', 'UPI', 'Other'].map((m) => <option key={m}>{m}</option>)}
            </select>
          </Field>
          <Field label="Transaction / reference number" hint={['Bank Transfer', 'UPI'].includes(advanceForm.payment_method) ? 'Required for digital payments' : 'Optional'}>
            <input className="input" value={advanceForm.reference_number} onChange={(e) => setAdvanceForm({ ...advanceForm, reference_number: e.target.value })} placeholder="UPI ref or bank UTR" />
          </Field>
          <Field label="Purpose / remarks" className="span-2">
            <input className="input" value={advanceForm.notes} onChange={(e) => setAdvanceForm({ ...advanceForm, notes: e.target.value })} placeholder="Reason for advance" />
          </Field>
          <Field label="Attachment" className="span-2" hint="Optional receipt or supporting document">
            <input type="file" className="input" accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.xlsx,.xls"
              onChange={(e) => setAdvanceFile(e.target.files?.[0] || null)} />
          </Field>
        </div>
      </Modal>

      <Modal open={!!advanceView} onClose={() => setAdvanceView(null)} title={advanceView ? `${advanceView.advance_code || 'Advance'} details` : ''}
        subtitle={advanceView ? `${l.full_name} · ${fmtDate(advanceView.advance_date)}` : ''} size="lg"
        footer={<button className="btn btn-ghost" onClick={() => setAdvanceView(null)}>Close</button>}>
        {advanceView && (
          <div className="kv-grid">
            <div className="kv"><span className="kv-label">Advance ID</span><span className="kv-value mono">{advanceView.advance_code}</span></div>
            <div className="kv"><span className="kv-label">Status</span><span className="kv-value">{advanceView.status_label || advanceStatusLabel(advanceView.status)}</span></div>
            <div className="kv"><span className="kv-label">Amount</span><span className="kv-value money">{inr(advanceView.amount)}</span></div>
            <div className="kv"><span className="kv-label">Adjusted</span><span className="kv-value money">{inr(advanceView.recovered)}</span></div>
            <div className="kv"><span className="kv-label">Remaining</span><span className="kv-value money">{inr(advanceView.outstanding)}</span></div>
            <div className="kv"><span className="kv-label">Payment method</span><span className="kv-value">{advanceView.payment_method || 'Cash'}</span></div>
            <div className="kv"><span className="kv-label">Reference</span><span className="kv-value">{advanceView.reference_number || '—'}</span></div>
            <div className="kv"><span className="kv-label">Recorded by</span><span className="kv-value">{advanceView.created_by || '—'}</span></div>
            <div className="kv span-2"><span className="kv-label">Remarks</span><span className="kv-value">{advanceView.notes || '—'}</span></div>
            {(advanceView.recoveries || []).length > 0 && (
              <div className="span-2">
                <div className="divider" />
                <p className="small muted" style={{ marginBottom: 8 }}>Recovery history</p>
                {(advanceView.recoveries || []).map((r) => (
                  <div key={r.id} className="flex-between" style={{ marginBottom: 6 }}>
                    <span>{inr(r.amount)} · {r.settlement_month || 'Settlement'} {r.reversed_at ? '(reversed)' : ''}</span>
                    <span className="small muted">{r.created_by || 'admin'}{r.reversal_reason ? ` · ${r.reversal_reason}` : ''}</span>
                  </div>
                ))}
              </div>
            )}
            {(advanceView.attachments || []).length > 0 && (
              <div className="span-2">
                <div className="divider" />
                <p className="small muted" style={{ marginBottom: 8 }}>Attachments</p>
                {advanceView.attachments.map((f) => (
                  <div key={f.id} className="flex-between" style={{ marginBottom: 6 }}>
                    <span>{f.original_name}</span>
                    <button className="btn btn-ghost btn-sm" onClick={() => openAttachmentPreview(f.id)}><Eye size={13} /> View</button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </>
  )
}
