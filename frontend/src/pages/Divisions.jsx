import { useEffect, useState } from 'react'
import { Plus, Pencil, Trash2, Layers, MapPin, ArrowUpRight, Zap, Building2 } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, Empty, Modal, Field, Spinner, ConfirmDialog, SearchBox } from '../components/ui'
import { inr } from '../utils'

const blankUnit = { name: '', code: '', address: '', description: '', gstin: '', pan: '', email: '', phone: '', active: true, division_id: '' }

export default function Divisions() {
  const [rows, setRows] = useState([])
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [unitOpen, setUnitOpen] = useState(false)
  const [unitKind, setUnitKind] = useState('supply')
  const [unitEditing, setUnitEditing] = useState(null)
  const [unitParent, setUnitParent] = useState(null)
  const [unitForm, setUnitForm] = useState(blankUnit)
  const [unitError, setUnitError] = useState('')
  const [quickAdd, setQuickAdd] = useState({})
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [form, setForm] = useState({ name: '', description: '', location: '', gstin: '', pan: '', email: '', phone: '', active: true })
  const [error, setError] = useState('')
  const toast = useToast()
  const navigate = useNavigate()

  const load = () => {
    setLoading(true)
    Promise.all([api.get('/divisions'), api.get('/dashboard')])
      .then(([d, s]) => { setRows(d); setStats(s) })
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const openForm = (d) => {
    setEditing(d || null)
    setError('')
    setForm(d ? { name: d.name, description: d.description, location: d.location, gstin: d.gstin || '', pan: d.pan || '', email: d.email || '', phone: d.phone || '', active: d.active }
      : { name: '', description: '', location: '', gstin: '', pan: '', email: '', phone: '', active: true })
    setOpen(true)
  }

  const save = async () => {
    if (!form.name.trim()) { setError('Division name is required'); return }
    setBusy(true); setError('')
    try {
      if (editing) await api.put(`/divisions/${editing.id}`, form)
      else await api.post('/divisions', form)
      toast.success(editing ? 'Division updated' : 'Division created')
      setOpen(false); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      if (deleting.kind === 'supply') await api.del(`/supplies/${deleting.id}`)
      else if (deleting.kind === 'substation') await api.del(`/substations/${deleting.id}`)
      else await api.del(`/divisions/${deleting.id}`)
      toast.success(deleting.kind === 'supply' ? 'Supply removed' : deleting.kind === 'substation' ? 'Substation removed' : 'Division removed')
      setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const openUnit = (kind, parent, unit) => {
    setUnitKind(kind)
    setUnitParent(parent)
    setUnitEditing(unit || null)
    setUnitError('')
    setUnitForm(unit ? {
      name: unit.name, code: unit.code, address: unit.address || '', description: unit.description || '',
      gstin: unit.gstin || '', pan: unit.pan || '', email: unit.email || '', phone: unit.phone || '',
      active: unit.active !== false, division_id: parent.id,
    } : { ...blankUnit, division_id: parent.id })
    setUnitOpen(true)
  }

  const saveUnit = async () => {
    if (!unitForm.name.trim()) { setUnitError('Name is required'); return }
    setBusy(true); setUnitError('')
    const path = unitKind === 'supply' ? 'supplies' : 'substations'
    const payload = { ...unitForm, division_id: unitParent?.id || unitForm.division_id, code: (unitForm.code || '').trim() }
    try {
      if (unitEditing) await api.put(`/${path}/${unitEditing.id}`, payload)
      else await api.post(`/${path}`, payload)
      toast.success(unitEditing ? `${unitKind === 'supply' ? 'Supply' : 'Substation'} updated` : `${unitKind === 'supply' ? 'Supply' : 'Substation'} created`)
      setUnitOpen(false); load()
    } catch (e) { setUnitError(e.message) } finally { setBusy(false) }
  }

  const quickAddUnit = async (kind, parent) => {
    const key = `${kind}-${parent.id}`
    const name = (quickAdd[key] || '').trim()
    if (!name) { toast.error('Enter a name'); return }
    setBusy(true)
    const path = kind === 'supply' ? 'supplies' : 'substations'
    try {
      await api.post(`/${path}`, { name, division_id: parent.id })
      toast.success(`${kind === 'supply' ? 'Supply' : 'Substation'} added under ${parent.name}`)
      setQuickAdd((q) => ({ ...q, [key]: '' }))
      load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const filtered = rows.filter((d) => !search || `${d.name} ${d.location} ${d.description} ${(d.supplies || []).map((s) => s.name).join(' ')} ${(d.substations || []).map((s) => s.name).join(' ')}`.toLowerCase().includes(search.toLowerCase()))
  const statById = Object.fromEntries((stats?.divisions || []).map((d) => [d.id, d]))

  return (
    <>
      <div className="page-head">
        <div><h1>Divisions</h1><p>Organise work by division, then by supply or substation. One division can have many of each.</p></div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => openForm(null)}><Plus size={16} /> New division</button>
        </div>
      </div>

      {loading ? <Loading label="Loading divisions..." /> : (
        <>
          <div className="stats-grid">
            <div className="stat-card stat-primary">
              <div className="stat-top"><span className="stat-label">Active divisions</span><span className="stat-icon"><Layers size={17} /></span></div>
              <div className="stat-value">{rows.filter((d) => d.active).length}</div>
              <div className="stat-foot"><span className="stat-sub">{rows.length} total</span></div>
            </div>
            <div className="stat-card stat-info">
              <div className="stat-top"><span className="stat-label">Supplies</span><span className="stat-icon"><Zap size={17} /></span></div>
              <div className="stat-value">{rows.reduce((s, d) => s + (d.supply_count || 0), 0)}</div>
              <div className="stat-foot"><span className="stat-sub">Across all divisions</span></div>
            </div>
            <div className="stat-card stat-success">
              <div className="stat-top"><span className="stat-label">Substations</span><span className="stat-icon"><Building2 size={17} /></span></div>
              <div className="stat-value">{rows.reduce((s, d) => s + (d.substation_count || 0), 0)}</div>
              <div className="stat-foot"><span className="stat-sub">Across all divisions</span></div>
            </div>
            <div className="stat-card stat-accent">
              <div className="stat-top"><span className="stat-label">Orders / work</span></div>
              <div className="stat-value">{rows.reduce((s, d) => s + d.order_count, 0)}</div>
              <div className="stat-foot"><span className="stat-sub">{rows.reduce((s, d) => s + d.assignment_count, 0)} assignments</span></div>
            </div>
          </div>

          <div className="toolbar" style={{ background: 'transparent', border: 'none', padding: '0 0 13px' }}>
            <SearchBox value={search} onChange={setSearch} placeholder="Search divisions, supplies, substations..." />
          </div>

          {filtered.length === 0 ? (
            <Card><Empty icon={Layers} title="No divisions" message="Create divisions to organise orders and assignments."
              action={<button className="btn btn-primary btn-sm" onClick={() => openForm(null)}><Plus size={14} /> New division</button>} /></Card>
          ) : (
            <div className="grid-2">
              {filtered.map((d) => {
                const s = statById[d.id] || {}
                const pct = s.assignments ? Math.round((s.completed / s.assignments) * 100) : 0
                return (
                  <Card key={d.id}>
                    <div className="card-body">
                      <div className="flex-between" style={{ alignItems: 'flex-start' }}>
                        <div style={{ display: 'flex', gap: 11, alignItems: 'flex-start' }}>
                          <div className="stat-icon" style={{ width: 38, height: 38, flexBasis: 38 }}><Layers size={19} /></div>
                          <div>
                            <h3 style={{ fontSize: 15 }}>{d.name}</h3>
                            <div className="small muted" style={{ display: 'flex', alignItems: 'center', gap: 3, marginTop: 2 }}>
                              <MapPin size={11} /> {d.location || 'No location'}
                            </div>
                            {(d.gstin || d.pan || d.email || d.phone) && (
                              <div className="small muted" style={{ marginTop: 4, display: 'flex', flexDirection: 'column', gap: 1 }}>
                                {d.gstin && <span>GSTIN: {d.gstin}{d.pan ? ` · PAN: ${d.pan}` : ''}</span>}
                                {!d.gstin && d.pan && <span>PAN: {d.pan}</span>}
                                {(d.email || d.phone) && <span>{[d.email, d.phone].filter(Boolean).join(' · ')}</span>}
                              </div>
                            )}

                          </div>
                        </div>
                        <div className="flex-gap" style={{ alignItems: 'center' }}>
                          <Badge tone={d.active ? 'success' : 'neutral'} dot>{d.active ? 'Active' : 'Inactive'}</Badge>
                          <button className="btn btn-ghost btn-sm" onClick={() => openForm(d)} title="Edit division">
                            <Pencil size={13} /> Edit
                          </button>
                        </div>
                      </div>
                      {d.description && (
                        <p className="small muted" style={{ marginTop: 11, lineHeight: 1.55 }}>
                          {d.description}
                        </p>
                      )}
                      <div className="divider" style={{ margin: '12px 0' }} />
                      <div className="kv-grid" style={{ gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
                        <div className="kv"><span className="kv-label">Supplies</span><span className="kv-value">{d.supply_count || 0}</span></div>
                        <div className="kv"><span className="kv-label">Substations</span><span className="kv-value">{d.substation_count || 0}</span></div>
                        <div className="kv"><span className="kv-label">Orders</span><span className="kv-value">{d.order_count}</span></div>
                        <div className="kv"><span className="kv-label">Progress</span><span className="kv-value">{pct}%</span></div>
                      </div>
                      <div style={{ marginTop: 12 }}>
                        <div className="flex-between" style={{ marginBottom: 4 }}>
                          <span className="small muted">Estimated</span><strong className="small">{inr(s.estimated || 0)}</strong>
                        </div>
                        <div className="flex-between">
                          <span className="small muted">Actual</span><strong className="small" style={{ color: (s.actual || 0) > (s.estimated || 0) ? 'var(--danger)' : 'var(--success)' }}>{inr(s.actual || 0)}</strong>
                        </div>
                      </div>

                      <div className="divider" style={{ margin: '14px 0 10px' }} />
                      <UnitList
                        title="Supplies"
                        kind="supply"
                        parent={d}
                        units={d.supplies || []}
                        empty="None yet. Add a supply name below, or leave work as Division-only (Not Applicable)."
                        value={quickAdd[`supply-${d.id}`] || ''}
                        onChange={(v) => setQuickAdd((q) => ({ ...q, [`supply-${d.id}`]: v }))}
                        onAdd={() => quickAddUnit('supply', d)}
                        onEdit={(u) => openUnit('supply', d, u)}
                        onDelete={(u) => setDeleting({ ...u, kind: 'supply' })}
                        busy={busy}
                        placeholder="Supply name, e.g. Baduria Feeder"
                      />

                      <div style={{ marginTop: 14 }}>
                        <UnitList
                          title="Substations"
                          kind="substation"
                          parent={d}
                          units={d.substations || []}
                          empty="None yet. Add a substation name below, or leave work as Division-only (Not Applicable)."
                          value={quickAdd[`substation-${d.id}`] || ''}
                          onChange={(v) => setQuickAdd((q) => ({ ...q, [`substation-${d.id}`]: v }))}
                          onAdd={() => quickAddUnit('substation', d)}
                          onEdit={(u) => openUnit('substation', d, u)}
                          onDelete={(u) => setDeleting({ ...u, kind: 'substation' })}
                          busy={busy}
                          placeholder="Substation name, e.g. Baduria 33/11 kV"
                        />
                      </div>

                      <div className="flex-between" style={{ marginTop: 14 }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => navigate(`/assignments?division=${d.id}`)}>
                          View work <ArrowUpRight size={13} />
                        </button>
                        <div className="flex-gap">
                          <button className="btn btn-ghost btn-sm" onClick={() => openForm(d)}>
                            <Pencil size={13} /> Edit
                          </button>
                          <button className="icon-btn" onClick={() => setDeleting(d)} title="Delete"><Trash2 size={14} /></button>
                        </div>
                      </div>
                    </div>
                  </Card>
                )
              })}
            </div>
          )}
        </>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Edit division' : 'New division'}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={15} /> : editing ? 'Save changes' : 'Create division'}</button>
        </>}>
        {error && <div className="alert alert-danger mb-16">{error}</div>}
        <div className="form-grid">
          <Field label="Division name" required className="span-2">
            <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Residential, Commercial, Industrial" />
          </Field>
          <Field label="Location" className="span-2">
            <input className="input" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })}
              placeholder="City or area" />
          </Field>
          <Field label="GSTIN">
            <input className="input" value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value.toUpperCase() })}
              placeholder="e.g. 19ABCDE1234F1Z5" />
          </Field>
          <Field label="PAN">
            <input className="input" value={form.pan} onChange={(e) => setForm({ ...form, pan: e.target.value.toUpperCase() })}
              placeholder="e.g. ABCDE1234F" />
          </Field>
          <Field label="Email">
            <input type="email" className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="e.g. division@company.com" />
          </Field>
          <Field label="Phone">
            <input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })}
              placeholder="e.g. 9876543210" />
          </Field>
          <div className="field span-2">
            <label className="checkbox-row">
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />
              Active division
            </label>
          </div>
        </div>
      </Modal>

      <Modal open={unitOpen} onClose={() => setUnitOpen(false)}
        title={unitEditing ? `Edit ${unitKind} in ${unitParent?.name || ''}` : `New ${unitKind} in ${unitParent?.name || ''}`}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setUnitOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={saveUnit} disabled={busy}>
            {busy ? <Spinner size={15} /> : unitEditing ? 'Save changes' : `Add ${unitKind}`}
          </button>
        </>}>
        {unitError && <div className="alert alert-danger mb-16">{unitError}</div>}
        <p className="small muted" style={{ marginBottom: 12 }}>Mapped to division <strong>{unitParent?.name}</strong>. Name is enough — a unique code is created automatically.</p>
        <div className="form-grid">
          <Field label="Name" required className="span-2">
            <input className="input" value={unitForm.name} onChange={(e) => setUnitForm({ ...unitForm, name: e.target.value })}
              placeholder={unitKind === 'supply' ? 'e.g. Baduria Feeder Supply' : 'e.g. Baduria 33/11 kV Substation'} />
          </Field>
          {unitEditing && (
            <Field label="Code" hint="Auto-generated. Change only if you need a specific code.">
              <input className="input" value={unitForm.code} onChange={(e) => setUnitForm({ ...unitForm, code: e.target.value.toUpperCase() })} />
            </Field>
          )}
          <Field label="Address" className={unitEditing ? '' : 'span-2'}>
            <input className="input" value={unitForm.address} onChange={(e) => setUnitForm({ ...unitForm, address: e.target.value })}
              placeholder="Optional site address" />
          </Field>
          {unitKind === 'supply' && (
            <>
              <Field label="GSTIN">
                <input className="input" value={unitForm.gstin} onChange={(e) => setUnitForm({ ...unitForm, gstin: e.target.value.toUpperCase() })}
                  placeholder="e.g. 19ABCDE1234F1Z5" />
              </Field>
              <Field label="PAN">
                <input className="input" value={unitForm.pan} onChange={(e) => setUnitForm({ ...unitForm, pan: e.target.value.toUpperCase() })}
                  placeholder="e.g. ABCDE1234F" />
              </Field>
              <Field label="Email">
                <input type="email" className="input" value={unitForm.email} onChange={(e) => setUnitForm({ ...unitForm, email: e.target.value })}
                  placeholder="e.g. supply@company.com" />
              </Field>
              <Field label="Phone">
                <input className="input" value={unitForm.phone} onChange={(e) => setUnitForm({ ...unitForm, phone: e.target.value })}
                  placeholder="e.g. 9876543210" />
              </Field>
            </>
          )}
          <div className="field span-2">
            <label className="checkbox-row">
              <input type="checkbox" checked={unitForm.active} onChange={(e) => setUnitForm({ ...unitForm, active: e.target.checked })} />
              Active {unitKind}
            </label>
          </div>
        </div>
      </Modal>

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title={deleting?.kind === 'supply' ? 'Delete supply?' : deleting?.kind === 'substation' ? 'Delete substation?' : 'Delete division?'}
        message={deleting ? `${deleting.name} will be removed. Units linked to orders or assignments cannot be deleted.` : ''} />
    </>
  )
}

