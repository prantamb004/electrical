import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, Pencil, Trash2, Boxes, AlertTriangle, PackageCheck, IndianRupee, FileSpreadsheet } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Empty, Modal, Field, Spinner, ConfirmDialog,
} from '../components/ui'
import { useSettings } from '../settings'
import { inr, inr2, fmtDate, todayISO } from '../utils'
import { emptySheet, SheetGrid, numericRowsFromGrid } from './OrderExtract'
import DateInput from '../components/DateInput'

function parseNum(v) {
  if (v == null || v === '') return 0
  const n = Number(String(v).replace(/,/g, ''))
  return Number.isNaN(n) ? 0 : n
}

function applyStockCalcs(grid) {
  const mapping = grid?.mapping || {}
  const idx = (field) => {
    const key = Object.keys(mapping).find((k) => mapping[k] === field)
    return key == null ? -1 : Number(key)
  }
  const qtyIdx = idx('quantity')
  const rateIdx = idx('unit_rate')
  const amtIdx = idx('total_amount')
  const headers = grid?.headers || []
  const rows = (grid.rows || []).map((row) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const qty = qtyIdx >= 0 ? parseNum(next[qtyIdx]) : 0
    const rate = rateIdx >= 0 ? parseNum(next[rateIdx]) : 0
    if (amtIdx >= 0 && String(next[qtyIdx] || '').trim() && String(next[rateIdx] || '').trim()) {
      next[amtIdx] = (Math.round(qty * rate * 100) / 100).toFixed(2)
    }
    return next
  })
  return { ...grid, rows }
}

const blank = { material_code: '', name: '', unit: '', quantity: '', unit_price: '', remarks: '', active: true }

