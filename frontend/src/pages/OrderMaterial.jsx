import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Package, ArrowUpDown, IndianRupee, ClipboardList, Pencil, FileSpreadsheet } from 'lucide-react'
import { api, downloadOrderMaterialExcel } from '../api'
import { useToast } from '../components/Toast'
import { Card, Loading, SearchBox, Pagination, Empty, Modal, Field, Spinner } from '../components/ui'
import { inr, siteLabel } from '../utils'
import { OrgSiteFilters } from '../components/OrgSiteFields'
import { ORDER_MATERIALS_URL, ORDER_MATERIAL_KIND, isOrderMaterialLine, matchesOrgFilters } from '../orderMaterials'
import { assetIdsFromCell, assetIdsIssue, requiredAssetCount } from './OrderExtract'
import { useAuth } from '../auth'
import DateInput from '../components/DateInput'

function roundQty(value) {
  if (value == null || value === '') return null
  const n = typeof value === 'number' ? value : Number(String(value).replace(/,/g, ''))
  if (Number.isNaN(n)) return null
  const rounded = Math.round((n + Number.EPSILON) * 1000) / 1000
  return Object.is(rounded, -0) || rounded === 0 ? 0 : rounded
}

function receivePending(m) {
  if (m.approved_quantity == null || m.approved_quantity === '') return null
  const approved = roundQty(m.approved_quantity)
  if (approved == null) return null
  const issued = roundQty(m.received_quantity) ?? 0
  return roundQty(approved - issued)
}

function pendingToneClass(value) {
  if (value == null) return ''
  if (value === 0) return 'receive-pending-zero'
  return value > 0 ? 'receive-pending-positive' : 'receive-pending-negative'
}

function lineName(m) {
  return m.material_description || m.description || m.material_code || 'Untitled material'
}

