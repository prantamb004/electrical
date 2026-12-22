import { useEffect, useMemo, useState } from 'react'
import { Plus, Pencil, Trash2, Building2, CheckCircle2 } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, Modal, Field, Spinner, ConfirmDialog, Tabs,
} from '../components/ui'

const blank = { name: '', short_name: '', vendor_code: '', active: true }

export default function CompanyClients() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [activeTab, setActiveTab] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [form, setForm] = useState(blank)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const toast = useToast()

  const load = () => {
    setLoading(true)
    api.get('/company-clients').then(setRows).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const openForm = (row) => {
    setEditing(row || null)
    setErrors({}); setServerError('')
    setForm(row ? { name: row.name, short_name: row.short_name || '', vendor_code: row.vendor_code || '', active: row.active !== false } : blank)
    setOpen(true)
  }

  const save = async () => {
    const e = {}
    if (!form.name.trim()) e.name = 'Company / Client name is required'
    setErrors(e)
    if (Object.keys(e).length) return
    setBusy(true); setServerError('')
    try {
      const payload = { name: form.name.trim(), short_name: form.short_name.trim().toUpperCase(), vendor_code: form.vendor_code.trim(), active: form.active }
      if (editing) await api.put(`/company-clients/${editing.id}`, payload)
      else await api.post('/company-clients', payload)
      toast.success(editing ? 'Company / Client updated' : 'Company / Client added')
      setOpen(false); load()
    } catch (err) { setServerError(err.message) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/company-clients/${deleting.id}`)
      toast.success('Company / Client removed'); setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const toggleActive = async (row) => {
    try {
      await api.put(`/company-clients/${row.id}`, { active: !row.active })
      toast.success(row.active ? 'Company / Client deactivated' : 'Company / Client activated')
      load()
    } catch (e) { toast.error(e.message) }
  }

  const filtered = useMemo(() => rows.filter((r) => {
    if (activeTab === 'active' && !r.active) return false
    if (activeTab === 'inactive' && r.active) return false
    if (search) {
      const t = search.toLowerCase()
      if (!`${r.name} ${r.short_name} ${r.vendor_code}`.toLowerCase().includes(t)) return false
    }
    return true
  }), [rows, activeTab, search])

  useEffect(() => { setPage(1) }, [activeTab, search, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const totals = useMemo(() => ({
    all: rows.length,
    active: rows.filter((r) => r.active).length,
    inactive: rows.filter((r) => !r.active).length,
  }), [rows])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Company / Client</h1>
          <p>Master list of clients. Vendor Code on orders and PDFs comes from this record only.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => openForm(null)}><Plus size={16} /> Add company / client</button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Total clients</span><span className="stat-icon"><Building2 size={17} /></span></div>
          <div className="stat-value">{totals.all}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.active} active · {totals.inactive} inactive</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Active</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{totals.active}</div>
          <div className="stat-foot"><span className="stat-sub">Available on new orders</span></div>
        </div>
      </div>

      <Card>
        <Tabs active={activeTab} onChange={setActiveTab} tabs={[
          { key: '', label: 'All clients', count: totals.all },
          { key: 'active', label: 'Active', count: totals.active },
          { key: 'inactive', label: 'Inactive', count: totals.inactive },
        ]} />
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search name or vendor code..." />
        </div>
        {loading ? <Loading label="Loading company / clients..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>Short form</th>
                    <th>Company / Client</th>
                    <th>Vendor Code</th>
                    <th className="num">Orders</th>
                    <th>Status</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {paged.map((r) => (
                    <tr key={r.id}>
                      <td className="mono">{r.short_name || '—'}</td>
                      <td>
                        <div className="cell-main">
                          <strong>{r.name}</strong>
                        </div>
                      </td>
                      <td className="mono">{r.vendor_code || '—'}</td>
                      <td className="num">{r.order_count || 0}</td>
                      <td><Badge tone={r.active ? 'success' : 'neutral'} dot>{r.active ? 'Active' : 'Inactive'}</Badge></td>
                      <td>
                        <div className="cell-actions">
                          <button className="icon-btn" title="Edit" onClick={() => openForm(r)}><Pencil size={15} /></button>
                          <button className="btn btn-ghost btn-sm" onClick={() => toggleActive(r)}>
                            {r.active ? 'Deactivate' : 'Activate'}
                          </button>
                          <button className="icon-btn" title="Delete" onClick={() => setDeleting(r)}><Trash2 size={15} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && (
                <Empty icon={Building2} title="No company / clients"
                  message="Add a client such as WBSEDCL or L&T. Vendor Code is stored here and used on orders and PDFs."
                  action={<button className="btn btn-primary btn-sm" onClick={() => openForm(null)}><Plus size={14} /> Add company / client</button>} />
              )}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Edit company / client' : 'New company / client'}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={15} /> : editing ? 'Save changes' : 'Add company / client'}</button>
        </>}>
        {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
        <div className="form-grid">
          <Field label="Company / Client name" required error={errors.name} className="span-2">
            <input className={`input ${errors.name ? 'invalid' : ''}`} value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. WBSEDCL" />
          </Field>
          <Field label="Short form" hint="Shown in the C.C.C register column, e.g. WBSEDCL. Leave blank to derive from initials." className="span-2">
            <input className="input" value={form.short_name}
              onChange={(e) => setForm({ ...form, short_name: e.target.value.toUpperCase() })} placeholder="e.g. WBSEDCL" />
          </Field>
          <Field label="Vendor Code" className="span-2">
            <input className="input" value={form.vendor_code}
              onChange={(e) => setForm({ ...form, vendor_code: e.target.value })} placeholder="Vendor code used on bills and PDFs" />
          </Field>
          <div className="field span-2">
            <label className="checkbox-row">
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />
              Active (available on new orders)
            </label>
          </div>
        </div>
      </Modal>

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete company / client?"
        message={deleting ? `${deleting.name} cannot be deleted if it is linked to orders. Deactivate it instead.` : ''} />
    </>
  )
}
