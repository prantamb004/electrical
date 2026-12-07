import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Package, Eye, ArrowUpDown, ShoppingCart, IndianRupee, Plus, Trash2, Download, Pencil } from 'lucide-react'
import { api, downloadPurchaseExport } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, Field, Spinner,
} from '../components/ui'
import { inr, inr2, fmtDate, todayISO } from '../utils'
import { emptySheet, SheetGrid, rowsFromGrid, gridFromMappedRows } from './OrderExtract'

function parseSheetNum(v) {
  if (v == null || v === '') return null
  const n = Number(String(v).replace(/,/g, ''))
  return Number.isNaN(n) ? null : n
}

function applyPurchaseCalcs(grid) {
  const mapping = grid?.mapping || {}
  const idx = (field) => {
    const key = Object.keys(mapping).find((k) => mapping[k] === field)
    return key == null ? -1 : Number(key)
  }
  const qtyIdx = idx('quantity')
  const rateIdx = idx('unit_rate')
  const amtIdx = idx('total_amount')
  const slIdx = idx('serial_no')
  const headers = grid?.headers || []
  let sl = 0
  const rows = (grid.rows || []).map((row) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const hasData = next.some((cell) => String(cell || '').trim())
    if (hasData && slIdx >= 0 && !String(next[slIdx] || '').trim()) {
      sl += 1
      next[slIdx] = String(sl)
    } else if (hasData) {
      sl += 1
    }
    const qty = qtyIdx >= 0 ? parseSheetNum(next[qtyIdx]) : null
    const rate = rateIdx >= 0 ? parseSheetNum(next[rateIdx]) : null
    if (amtIdx >= 0 && qty != null && rate != null) next[amtIdx] = (Math.round(qty * rate * 100) / 100).toFixed(2)
    return next
  })
  return { ...grid, rows }
}

function gridRows(grid) {
  return rowsFromGrid(applyPurchaseCalcs(grid), 'material_description').map((r) => ({
    ...r,
    description: r.material_description || r.description,
    quantity: r.quantity === '' ? null : parseSheetNum(r.quantity),
    total_quantity: r.total_quantity === '' ? null : parseSheetNum(r.total_quantity),
    unit_rate: r.unit_rate === '' ? null : parseSheetNum(r.unit_rate),
    total_amount: r.total_amount === '' ? null : parseSheetNum(r.total_amount),
  }))
}