export default function OrderMaterial() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [orderNumber, setOrderNumber] = useState('')
  const [materialCode, setMaterialCode] = useState('')
  const [description, setDescription] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [orgFilters, setOrgFilters] = useState({ division_id: '', supply_id: '', substation_id: '' })
  const [divisions, setDivisions] = useState([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(15)
  const [sort, setSort] = useState({ key: 'order_date', dir: 'desc' })
  const [editing, setEditing] = useState(null)
  const [editForm, setEditForm] = useState(null)
  const [editBusy, setEditBusy] = useState(false)
  const [editError, setEditError] = useState('')
  const [exportBusy, setExportBusy] = useState(false)
  const toast = useToast()
  const navigate = useNavigate()
  const { user } = useAuth()
  const isAdmin = (user?.role || '').toLowerCase() === 'admin'

  const load = () => {
    setLoading(true)
    api.get(ORDER_MATERIALS_URL)
      .then((data) => setRows((data || []).filter(isOrderMaterialLine)))
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    api.get('/divisions').then(setDivisions).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = useMemo(() => {
    let out = rows.filter((m) => {
      if (!isOrderMaterialLine(m)) return false
      if (!matchesOrgFilters(m, orgFilters)) return false
      if (orderNumber && !(m.order_number || '').toLowerCase().includes(orderNumber.trim().toLowerCase())) return false
      if (materialCode && !(m.material_code || '').toLowerCase().includes(materialCode.trim().toLowerCase())) return false
      const descText = `${m.material_description || ''} ${m.description || ''}`
      if (description && !descText.toLowerCase().includes(description.trim().toLowerCase())) return false
      if (fromDate && (!m.order_date || m.order_date < fromDate)) return false
      if (toDate && (!m.order_date || m.order_date > toDate)) return false
      if (search) {
        const t = search.toLowerCase()
        const hay = `${lineName(m)} ${m.material_code} ${m.unit} ${m.order_number} ${m.project_name} ${m.client_name} ${m.division_name} ${siteLabel(m)}`
        if (!hay.toLowerCase().includes(t)) return false
      }
      return true
    })
    out = [...out].sort((a, b) => {
      const key = sort.key
      if (key === 'order_date' || key === 'order_number') {
        const av = a[key] || ''
        const bv = b[key] || ''
        const cmp = String(av).localeCompare(String(bv))
        if (cmp !== 0) return sort.dir === 'asc' ? cmp : -cmp
        return (a.row_index || 0) - (b.row_index || 0)
      }
      const av = a[key]
      const bv = b[key]
      if (typeof av === 'string' || typeof bv === 'string') {
        return sort.dir === 'asc' ? String(av || '').localeCompare(String(bv || '')) : String(bv || '').localeCompare(String(av || ''))
      }
      return sort.dir === 'asc' ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
    })
    return out
  }, [rows, search, orderNumber, materialCode, description, fromDate, toDate, orgFilters, sort])

  useEffect(() => { setPage(1) }, [search, orderNumber, materialCode, description, fromDate, toDate, orgFilters, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))
  const totals = useMemo(() => ({
    qty: roundQty(filtered.reduce((s, m) => s + (Number(m.quantity) || 0), 0)),
    approved: roundQty(filtered.reduce((s, m) => s + (Number(m.approved_quantity) || 0), 0)),
    issued: roundQty(filtered.reduce((s, m) => s + (Number(m.received_quantity) || 0), 0)),
    pending: roundQty(filtered.reduce((s, m) => s + (receivePending(m) ?? 0), 0)),
    amount: filtered.reduce((s, m) => s + (Number(m.total_amount) || 0), 0),
    orders: new Set(filtered.map((m) => m.order_id).filter(Boolean)).size,
  }), [filtered])

  const clearFilters = () => {
    setSearch('')
    setOrderNumber('')
    setMaterialCode('')
    setDescription('')
    setFromDate('')
    setToDate('')
    setOrgFilters({ division_id: '', supply_id: '', substation_id: '' })
  }

  const qty = (v) => { const n = roundQty(v); return n == null ? '—' : String(n) }

  const downloadExcel = async () => {
    if (exportBusy) return
    setExportBusy(true)
    try {
      await downloadOrderMaterialExcel({
        kind: ORDER_MATERIAL_KIND,
        search,
        order_number: orderNumber,
        material_code: materialCode,
        description,
        from_date: fromDate,
        to_date: toDate,
        division_id: orgFilters.division_id,
        supply_id: orgFilters.supply_id,
        substation_id: orgFilters.substation_id,
      })
      toast.success('Order Material Excel downloaded')
    } catch (e) {
      toast.error(e.message || 'Unable to download Excel')
    } finally {
      setExportBusy(false)
    }
  }

  const openEdit = (m) => {
    setEditError('')
    setEditing(m)
    setEditForm({
      serial_no: m.serial_no || '',
      material_code: m.material_code || '',
      material_description: m.material_description || m.description || '',
      unit: m.unit || '',
      unit_rate: m.unit_rate ?? '',
      quantity: m.quantity ?? '',
      approved_quantity: m.approved_quantity ?? '',
      consumption: m.consumption ?? '',
      asset_ids: Array.isArray(m.asset_ids) ? [...m.asset_ids] : [],
      total_amount: m.total_amount ?? '',
    })
  }

  const parseNum = (v) => (v === '' || v == null ? null : Number(String(v).replace(/,/g, '')))

  const saveEdit = async () => {
    if (!editing || !editForm || editBusy) return
    const quantity = parseNum(editForm.quantity)
    const unit_rate = parseNum(editForm.unit_rate)
    if (quantity == null || Number.isNaN(quantity) || quantity < 0) { setEditError('Quantity must be a valid number'); return }
    if (unit_rate == null || Number.isNaN(unit_rate) || unit_rate < 0) { setEditError('Rate must be a valid non-negative number'); return }
    const received = Number(editing.received_quantity || 0)
    if (quantity + 0.0001 < received) { setEditError(`Quantity cannot be less than already issued ${received}`); return }
    const approved = parseNum(editForm.approved_quantity)
    if (approved != null && (Number.isNaN(approved) || approved < 0)) { setEditError('Approved quantity must be a valid non-negative number'); return }
    const consumption = parseNum(editForm.consumption)
    if (consumption != null && (Number.isNaN(consumption) || consumption < 0)) { setEditError('Consumption must be a valid non-negative number'); return }
    const consumptionValue = consumption ?? 0
    if (!isAdmin && Math.abs(consumptionValue - Number(editing.consumption || 0)) > 0.0001) {
      setEditError('Only an administrator can change material consumption'); return
    }
    if (approved == null && consumptionValue > 0.0001) { setEditError('Consumption cannot exceed the approved quantity'); return }
    if (approved != null && consumptionValue - approved > 0.0001) { setEditError('Consumption cannot exceed the approved quantity'); return }
    const label = editForm.material_code || editForm.material_description || 'this material'
    const ids = assetIdsFromCell(editForm.asset_ids)
    const dup = ids.find((id, i) => ids.findIndex((x) => x.toLowerCase() === id.toLowerCase()) !== i)
    if (dup) { setEditError(`Duplicate Asset ID ${dup} is not allowed`); return }
    const assetProblem = assetIdsIssue(ids, consumptionValue, label)
    if (assetProblem) { setEditError(assetProblem); return }
    setEditBusy(true); setEditError('')
    try {
      const total_amount = Math.round(quantity * unit_rate * 100) / 100
      await api.put(`/orders/${editing.order_id}/materials/${editing.id}`, {
        id: editing.id,
        kind: 'material_description',
        serial_no: editForm.serial_no,
        material_code: editForm.material_code,
        description: editForm.material_description,
        material_description: editForm.material_description,
        unit: editForm.unit,
        unit_rate,
        quantity,
        total_quantity: editing.total_quantity,
        approved_quantity: approved,
        consumption: consumptionValue,
        asset_ids: editForm.asset_ids || [],
        total_amount,
        source: editing.source || 'Manual',
      })
      toast.success('Order material updated')
      setEditing(null)
      setEditForm(null)
      load()
    } catch (e) { setEditError(e.message) } finally { setEditBusy(false) }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Order Material</h1>
          <p>Saved Description of Material rows from all work orders. Count is the number of material lines, not unique codes or quantities.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" disabled={exportBusy || loading} onClick={downloadExcel}>
            {exportBusy ? <Spinner size={15} /> : <FileSpreadsheet size={15} />}
            {exportBusy ? 'Downloading...' : 'Download Excel'}
          </button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Material lines</span><span className="stat-icon"><Package size={17} /></span></div>
          <div className="stat-value">{filtered.length}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.orders} work order{totals.orders === 1 ? '' : 's'}</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Quantity</span><span className="stat-icon"><ClipboardList size={17} /></span></div>
          <div className="stat-value">{qty(totals.qty)}</div>
          <div className="stat-foot"><span className="stat-sub">Approved {qty(totals.approved)} · Issued {qty(totals.issued)} · Receive Pending {qty(totals.pending)}</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Amount</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totals.amount)}</div>
          <div className="stat-foot"><span className="stat-sub">Saved line totals</span></div>
        </div>
      </div>

      <Card>
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search order, code, description..." />
          <input className="input" style={{ width: 150 }} value={orderNumber} onChange={(e) => setOrderNumber(e.target.value)} placeholder="Order number" title="Order number" />
          <input className="input" style={{ width: 150 }} value={materialCode} onChange={(e) => setMaterialCode(e.target.value)} placeholder="Material code" title="Material code" />
          <input className="input" style={{ width: 180 }} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Material description" title="Material description" />
          <DateInput className="input" style={{ width: 148 }} value={fromDate} onChange={(_v) => setFromDate(_v)} title="Order date from" />
          <DateInput className="input" style={{ width: 148 }} value={toDate} onChange={(_v) => setToDate(_v)} title="Order date to" />
          <OrgSiteFilters filters={orgFilters} setFilters={setOrgFilters} divisions={divisions} />
          <button className="btn btn-ghost btn-sm" onClick={clearFilters}>Clear</button>
        </div>
        {loading ? <Loading label="Loading order materials..." /> : (
          <>
            <div className="table-wrap">
              <table className="data order-material-table">
                <thead><tr>
                  <th>Sl No.</th>
                  <th className="sortable" onClick={() => toggleSort('po_number')}>PO Number <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('project_id')}>Project ID / Work Order <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('req_no')}>Requisition No <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('material_code')}>Mat Code <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th>Mat Description</th>
                  <th className="sortable num" onClick={() => toggleSort('quantity')}>Req. Qty.</th>
                  <th className="sortable num" onClick={() => toggleSort('approved_quantity')}>Approved Qty.</th>
                  <th className="sortable num" onClick={() => toggleSort('received_quantity')}>Issued Qty.</th>
                  <th className="num">Receive Pending</th>
                  <th>Unit</th>
                  <th>Store / Division Name</th>
                </tr></thead>
                <tbody>
                  {paged.map((m, i) => {
                    const pending = receivePending(m)
                    return (
                    <tr key={m.id} className="clickable" onClick={() => m.order_id && navigate(`/orders/${m.order_id}`)}>
                      <td className="nowrap">
                        <span>{m.serial_no || ((page - 1) * pageSize + i + 1)}</span>
                        <button
                          className="icon-btn"
                          title="Edit"
                          style={{ marginLeft: 6 }}
                          onClick={(e) => { e.stopPropagation(); openEdit(m) }}
                        >
                          <Pencil size={13} />
                        </button>
                      </td>
                      <td className="mono nowrap">{m.po_number || '—'}</td>
                      <td className="mono nowrap">{m.project_id || m.order_no || m.order_number || '—'}</td>
                      <td className="mono nowrap">{m.req_no || '—'}</td>
                      <td className="mono nowrap">{m.material_code || '—'}</td>
                      <td style={{ maxWidth: 360, whiteSpace: 'normal' }}>{lineName(m)}</td>
                      <td className="num">{qty(m.quantity)}</td>
                      <td className="num">{qty(m.approved_quantity)}</td>
                      <td className="num">{qty(m.received_quantity)}</td>
                      <td className={`num ${pendingToneClass(pending)}`}>{pending == null ? '—' : String(pending)}</td>
                      <td>{m.unit || '—'}</td>
                      <td style={{ maxWidth: 220, whiteSpace: 'normal' }}>
                        {m.store_name ? (
                          <div className="cell-main">
                            <span>{m.store_name}</span>
                            {m.division_name ? <small>{m.division_name}</small> : null}
                          </div>
                        ) : (m.division_name || '—')}
                      </td>
                    </tr>
                    )
                  })}
                </tbody>
              </table>
              {filtered.length === 0 && <Empty icon={Package} title="No order materials"
                message="Create a work order and save Description of Material rows to see them here." />}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <Modal open={!!editing} onClose={() => { if (!editBusy) { setEditing(null); setEditForm(null); setEditError('') } }}
        title={editing ? `Edit ${editing.material_code || 'order material'}` : 'Edit'}
        subtitle={editing ? `${editing.order_number || ''} · issued ${editing.received_quantity || 0} · remaining ${editing.remaining_quantity || 0}` : ''}
        footer={<>
          <button className="btn btn-ghost" onClick={() => { setEditing(null); setEditForm(null); setEditError('') }} disabled={editBusy}>Cancel</button>
          <button className="btn btn-primary" onClick={saveEdit} disabled={editBusy}>
            {editBusy ? <Spinner size={15} /> : null} Save Changes
          </button>
        </>}>
        {editError && <div className="alert alert-danger mb-16">{editError}</div>}
        {editForm && (
          <div className="form-grid">
            <Field label="Sl No">
              <input className="input" value={editForm.serial_no} onChange={(e) => setEditForm((f) => ({ ...f, serial_no: e.target.value }))} />
            </Field>
            <Field label="Material Code">
              <input className="input" value={editForm.material_code} onChange={(e) => setEditForm((f) => ({ ...f, material_code: e.target.value }))} />
            </Field>
            <Field label="Description" className="span-2">
              <input className="input" value={editForm.material_description} onChange={(e) => setEditForm((f) => ({ ...f, material_description: e.target.value }))} />
            </Field>
            <Field label="Unit">
              <input className="input" value={editForm.unit} onChange={(e) => setEditForm((f) => ({ ...f, unit: e.target.value }))} />
            </Field>
            <Field label="Rate">
              <input className="input" value={editForm.unit_rate} onChange={(e) => setEditForm((f) => ({ ...f, unit_rate: e.target.value }))} inputMode="decimal" />
            </Field>
            <Field label="Quantity">
              <input className="input" value={editForm.quantity} onChange={(e) => setEditForm((f) => ({ ...f, quantity: e.target.value }))} inputMode="decimal" />
            </Field>
            <Field label="Approved Quantity">
              <input className="input" value={editForm.approved_quantity} onChange={(e) => setEditForm((f) => ({ ...f, approved_quantity: e.target.value }))} inputMode="decimal" />
            </Field>
            <Field label="Consumption" hint={isAdmin ? 'Cannot exceed approved quantity' : 'Admin only'}>
              <input className="input" value={editForm.consumption} onChange={(e) => setEditForm((f) => ({ ...f, consumption: e.target.value }))} inputMode="decimal" readOnly={!isAdmin} disabled={!isAdmin} />
            </Field>
            {(() => {
              const required = requiredAssetCount(parseNum(editForm.consumption) ?? 0)
              const ids = assetIdsFromCell(editForm.asset_ids)
              const full = required > 0 && ids.length >= required
              return (
                <Field label="Asset IDs" hint={required > 0 ? `Optional — add up to ${required} Asset ID${required === 1 ? '' : 's'} for this consumption; you can add them later` : 'Add consumption above zero to record Asset IDs'} className="span-2">
                  <div className="asset-cell">
                    <div className="asset-chips">
                      {ids.map((id) => (
                        <span key={id} className="chip asset-chip" title={id}>
                          <span className="asset-chip-text">{id}</span>
                          <button type="button" title={`Remove ${id}`} onClick={() => setEditForm((f) => ({ ...f, asset_ids: assetIdsFromCell(f.asset_ids).filter((x) => x.toLowerCase() !== id.toLowerCase()) }))}>×</button>
                        </span>
                      ))}
                      {ids.length === 0 && <span className="muted small">{required > 0 ? 'No Asset IDs' : '—'}</span>}
                    </div>
                    {required > 0 && (
                      <>
                        <div className="asset-add-row">
                          <input className="input input-sm asset-input" placeholder={full ? 'Required count reached' : 'Type Asset ID and press Enter'} disabled={full}
                            onKeyDown={(e) => {
                              if (e.key !== 'Enter' && e.key !== ',') return
                              e.preventDefault()
                              const value = String(e.target.value || '').trim()
                              if (!value) return
                              if (ids.some((x) => x.toLowerCase() === value.toLowerCase())) { setEditError(`Duplicate Asset ID ${value} is not allowed`); return }
                              if (ids.length >= required) { setEditError(`Consumption allows only ${required} Asset ID${required === 1 ? '' : 's'}`); return }
                              setEditError('')
                              setEditForm((f) => ({ ...f, asset_ids: [...assetIdsFromCell(f.asset_ids), value] }))
                              e.target.value = ''
                            }} />
                          <span className={`asset-count${ids.length === required ? ' ok' : ''}`}>{ids.length} of {required} Asset ID{required === 1 ? '' : 's'} added</span>
                        </div>
                      </>
                    )}
                  </div>
                </Field>
              )
            })()}
            <Field label="Net Quantity" hint="Approved Quantity - Consumption">
              <input className="input" value={(() => {
                const a = parseNum(editForm.approved_quantity)
                const c = parseNum(editForm.consumption) ?? 0
                return a == null || Number.isNaN(a) || Number.isNaN(c) ? '—' : Math.round((a - c) * 10000) / 10000
              })()} readOnly />
            </Field>
          </div>
        )}
      </Modal>
    </>
  )
}
