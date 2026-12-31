import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, Eye, Pencil, Trash2, Users, UserCheck, Camera, X, CalendarDays, User, Wallet } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, Modal, Field, Spinner,
  ConfirmDialog, Tabs,
} from '../components/ui'
import PersonAvatar from '../components/PersonAvatar'
import AttendanceCalendar from '../components/AttendanceCalendar'
import { inr, fmtDate, todayISO, salaryTypeLabel, rateLabel } from '../utils'
import DateInput from '../components/DateInput'

const CATEGORIES = ['Skilled', 'Unskilled', 'Supervisor', 'Other']
const blank = {
  full_name: '', mobile: '', address: '', category: 'Skilled', salary_type: 'daily',
  daily_wage: '', monthly_salary: '', leave_policy: 'fixed', overtime_rate: '',
  joining_date: todayISO(), active: true, remarks: '',
}

export default function Labourers() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [activeTab, setActiveTab] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [form, setForm] = useState(blank)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [photoFile, setPhotoFile] = useState(null)
  const [photoPreview, setPhotoPreview] = useState('')
  const [calendarLabourer, setCalendarLabourer] = useState(null)
  const photoInput = useRef(null)
  const toast = useToast()
  const navigate = useNavigate()

  const load = () => {
    setLoading(true)
    api.get('/labourers').then(setRows).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const resetPhoto = () => {
    setPhotoFile(null)
    setPhotoPreview('')
    if (photoInput.current) photoInput.current.value = ''
  }

  const openForm = (l) => {
    setEditing(l || null)
    setErrors({}); setServerError('')
    resetPhoto()
    setForm(l ? {
      full_name: l.full_name, mobile: l.mobile, address: l.address, category: l.category,
      salary_type: l.salary_type || 'daily', daily_wage: l.daily_wage || '',
      monthly_salary: l.monthly_salary || '', leave_policy: l.leave_policy || 'fixed',
      overtime_rate: l.overtime_rate || '', joining_date: l.joining_date || '',
      active: l.active, remarks: l.remarks, rate_effective_from: todayISO(), rate_notes: '',
    } : blank)
    setOpen(true)
  }

  const pickPhoto = (file) => {
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/jpg', 'image/gif', 'image/webp'].includes(file.type)) {
      toast.error('Photo must be a PNG, JPG, GIF or WEBP image')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error('Photo exceeds the 10 MB limit')
      return
    }
    setPhotoFile(file)
    setPhotoPreview(URL.createObjectURL(file))
  }

  const save = async () => {
    const e = {}
    if (!form.full_name.trim()) e.full_name = 'Full name is required'
    if (form.mobile && !/^[+]?[\d\s-]{8,15}$/.test(form.mobile.trim())) e.mobile = 'Enter a valid mobile number'
    if (form.salary_type === 'daily' && !(Number(form.daily_wage) > 0)) e.daily_wage = 'Daily wage is required'
    if (form.salary_type === 'monthly' && !(Number(form.monthly_salary) > 0)) e.monthly_salary = 'Monthly salary is required'
    if (form.salary_type !== 'other' && Number(form.daily_wage) < 0) e.daily_wage = 'Wage cannot be negative'
    if (form.salary_type !== 'other' && Number(form.monthly_salary) < 0) e.monthly_salary = 'Salary cannot be negative'
    setErrors(e)
    if (Object.keys(e).length) return
    setBusy(true); setServerError('')
    try {
      const payload = {
        ...form,
        daily_wage: form.salary_type === 'other' ? 0 : Number(form.daily_wage) || 0,
        monthly_salary: form.salary_type === 'other' ? 0 : Number(form.monthly_salary) || 0,
        overtime_rate: form.salary_type === 'other' ? 0 : Number(form.overtime_rate) || 0,
      }
      let record
      if (editing) record = await api.put(`/labourers/${editing.id}`, payload)
      else record = await api.post('/labourers', payload)
      if (photoFile && record?.id) {
        const fd = new FormData()
        fd.append('file', photoFile)
        await api.upload(`/labourers/${record.id}/photo`, fd)
      }
      toast.success(editing ? 'Labourer updated' : 'Labourer added')
      setOpen(false); resetPhoto(); load()
    } catch (err) { setServerError(err.message) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/labourers/${deleting.id}`)
      toast.success('Labourer removed'); setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const filtered = useMemo(() => rows.filter((l) => {
    if (activeTab === 'active' && !l.active) return false
    if (activeTab === 'inactive' && l.active) return false
    if (category && (l.category || '').trim().toLowerCase() !== category.toLowerCase()) return false
    if (search) {
      const t = search.toLowerCase()
      if (!`${l.full_name} ${l.labour_code} ${l.mobile} ${l.category} ${l.address}`.toLowerCase().includes(t)) return false
    }
    return true
  }), [rows, activeTab, category, search])

  useEffect(() => { setPage(1) }, [activeTab, category, search, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const totals = useMemo(() => ({
    all: rows.length,
    active: rows.filter((l) => l.active).length,
    inactive: rows.filter((l) => !l.active).length,
    advances: rows.reduce((s, l) => s + (l.advance_outstanding || 0), 0),
  }), [rows])

  return (
    <>
      <div className="page-head">
        <div><h1>Labour Management</h1><p>Maintain workforce, salary type, historical rates and advances.</p></div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={() => navigate('/attendance')}><CalendarDays size={16} /> Daily attendance</button>
          <button className="btn btn-primary" onClick={() => openForm(null)}><Plus size={16} /> Add labourer</button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Total labourers</span><span className="stat-icon"><Users size={17} /></span></div>
          <div className="stat-value">{totals.all}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.active} active · {totals.inactive} inactive</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Active workforce</span><span className="stat-icon"><UserCheck size={17} /></span></div>
          <div className="stat-value">{totals.active}</div>
          <div className="stat-foot"><span className="stat-sub">Available for assignment</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Open advances</span></div>
          <div className="stat-value">{inr(totals.advances)}</div>
          <div className="stat-foot"><span className="stat-sub">Outstanding across workforce</span></div>
        </div>
      </div>

      <Card>
        <Tabs active={activeTab} onChange={setActiveTab} tabs={[
          { key: '', label: 'All labourers', count: totals.all },
          { key: 'active', label: 'Active', count: totals.active },
          { key: 'inactive', label: 'Inactive', count: totals.inactive },
        ]} />
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search name, ID, mobile, category..." />
          <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        {loading ? <Loading label="Loading labourers..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Labourer</th><th>Category</th><th>Contact</th><th>Salary type</th><th className="num">Current rate</th>
                  <th className="num">This month</th><th>Joined</th><th>Status</th><th></th></tr></thead>
                <tbody>
                  {paged.map((l) => (
                    <tr key={l.id} className="clickable" onClick={() => navigate(`/labourers/${l.id}`)}>
                      <td>
                        <div className="avatar-row">
                          <PersonAvatar name={l.full_name} photoUrl={l.photo_url} />
                          <div className="cell-main">
                            <strong>{l.full_name}</strong>
                            <small className="mono">{l.labour_code}</small>
                          </div>
                        </div>
                      </td>
                      <td><Badge tone="primary">{l.category}</Badge></td>
                      <td>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 500, fontSize: 12.5 }}>{l.mobile || '—'}</strong>
                          <small>{l.address || 'No address'}</small>
                        </div>
                      </td>
                      <td><Badge tone={l.salary_type === 'monthly' ? 'info' : l.salary_type === 'other' ? 'violet' : 'neutral'}>{salaryTypeLabel(l.salary_type)}</Badge></td>
                      <td className="num"><strong>{rateLabel(l)}</strong></td>
                      <td className="num">
                        <div className="cell-main" style={{ textAlign: 'right' }}>
                          <strong>{l.present_days || 0} P</strong>
                          <small>{l.absent_days || 0} A · {l.unmarked_days || 0} NM</small>
                        </div>
                      </td>
                      <td className="nowrap small">{fmtDate(l.joining_date)}</td>
                      <td><Badge tone={l.active ? 'success' : 'neutral'} dot>{l.active ? 'Active' : 'Inactive'}</Badge></td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="cell-actions">
                          <button className="icon-btn" title="Attendance calendar" onClick={() => setCalendarLabourer(l)}><Eye size={15} /></button>
                          <button className="icon-btn" title="Record advance" onClick={() => navigate(`/labourers/${l.id}?tab=pay&record=1`)}><Wallet size={15} /></button>
                          <button className="icon-btn" title="Open profile" onClick={() => navigate(`/labourers/${l.id}`)}><User size={15} /></button>
                          <button className="icon-btn" title="Edit" onClick={() => openForm(l)}><Pencil size={15} /></button>
                          <button className="icon-btn" title="Delete" onClick={() => setDeleting(l)}><Trash2 size={15} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && (
                <Empty icon={Users} title="No labourers found"
                  message="Adjust your search or add a new labourer to your workforce."
                  action={<button className="btn btn-primary btn-sm" onClick={() => openForm(null)}><Plus size={14} /> Add labourer</button>} />
              )}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? `Edit ${editing.full_name}` : 'Add labourer'}
        subtitle={editing ? editing.labour_code : 'Labour ID is generated automatically.'}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={15} /> : editing ? 'Save changes' : 'Add labourer'}</button>
        </>}>
        {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
        <div className="photo-field">
          <div className="photo-preview">
            {photoPreview || editing?.photo_url ? (
              <img src={photoPreview || `${editing.photo_url}?token=${encodeURIComponent(localStorage.getItem('sep_token') || '')}`}
                alt="Labourer" />
            ) : (
              <div className="photo-placeholder"><Camera size={22} /><span>No photo</span></div>
            )}
          </div>
          <div className="photo-actions">
            <strong style={{ fontSize: 13 }}>Labourer photo</strong>
            <span className="small muted">PNG, JPG, GIF or WEBP · max 10 MB</span>
            <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => photoInput.current?.click()}>
                <Camera size={14} /> {photoPreview || editing?.photo_url ? 'Change photo' : 'Upload photo'}
              </button>
              {(photoPreview || editing?.photo_url) && (
                <button type="button" className="btn btn-ghost btn-sm" onClick={async () => {
                  if (editing?.photo_url && !photoFile) {
                    try {
                      await api.del(`/labourers/${editing.id}/photo`)
                      toast.success('Photo removed')
                      setEditing({ ...editing, photo_url: '' })
                      load()
                    } catch (err) { toast.error(err.message) }
                  } else {
                    resetPhoto()
                  }
                }}><X size={14} /> Remove</button>
              )}
            </div>
            <input ref={photoInput} type="file" accept="image/png,image/jpeg,image/jpg,image/gif,image/webp"
              style={{ display: 'none' }} onChange={(e) => pickPhoto(e.target.files?.[0])} />
          </div>
        </div>
        <div className="form-grid">
          <Field label="Full name" required error={errors.full_name}>
            <input className={`input ${errors.full_name ? 'invalid' : ''}`} value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="e.g. Suresh Patil" />
          </Field>
          <Field label="Mobile number" error={errors.mobile}>
            <input className={`input ${errors.mobile ? 'invalid' : ''}`} value={form.mobile}
              onChange={(e) => setForm({ ...form, mobile: e.target.value })} placeholder="98220 11001" />
          </Field>
          <Field label="Category / specialization">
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
            <Field label="Daily wage (₹)" required error={errors.daily_wage}>
              <input type="number" min="0" className={`input ${errors.daily_wage ? 'invalid' : ''}`} value={form.daily_wage}
                onChange={(e) => setForm({ ...form, daily_wage: e.target.value })} placeholder="950" />
            </Field>
          )}
          {form.salary_type === 'monthly' && (
            <Field label="Monthly salary (₹)" required error={errors.monthly_salary}>
              <input type="number" min="0" className={`input ${errors.monthly_salary ? 'invalid' : ''}`} value={form.monthly_salary}
                onChange={(e) => setForm({ ...form, monthly_salary: e.target.value })} placeholder="33000" />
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
            <Field label="Overtime rate / day (₹)" hint="Used only when overtime days are entered on settlement">
              <input type="number" min="0" className="input" value={form.overtime_rate}
                onChange={(e) => setForm({ ...form, overtime_rate: e.target.value })} placeholder="0" />
            </Field>
          )}
          {editing && (
            <Field label="Rate effective from" hint="Earlier months keep the previous rate">
              <DateInput className="input" value={form.rate_effective_from || todayISO()}
                onChange={(_v) => setForm({ ...form, rate_effective_from: _v })} />
            </Field>
          )}
          <Field label="Joining date">
            <DateInput className="input" value={form.joining_date}
              onChange={(_v) => setForm({ ...form, joining_date: _v })} />
          </Field>
          <div className="field">
            <span className="field-label">Status</span>
            <label className="checkbox-row" style={{ height: 36 }}>
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />
              Active labourer
            </label>
          </div>
          <Field label="Address" className="span-2">
            <textarea className="textarea" style={{ minHeight: 60 }} value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })} placeholder="Residential address" />
          </Field>
          <Field label="Remarks" className="span-2">
            <input className="input" value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })}
              placeholder="Skills, certifications or notes" />
          </Field>
        </div>
      </Modal>

      <Modal open={!!calendarLabourer} onClose={() => setCalendarLabourer(null)}
        title={calendarLabourer ? `${calendarLabourer.full_name} attendance` : ''}
        subtitle={calendarLabourer ? `${calendarLabourer.labour_code} · ${salaryTypeLabel(calendarLabourer.salary_type)}` : ''}
        size="lg"
        footer={<>
          <button className="btn btn-ghost" onClick={() => { const id = calendarLabourer?.id; setCalendarLabourer(null); if (id) navigate(`/labourers/${id}`) }}>Open profile</button>
          <button className="btn btn-primary" onClick={() => setCalendarLabourer(null)}>Close</button>
        </>}>
        {calendarLabourer && (
          <AttendanceCalendar labourerId={calendarLabourer.id} labourer={calendarLabourer} onChanged={() => load()} />
        )}
      </Modal>

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete labourer?" message={deleting ? `${deleting.full_name} will be removed. Labourers with work history cannot be deleted — mark them inactive instead.` : ''} />
    </>
  )
}