export default function Stock() {
  const { stockEnabled } = useSettings()
  const navigate = useNavigate()
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [lowOnly, setLowOnly] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(blank)
  const [error, setError] = useState('')
  const [pasteOpen, setPasteOpen] = useState(false)
  const [pasteDate, setPasteDate] = useState(todayISO())
  const [pasteGrid, setPasteGrid] = useState(emptySheet('stock'))
  const [pasteBusy, setPasteBusy] = useState(false)
  const [pasteError, setPasteError] = useState('')
  const toast = useToast()

  const load = () => {
    setLoading(true)
    api.get('/stock').then(setRows).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const openForm = (s) => {
    setEditing(s || null); setError('')
    setForm(s ? {
      material_code: s.material_code || '',
      name: s.name || s.description || '',
      unit: s.unit || '',
      quantity: s.quantity ?? '',
      unit_price: s.unit_price ?? s.unit_rate ?? '',
      remarks: s.remarks || '',
      active: s.active,
    } : blank)
    setOpen(true)
  }

  const save = async () => {
    if (!form.name.trim()) { setError('Description is required'); return }
    setBusy(true); setError('')
    try {
      const payload = {
        material_code: form.material_code,
        name: form.name,
        description: form.name,
        unit: form.unit,
        quantity: Number(form.quantity) || 0,
        unit_price: Number(form.unit_price) || 0,
        remarks: form.remarks,
        active: form.active,
      }
      if (editing) await api.put(`/stock/${editing.id}`, payload)
      else await api.post('/stock', payload)
      toast.success(editing ? 'Stock item updated' : 'Stock item added')
      setOpen(false); load()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/stock/${deleting.id}`)
      toast.success('Stock item removed'); setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const filtered = rows.filter((s) => {
    if (lowOnly && !s.low_stock) return false
    if (search && !`${s.material_code} ${s.name} ${s.description} ${s.unit} ${s.remarks} ${s.stock_date || ''}`.toLowerCase().includes(search.toLowerCase())) return false
    return true
  })

  const totalValue = rows.reduce((sum, s) => sum + s.quantity * s.unit_price, 0)
  const lowCount = rows.filter((s) => s.low_stock).length

  if (!stockEnabled) {
    return (
      <>
        <div className="page-head">
          <div><h1>Stock Management</h1><p>The stock register is currently disabled.</p></div>
        </div>
        <Card>
          <Empty icon={Boxes} title="Stock is turned off"
            message="Enable stock management in Settings to maintain inventory and automatic deduction." />
          <div style={{ padding: '0 18px 18px' }}>
            <button className="btn btn-primary" onClick={() => navigate('/settings')}>Open settings</button>
          </div>
        </Card>
      </>
    )
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Stock Management</h1><p>Optional stock register. Issued materials automatically reduce available stock.</p></div>
        <div className="page-actions">
          <button className={`btn ${pasteOpen ? 'btn-primary' : 'btn-ghost'}`} onClick={() => {
            setPasteError('')
            setPasteDate(todayISO())
            setPasteGrid(emptySheet('stock'))
            setPasteOpen((v) => !v)
          }}>
            <FileSpreadsheet size={16} /> Paste from Excel
          </button>
          <button className="btn btn-primary" onClick={() => openForm(null)}><Plus size={16} /> Add stock item</button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Stock items</span><span className="stat-icon"><Boxes size={17} /></span></div>
          <div className="stat-value">{rows.length}</div>
          <div className="stat-foot"><span className="stat-sub">Tracked materials</span></div>
        </div>
        <div className={`stat-card ${lowCount ? 'stat-danger' : 'stat-success'}`}>
          <div className="stat-top"><span className="stat-label">Low stock alerts</span><span className="stat-icon"><AlertTriangle size={17} /></span></div>
          <div className="stat-value">{lowCount}</div>
          <div className="stat-foot"><span className="stat-sub">At or below reorder level</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Inventory value</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totalValue)}</div>
          <div className="stat-foot"><span className="stat-sub">At current unit prices</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Healthy items</span><span className="stat-icon"><PackageCheck size={17} /></span></div>
          <div className="stat-value">{rows.length - lowCount}</div>
          <div className="stat-foot"><span className="stat-sub">Above reorder level</span></div>
        </div>
      </div>

      {pasteOpen && (
        <Card style={{ marginBottom: 16 }}>
          <div className="card-head">
            <h3>Paste stock from Excel</h3>
            <Badge tone="neutral">{numericRowsFromGrid(pasteGrid, 'stock').length} row{numericRowsFromGrid(pasteGrid, 'stock').length === 1 ? '' : 's'}</Badge>
          </div>
          <div className="card-body" style={{ paddingBottom: 12 }}>
            <p className="muted small" style={{ marginBottom: 10 }}>
              Select the stock date, then paste rows from Excel. Amount is Rate x Quantity. Matching material codes or descriptions update existing stock.
            </p>
            {pasteError && <div className="alert alert-danger mb-16">{pasteError}</div>}
            <div className="form-grid" style={{ marginBottom: 12 }}>
              <Field label="Stock date" required>
                <DateInput className="input" value={pasteDate} onChange={(_v) => setPasteDate(_v)} />
              </Field>
            </div>
            <SheetGrid
              grid={applyStockCalcs(pasteGrid)}
              onChange={(next) => setPasteGrid(applyStockCalcs(next))}
              emptyTitle="Stock"
              emptyMessage="Paste stock rows from Excel, then click Save Stock."
            />
            <div className="flex-between" style={{ marginTop: 12, gap: 12, flexWrap: 'wrap' }}>
              <div className="small muted">Columns: Material Code, Description, Unit, Rate, Quantity, Amount, Remarks</div>
              <div className="page-actions">
                <button type="button" className="btn btn-ghost" onClick={() => { setPasteOpen(false); setPasteError(''); setPasteGrid(emptySheet('stock')); setPasteDate(todayISO()) }} disabled={pasteBusy}>Cancel</button>
                <button type="button" className="btn btn-primary" disabled={pasteBusy} onClick={async () => {
                  if (pasteBusy) return
                  if (!pasteDate) { setPasteError('Stock date is required'); return }
                  const rows = numericRowsFromGrid(applyStockCalcs(pasteGrid), 'stock').map((r) => ({
                    material_code: String(r.material_code || '').trim(),
                    name: String(r.name || r.description || r.material_description || '').trim(),
                    description: String(r.description || r.material_description || r.name || '').trim(),
                    unit: String(r.unit || '').trim(),
                    quantity: r.quantity,
                    unit_rate: r.unit_rate != null ? r.unit_rate : r.unit_price,
                    unit_price: r.unit_rate != null ? r.unit_rate : r.unit_price,
                    remarks: String(r.remarks || '').trim(),
                  })).filter((r) => r.name)
                  if (!rows.length) { setPasteError('Paste at least one stock row with a description'); return }
                  setPasteBusy(true); setPasteError('')
                  try {
                    const saved = await api.post('/stock/import', { stock_date: pasteDate, rows })
                    toast.success(`${saved.created || 0} added, ${saved.updated || 0} updated`)
                    setPasteGrid(emptySheet('stock'))
                    setPasteDate(todayISO())
                    setPasteOpen(false)
                    load()
                  } catch (e) { setPasteError(e.message) } finally { setPasteBusy(false) }
                }}>
                  {pasteBusy ? <Spinner size={15} /> : null} Save Stock
                </button>
              </div>
            </div>
          </div>
        </Card>
      )}

      <Card>
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search stock items..." />
          <button className={`btn btn-sm ${lowOnly ? 'btn-danger-soft' : 'btn-ghost'}`} onClick={() => setLowOnly((v) => !v)}>
            <AlertTriangle size={13} /> Low stock only
          </button>
        </div>
        {loading ? <Loading label="Loading stock..." /> : (
          <div className="table-wrap">
            <table className="data">
              <thead><tr>
                <th>Date</th>
                <th>Material Code</th>
                <th>Description</th>
                <th>Unit</th>
                <th className="num">Rate</th>
                <th className="num">Quantity</th>
                <th className="num">Amount</th>
                <th>Remarks</th>
                <th></th>
              </tr></thead>
              <tbody>
                {filtered.map((s) => (
                  <tr key={s.id}>
                    <td className="nowrap">{fmtDate(s.stock_date)}</td>
                    <td className="mono">{s.material_code || '—'}</td>
                    <td style={{ maxWidth: 320, whiteSpace: 'normal' }}><strong>{s.name || s.description || '—'}</strong></td>
                    <td>{s.unit || '—'}</td>
                    <td className="num">{inr2(s.unit_price)}</td>
                    <td className="num">{s.quantity}</td>
                    <td className="num"><strong>{inr(s.amount != null ? s.amount : s.quantity * s.unit_price)}</strong></td>
                    <td style={{ maxWidth: 220, whiteSpace: 'normal' }}>{s.remarks || '—'}</td>
                    <td><div className="cell-actions">
                      <button className="icon-btn" title="Edit" onClick={() => openForm(s)}><Pencil size={14} /></button>
                      <button className="icon-btn" title="Delete" onClick={() => setDeleting(s)}><Trash2 size={14} /></button>
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {filtered.length === 0 && <Empty icon={Boxes} title="No stock items"
              message="Add items to maintain an inventory register and get low-stock alerts." />}
          </div>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Edit stock item' : 'Add stock item'}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy}>{busy ? <Spinner size={15} /> : editing ? 'Save changes' : 'Add item'}</button>
        </>}>
        {error && <div className="alert alert-danger mb-16">{error}</div>}
        <div className="form-grid">
          <Field label="Material Code">
            <input className="input" value={form.material_code} onChange={(e) => setForm({ ...form, material_code: e.target.value })} />
          </Field>
          <Field label="Unit">
            <input className="input" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} placeholder="NOS / MTR / KG" />
          </Field>
          <Field label="Description" required className="span-2">
            <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="Rate">
            <input type="number" min="0" step="0.01" className="input" value={form.unit_price} onChange={(e) => setForm({ ...form, unit_price: e.target.value })} />
          </Field>
          <Field label="Quantity">
            <input type="number" min="0" step="0.01" className="input" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
          </Field>
          <Field label="Amount">
            <input className="input" value={inr2(parseNum(form.quantity) * parseNum(form.unit_price))} readOnly />
          </Field>
          <Field label="Remarks" className="span-2">
            <input className="input" value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
          </Field>
        </div>
      </Modal>

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete stock item?" message={deleting ? `${deleting.name || deleting.description} will be removed. Items linked to materials cannot be deleted.` : ''} />
    </>
  )
}