function UnitList({ title, kind, parent, units, empty, value, onChange, onAdd, onEdit, onDelete, busy, placeholder }) {
  return (
    <>
      <div className="flex-between" style={{ marginBottom: 8 }}>
        <strong className="small">{title} under {parent.name}</strong>
        <span className="small muted">{units.length}</span>
      </div>
      {units.length === 0 ? (
        <p className="small muted">{empty}</p>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {units.map((u) => (
            <div key={u.id} className="flex-between" style={{ background: 'var(--surface-2)', borderRadius: 8, padding: '7px 9px' }}>
              <div>
                <strong className="small">{u.name}</strong>
                <div className="small muted">{parent.name}{u.address ? ` · ${u.address}` : ''}</div>
              </div>
              <div className="flex-gap">
                <button className="icon-btn" onClick={() => onEdit(u)} title="Edit"><Pencil size={13} /></button>
                <button className="icon-btn" onClick={() => onDelete(u)} title="Delete"><Trash2 size={13} /></button>
              </div>
            </div>
          ))}
        </div>
      )}
      <form className="unit-add" onSubmit={(e) => { e.preventDefault(); onAdd() }}>
        <input className="input" value={value} onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder} aria-label={`${kind} name`} />
        <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !value.trim()}>
          <Plus size={12} /> Add
        </button>
      </form>
    </>
  )
}