export default function MaterialUsage() {
  const [purchases, setPurchases] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [purchaseNumber, setPurchaseNumber] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [sort, setSort] = useState({ key: 'purchase_date', dir: 'desc' })
  const [open, setOpen] = useState(false)
  const [purchaseDate, setPurchaseDate] = useState(todayISO())
  const [refNumber, setRefNumber] = useState('')
  const [orderNumber, setOrderNumber] = useState('')
  const [remarks, setRemarks] = useState('')
  const [grid, setGrid] = useState(emptySheet('description'))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null)
  const saveLock = useRef(false)
  const toast = useToast()
  const navigate = useNavigate()

  const load = () => {
    setLoading(true)
    api.get('/material-purchases')
      .then(setPurchases)
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const openForm = (purchase = null) => {
    setError('')
    if (purchase) {
      setEditing(purchase)
      setPurchaseDate(purchase.purchase_date || todayISO())
      setRefNumber(purchase.purchase_number || '')
      setOrderNumber(purchase.order_number || '')
      setRemarks(purchase.remarks || '')
      setGrid(gridFromMappedRows((purchase.lines || []).map((l) => ({
        ...l,
        material_description: l.description,
      })), 'description'))
      setOpen(true)
      return
    }
    setEditing(null)
    setPurchaseDate(todayISO())
    setOrderNumber('')
    setRemarks('')
    setGrid(emptySheet('description'))
    api.get('/material-purchases/next-number')
      .then((d) => setRefNumber(d.purchase_number || ''))
      .catch(() => setRefNumber(''))
    setOpen(true)
  }

  const save = async () => {
    if (saveLock.current || busy) return
    if (!purchaseDate) { setError('Purchased date is required'); return }
    const rows = gridRows(grid)
    if (!rows.length) { setError('Paste or enter at least one purchase row'); return }
    const invalidQty = rows.find((r) => r.quantity == null || Number.isNaN(r.quantity) || r.quantity <= 0)
    if (invalidQty) { setError('Quantity must be a number greater than 0'); return }
    const invalidRate = rows.find((r) => r.unit_rate == null || Number.isNaN(r.unit_rate) || r.unit_rate < 0)
    if (invalidRate) { setError('Rate must be a valid non-negative number'); return }
    saveLock.current = true
    setBusy(true); setError('')
    try {
      const payload = {
        purchase_date: purchaseDate,
        purchase_number: refNumber,
        order_number: orderNumber,
        remarks,
        lines: rows,
      }
      const saved = editing
        ? await api.put(`/material-purchases/${editing.id}`, payload)
        : await api.post('/material-purchases', payload)
      toast.success(`${saved.purchase_number} ${editing ? 'updated' : `saved with ${saved.line_count} line${saved.line_count === 1 ? '' : 's'}`}`)
      setOpen(false)
      setEditing(null)
      setGrid(emptySheet('description'))
      setRemarks('')
      setOrderNumber('')
      load()
    } catch (e) { setError(e.message) } finally {
      saveLock.current = false
      setBusy(false)
    }
  }

  const remove = async (row) => {
    try {
      await api.del(`/material-purchases/${row.id}`)
      toast.success('Purchase removed')
      load()
    } catch (e) { toast.error(e.message) }
  }

  const lineRows = useMemo(() => {
    const rows = []
    purchases.forEach((p) => {
      (p.lines || []).forEach((line, i) => {
        rows.push({
          key: line.id || `${p.id}-${i}`,
          purchase: p,
          purchase_id: p.id,
          order_id: p.order_id,
          purchase_date: p.purchase_date || '',
          purchase_number: p.purchase_number || '',
          order_number: p.order_number || '',
          remarks: p.remarks || '',
          material_code: line.material_code || '',
          description: line.description || '',
          unit: line.unit || '',
          unit_rate: line.unit_rate,
          quantity: line.quantity,
          total_amount: line.total_amount,
          serial_no: line.serial_no || i + 1,
        })
      })
    })
    return rows
  }, [purchases])

  const filtered = useMemo(() => {
    let out = lineRows.filter((r) => {
      if (purchaseNumber && !(r.purchase_number || '').toLowerCase().includes(purchaseNumber.trim().toLowerCase())) return false
      if (fromDate && (!r.purchase_date || r.purchase_date < fromDate)) return false
      if (toDate && (!r.purchase_date || r.purchase_date > toDate)) return false
      if (search) {
        const t = search.toLowerCase()
        const hay = `${r.purchase_number} ${r.order_number} ${r.remarks} ${r.material_code} ${r.description} ${r.unit}`
        if (!hay.toLowerCase().includes(t)) return false
      }
      return true
    })
    out = [...out].sort((a, b) => {
      const av = a[sort.key]
      const bv = b[sort.key]
      if (sort.key === 'purchase_date' || typeof av === 'string' || typeof bv === 'string') {
        const cmp = String(av || '').localeCompare(String(bv || ''))
        if (cmp !== 0) return sort.dir === 'asc' ? cmp : -cmp
        return (a.serial_no || 0) - (b.serial_no || 0)
      }
      const cmp = (av || 0) - (bv || 0)
      if (cmp !== 0) return sort.dir === 'asc' ? cmp : -cmp
      return (a.serial_no || 0) - (b.serial_no || 0)
    })
    return out
  }, [lineRows, search, purchaseNumber, fromDate, toDate, sort])

  useEffect(() => { setPage(1) }, [search, purchaseNumber, fromDate, toDate, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))
  const totals = useMemo(() => ({
    purchases: new Set(filtered.map((r) => r.purchase_id)).size,
    lines: filtered.length,
    qty: filtered.reduce((s, r) => s + (Number(r.quantity) || 0), 0),
    amount: filtered.reduce((s, r) => s + (Number(r.total_amount) || 0), 0),
  }), [filtered])

  const preview = applyPurchaseCalcs(grid)
  const previewRows = gridRows(preview)
  const previewQty = previewRows.reduce((s, r) => s + (r.quantity || 0), 0)
  const previewAmt = previewRows.reduce((s, r) => s + ((r.quantity || 0) * (r.unit_rate || 0)), 0)

  const exportFiltered = () => {
    downloadPurchaseExport({
      search, purchase_number: purchaseNumber, from_date: fromDate, to_date: toDate,
    }).catch((e) => toast.error(e.message))
  }

  const qty = (v) => (v == null || v === '' ? '—' : v)
  const money = (v) => (v == null || v === '' ? '—' : inr(v))
  const rate = (v) => (v == null || v === '' ? '—' : inr2(v))

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Purchased Material</h1>
          <p>Record store purchases as separate transactions. Paste Description of Material rows from Excel.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={exportFiltered} disabled={!lineRows.length}>
            <Download size={15} /> Export Excel
          </button>
          <button className="btn btn-primary" onClick={() => (open ? (setOpen(false), setEditing(null)) : openForm())}>
            <Plus size={15} /> Purchase Material
          </button>
        </div>
      </div>

      {open && (
        <Card className="no-print" style={{ marginBottom: 16 }}>
          <div className="card-head">
            <h3>{editing ? `Edit ${editing.purchase_number}` : 'Purchase Material'}</h3>
            <Badge tone="neutral">{previewRows.length} row{previewRows.length === 1 ? '' : 's'}</Badge>
          </div>
          <div className="card-body" style={{ paddingBottom: 12 }}>
            <p className="muted small" style={{ marginBottom: 10 }}>
              Paste rows from Excel into the grid. Amount is Rate x Quantity. Total Quantity is stored separately.
            </p>
            {error && <div className="alert alert-danger mb-16">{error}</div>}
            <div className="form-grid" style={{ marginBottom: 12 }}>
              <Field label="Purchased date" required>
                <input type="date" className="input" value={purchaseDate} onChange={(e) => setPurchaseDate(e.target.value)} />
              </Field>
              <Field label="Purchased Invoice No" hint="Auto-generated if left as suggested">
                <input className="input" value={refNumber} onChange={(e) => setRefNumber(e.target.value)} placeholder="PUR-0001" />
              </Field>
              <Field label="Order number" hint="Optional link to a work order">
                <input className="input" value={orderNumber} onChange={(e) => setOrderNumber(e.target.value)} placeholder="Optional" />
              </Field>
              <Field label="Remarks">
                <input className="input" value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="Optional note" />
              </Field>
            </div>
            <SheetGrid
              grid={preview}
              onChange={(next) => setGrid(applyPurchaseCalcs(next))}
              emptyTitle="Purchase Material"
              emptyMessage="Paste material rows from Excel, then click Save Purchase."
            />
            <div className="flex-between" style={{ marginTop: 12, gap: 12, flexWrap: 'wrap' }}>
              <div className="small muted">Qty {previewQty} · Value {inr(previewAmt)}</div>
              <div className="page-actions">
                <button type="button" className="btn btn-ghost" onClick={() => { setOpen(false); setEditing(null); setError('') }} disabled={busy}>Cancel</button>
                <button type="button" className="btn btn-primary" onClick={save} disabled={busy}>
                  {busy ? <Spinner size={15} /> : null} {editing ? 'Save Changes' : 'Save Purchase'}
                </button>
              </div>
            </div>
          </div>
        </Card>
      )}

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Purchases</span><span className="stat-icon"><ShoppingCart size={17} /></span></div>
          <div className="stat-value">{totals.purchases}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.lines} material line{totals.lines === 1 ? '' : 's'}</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Quantity</span><span className="stat-icon"><Package size={17} /></span></div>
          <div className="stat-value">{totals.qty}</div>
          <div className="stat-foot"><span className="stat-sub">Purchased quantity</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Amount</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totals.amount)}</div>
          <div className="stat-foot"><span className="stat-sub">Saved purchase totals</span></div>
        </div>
      </div>

      <Card>
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search code, description, reference..." />
          <input className="input" style={{ width: 180 }} value={purchaseNumber} onChange={(e) => setPurchaseNumber(e.target.value)} placeholder="Purchased Invoice No" title="Purchased Invoice No" />
          <input type="date" className="input" style={{ width: 148 }} value={fromDate} onChange={(e) => setFromDate(e.target.value)} title="Purchased date from" />
          <input type="date" className="input" style={{ width: 148 }} value={toDate} onChange={(e) => setToDate(e.target.value)} title="Purchased date to" />
          <button className="btn btn-ghost btn-sm" onClick={() => { setSearch(''); setPurchaseNumber(''); setFromDate(''); setToDate('') }}>Clear</button>
        </div>
        {loading ? <Loading label="Loading purchases..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr>
                  <th className="sortable" onClick={() => toggleSort('purchase_date')}>Purchased Date <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('purchase_number')}>Purchased Invoice No <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('order_number')}>Order Number <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th>Remarks</th>
                  <th className="sortable" onClick={() => toggleSort('material_code')}>Material Code <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('description')}>Description <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th>Unit</th>
                  <th className="sortable num" onClick={() => toggleSort('unit_rate')}>Rate <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable num" onClick={() => toggleSort('quantity')}>Quantity <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable num" onClick={() => toggleSort('total_amount')}>Amount <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th></th>
                </tr></thead>
                <tbody>
                  {paged.map((r) => (
                    <tr key={r.key}>
                      <td className="nowrap">{fmtDate(r.purchase_date)}</td>
                      <td className="mono"><strong>{r.purchase_number || '—'}</strong></td>
                      <td>
                        {r.order_id ? (
                          <button className="btn-link mono" onClick={() => navigate(`/orders/${r.order_id}`)}>{r.order_number}</button>
                        ) : (r.order_number || '—')}
                      </td>
                      <td style={{ maxWidth: 220, whiteSpace: 'normal' }}>{r.remarks || '—'}</td>
                      <td className="mono">{r.material_code || '—'}</td>
                      <td style={{ maxWidth: 320, whiteSpace: 'normal' }}>{r.description || '—'}</td>
                      <td>{r.unit || '—'}</td>
                      <td className="num">{rate(r.unit_rate)}</td>
                      <td className="num">{qty(r.quantity)}</td>
                      <td className="num"><strong>{money(r.total_amount)}</strong></td>
                      <td>
                        <div className="cell-actions">
                          <button className="icon-btn" title="Edit purchase" onClick={() => openForm(r.purchase)}><Pencil size={14} /></button>
                          {r.order_id ? <button className="icon-btn" title="Open order" onClick={() => navigate(`/orders/${r.order_id}`)}><Eye size={14} /></button> : null}
                          <button className="icon-btn" title="Remove purchase" onClick={() => remove(r.purchase)}><Trash2 size={14} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && <Empty icon={ShoppingCart} title="No purchases"
                message="Click Purchase Material to paste Excel rows and save a purchase." />}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>
    </>
  )
}
