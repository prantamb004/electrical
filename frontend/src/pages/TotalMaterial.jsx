import { Fragment, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Package, Eye, ArrowUpDown, IndianRupee, Boxes, ChevronDown, ChevronRight, FileSpreadsheet } from 'lucide-react'
import { api, downloadMaterialMovementReport } from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, SearchBox, Pagination, Empty, Tabs, Spinner } from '../components/ui'
import { inr, inr2, fmtDate, siteLabel } from '../utils'
import { OrgSiteFilters } from '../components/OrgSiteFields'
import { matchesOrgFilters } from '../orderMaterials'
import { consolidateLots, sourceDisplayName, sourceTone } from '../inventory'

const SOURCE_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'order', label: 'Order Material' },
  { key: 'purchased', label: 'Purchased Material' },
  { key: 'stock', label: 'Stock' },
]

function num(v) {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

function qty(v) {
  if (v == null || v === '') return 0
  return v
}

function money(v) {
  return v == null || v === '' ? '—' : inr(v)
}

function rate(v) {
  return v == null || v === '' ? '—' : inr2(v)
}

function lotsOf(group, type) {
  return (group.lots || []).filter((lot) => lot.source_type === type)
}

function SourceSection({ title, tone, count, children, empty }) {
  return (
    <div className={`source-detail source-detail-${tone}`}>
      <div className="source-detail-head">
        <strong>{title}</strong>
        <Badge tone={tone}>{count} record{count === 1 ? '' : 's'}</Badge>
      </div>
      {count === 0 ? <p className="muted small">{empty}</p> : children}
    </div>
  )
}

function OrderDetails({ lots, onOpen }) {
  return (
    <SourceSection title="Order Material Details" tone="info" count={lots.length} empty="No matching Order Material records.">
      <div className="table-wrap">
        <table className="data nested">
          <thead><tr>
            <th>Work Order</th><th>Division / Project</th><th>Material Code</th><th>Description</th>
            <th>Unit</th><th className="num">Approved Qty</th><th className="num">Received</th>
            <th className="num">Returned</th><th className="num">Net</th><th className="num">Consumed</th>
            <th className="num">Available</th><th className="num">Rate</th><th className="num">Amount</th><th></th>
          </tr></thead>
          <tbody>
            {lots.map((m) => (
              <tr key={m.key}>
                <td>
                  <div className="cell-main">
                    <strong className="mono">{m.order_number || '—'}</strong>
                    <small>{fmtDate(m.date) || '—'}</small>
                  </div>
                </td>
                <td>
                  <div className="cell-main">
                    <strong>{m.division_name || '—'}</strong>
                    <small>{m.project_name || m.project || siteLabel(m)}</small>
                    {(m.po_number || m.network_number || m.reservation_number || m.req_no) ? (
                      <small>
                        {[m.req_no && `Req ${m.req_no}`, m.network_number && `Network ${m.network_number}`, m.po_number && `PO ${m.po_number}`, m.reservation_number && `Res ${m.reservation_number}`].filter(Boolean).join(' · ')}
                      </small>
                    ) : null}
                  </div>
                </td>
                <td className="mono">{m.material_code || '—'}</td>
                <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.name || '—'}</td>
                <td>{m.unit || '—'}</td>
                <td className="num">{qty(m.approved_quantity)}</td>
                <td className="num">{qty(m.received)}</td>
                <td className="num">{qty(m.returned)}</td>
                <td className="num">{qty(m.net)}</td>
                <td className="num">{qty(m.consumed)}</td>
                <td className="num"><strong>{qty(m.available)}</strong></td>
                <td className="num">{rate(m.rate)}</td>
                <td className="num">{money(m.amount)}</td>
                <td>
                  {m.order_id ? (
                    <button className="icon-btn" title="Open order" onClick={() => onOpen(m)}><Eye size={14} /></button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </SourceSection>
  )
}

function PurchasedDetails({ lots, onOpen }) {
  return (
    <SourceSection title="Purchased Material Details" tone="success" count={lots.length} empty="No matching Purchased Material records.">
      <div className="table-wrap">
        <table className="data nested">
          <thead><tr>
            <th>Purchased Invoice No</th><th>Purchased Date</th><th>Order Number</th><th>Material Code</th>
            <th>Description</th><th>Unit</th><th className="num">Purchased Qty</th><th className="num">Consumed</th>
            <th className="num">Available</th><th className="num">Rate</th><th className="num">Amount</th><th>Remarks</th><th></th>
          </tr></thead>
          <tbody>
            {lots.map((m) => (
              <tr key={m.key}>
                <td className="mono"><strong>{m.purchase_number || m.source_label || '—'}</strong></td>
                <td className="nowrap">{fmtDate(m.purchase_date || m.date)}</td>
                <td className="mono">{m.order_number || '—'}</td>
                <td className="mono">{m.material_code || '—'}</td>
                <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.name || '—'}</td>
                <td>{m.unit || '—'}</td>
                <td className="num">{qty(m.quantity)}</td>
                <td className="num">{qty(m.consumed)}</td>
                <td className="num"><strong>{qty(m.available)}</strong></td>
                <td className="num">{rate(m.rate)}</td>
                <td className="num">{money(m.amount)}</td>
                <td style={{ maxWidth: 180, whiteSpace: 'normal' }}>{m.remarks || '—'}</td>
                <td>
                  <button className="icon-btn" title="Open purchased material" onClick={() => onOpen(m)}><Eye size={14} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </SourceSection>
  )
}

function StockDetails({ lots, onOpen }) {
  return (
    <SourceSection title="Stock Details" tone="violet" count={lots.length} empty="No matching Stock records.">
      <div className="table-wrap">
        <table className="data nested">
          <thead><tr>
            <th>Stock Date</th><th>Material Code</th><th>Description</th><th>Unit</th>
            <th className="num">Stock Qty</th><th className="num">Reserved</th><th className="num">Available</th>
            <th className="num">Rate</th><th className="num">Stock Value</th><th>Remarks</th><th>Status</th><th></th>
          </tr></thead>
          <tbody>
            {lots.map((m) => (
              <tr key={m.key}>
                <td className="nowrap">{fmtDate(m.date) || '—'}</td>
                <td className="mono">{m.material_code || '—'}</td>
                <td style={{ maxWidth: 240, whiteSpace: 'normal' }}>{m.name || '—'}</td>
                <td>{m.unit || '—'}</td>
                <td className="num">{qty(m.quantity)}</td>
                <td className="num">{qty(m.consumed)}</td>
                <td className="num"><strong>{qty(m.available)}</strong></td>
                <td className="num">{rate(m.rate)}</td>
                <td className="num">{money(m.amount)}</td>
                <td style={{ maxWidth: 180, whiteSpace: 'normal' }}>{m.remarks || m.project || '—'}</td>
                <td><Badge tone={m.status === 'Low stock' ? 'warn' : 'success'}>{m.status || 'In stock'}</Badge></td>
                <td>
                  <button className="icon-btn" title="Open stock" onClick={() => onOpen(m)}><Eye size={14} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </SourceSection>
  )
}

export default function TotalMaterial() {
  const [lots, setLots] = useState([])
  const [ledger, setLedger] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [woDraft, setWoDraft] = useState('')
  const [woSearch, setWoSearch] = useState('')
  const [exportBusy, setExportBusy] = useState(false)
  const [sourceFilter, setSourceFilter] = useState('all')
  const [view, setView] = useState('inventory')
  const [orgFilters, setOrgFilters] = useState({ division_id: '', supply_id: '', substation_id: '' })
  const [divisions, setDivisions] = useState([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(15)
  const [sort, setSort] = useState({ key: 'material_code', dir: 'asc' })
  const [expanded, setExpanded] = useState({})
  const toast = useToast()
  const navigate = useNavigate()

  useEffect(() => {
    setLoading(true)
    Promise.all([
      api.get('/inventory-lots'),
      api.get('/material-consumptions').catch(() => []),
      api.get('/divisions').catch(() => []),
    ]).then(([rows, txns, divs]) => {
      setLots(rows || [])
      setLedger(txns || [])
      setDivisions(divs || [])
    }).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const filteredLots = useMemo(() => {
    return lots.filter((m) => {
      if (!matchesOrgFilters(m, orgFilters)) return false
      if (woSearch) {
        const needle = woSearch.toLowerCase()
        if (!(m.order_number || '').toLowerCase().includes(needle)) return false
      }
      if (search) {
        const t = search.toLowerCase()
        const hay = `${m.material_code || ''} ${m.name || ''}`
        if (!hay.toLowerCase().includes(t)) return false
      }
      return true
    })
  }, [lots, search, orgFilters, woSearch])

  const grouped = useMemo(() => consolidateLots(filteredLots), [filteredLots])

  const filtered = useMemo(() => {
    let out = grouped
    if (sourceFilter === 'order') out = grouped.filter((g) => num(g.order_quantity) > 0)
    else if (sourceFilter === 'purchased') out = grouped.filter((g) => num(g.purchased_quantity) > 0)
    else if (sourceFilter === 'stock') out = grouped.filter((g) => num(g.stock_quantity) > 0)
    return [...out].sort((a, b) => {
      const av = a[sort.key]; const bv = b[sort.key]
      if (typeof av === 'string' || typeof bv === 'string') {
        return sort.dir === 'asc' ? String(av || '').localeCompare(String(bv || '')) : String(bv || '').localeCompare(String(av || ''))
      }
      return sort.dir === 'asc' ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
    })
  }, [grouped, sort, sourceFilter])

  const filteredLedger = useMemo(() => {
    if (!search) return ledger
    const t = search.toLowerCase()
    return ledger.filter((row) => (
      `${row.transaction_number} ${row.assignment_code} ${row.material_code} ${row.material_name} ${row.source}`.toLowerCase().includes(t)
    ))
  }, [ledger, search])

  useEffect(() => { setPage(1) }, [search, orgFilters, pageSize, view, sourceFilter, woSearch])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const pagedLedger = filteredLedger.slice((page - 1) * pageSize, page * pageSize)
  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))
  const totals = useMemo(() => ({
    amount: grouped.reduce((s, m) => s + num(m.total_amount), 0),
    available: grouped.reduce((s, m) => s + num(m.total_available), 0),
    order: grouped.reduce((s, m) => s + num(m.order_quantity), 0),
    purchased: grouped.reduce((s, m) => s + num(m.purchased_quantity), 0),
    stock: grouped.reduce((s, m) => s + num(m.stock_quantity), 0),
  }), [grouped])

  const openLot = (m) => {
    if (m.source === 'Stock' || m.source_type === 'stock') navigate('/materials/stock')
    else if (m.order_id) navigate(`/orders/${m.order_id}`)
    else if (m.source === 'Purchased' || m.source_type === 'purchased') navigate('/materials/purchased')
    else if (m.assignment_id) navigate(`/assignments/${m.assignment_id}`)
  }

  const toggleGroup = (key) => setExpanded((cur) => ({ ...cur, [key]: !cur[key] }))

  const applyWoSearch = (e) => {
    e?.preventDefault()
    setWoSearch(woDraft.trim())
  }

  const resetWoSearch = () => {
    setWoDraft('')
    setWoSearch('')
  }

  const downloadExcel = async () => {
    if (exportBusy) return
    setExportBusy(true)
    try {
      await downloadMaterialMovementReport({
        work_order: woSearch,
        search,
        source_type: sourceFilter === 'all' ? '' : sourceFilter,
        division_id: orgFilters.division_id,
        supply_id: orgFilters.supply_id,
        substation_id: orgFilters.substation_id,
      })
      toast.success('Material Movement Report downloaded')
    } catch (err) {
      toast.error(err.message || 'Unable to download Excel report')
    } finally {
      setExportBusy(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Total Material</h1>
          <p>One row per material code and unit. Quantities are remaining available from Order Material, Purchased Material and Stock.</p>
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
          <div className="stat-top"><span className="stat-label">Materials</span><span className="stat-icon"><Boxes size={17} /></span></div>
          <div className="stat-value">{grouped.length}</div>
          <div className="stat-foot"><span className="stat-sub">Grouped by material code and unit</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Total available</span><span className="stat-icon"><Package size={17} /></span></div>
          <div className="stat-value" style={{ fontSize: 18, lineHeight: 1.35 }}>Order {totals.order} · Purchased {totals.purchased} · Stock {totals.stock}</div>
          <div className="stat-foot"><span className="stat-sub">Remaining quantity by source</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Inventory value</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totals.amount)}</div>
          <div className="stat-foot"><span className="stat-sub">Value of remaining quantity only</span></div>
        </div>
      </div>

      <Card>
        <Tabs active={view} onChange={setView} tabs={[
          { key: 'inventory', label: 'Total Material', count: grouped.length },
          { key: 'ledger', label: 'Consumption ledger', count: ledger.length },
        ]} />
        {view === 'inventory' && (
          <form className="wo-search-bar" onSubmit={applyWoSearch}>
            <label className="wo-search-label" htmlFor="wo-number-search">Work Order Number</label>
            <input
              id="wo-number-search"
              className="input wo-search-input"
              value={woDraft}
              onChange={(e) => setWoDraft(e.target.value)}
              placeholder="Search by work order number..."
            />
            <button type="submit" className="btn btn-primary btn-sm">Search</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetWoSearch} disabled={!woDraft && !woSearch}>Reset</button>
          </form>
        )}
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder={view === 'ledger' ? 'Search transaction, assignment, material...' : 'Search material code or description...'} />
          {view === 'inventory' && (
            <>
              <select className="select" style={{ width: 200 }} value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
                {SOURCE_FILTERS.map((opt) => <option key={opt.key} value={opt.key}>{opt.label}</option>)}
              </select>
              <OrgSiteFilters filters={orgFilters} setFilters={setOrgFilters} divisions={divisions} />
            </>
          )}
        </div>
        {loading ? <Loading label="Loading materials..." /> : view === 'ledger' ? (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr>
                  <th>Transaction ID</th>
                  <th>Assignment</th>
                  <th>Assignment date</th>
                  <th>Material</th>
                  <th>Source</th>
                  <th className="num">Quantity</th>
                  <th>Type</th>
                  <th>Transaction date</th>
                </tr></thead>
                <tbody>
                  {pagedLedger.map((row) => (
                    <tr key={row.id}>
                      <td className="mono">{row.transaction_number}</td>
                      <td className="mono">{row.assignment_code || '—'}</td>
                      <td>{fmtDate(row.assignment_date) || '—'}</td>
                      <td>
                        <div className="cell-main">
                          <strong>{row.material_name || '—'}</strong>
                          <small>{row.material_code || '—'}</small>
                        </div>
                      </td>
                      <td><Badge tone={sourceTone(row.source_type || row.source)}>{sourceDisplayName(row.source_type) || row.source}</Badge></td>
                      <td className="num">{row.quantity} {row.unit || ''}</td>
                      <td><Badge tone={row.transaction_type === 'reversal' ? 'warn' : 'success'}>{row.transaction_type === 'reversal' ? 'Reversal' : 'Consumption'}</Badge></td>
                      <td>{fmtDate(row.transaction_date) || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filteredLedger.length === 0 && <Empty icon={Package} title="No consumption yet"
                message="Assignment material deductions and restorations will appear here." />}
            </div>
            {filteredLedger.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filteredLedger.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        ) : (
          <>
            <div className="table-wrap">
              <table className="data total-material-table">
                <thead><tr>
                  <th>SL No</th>
                  <th className="sortable" onClick={() => toggleSort('material_code')}>Material Code <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th className="sortable" onClick={() => toggleSort('name')}>Description <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                  <th>Unit</th>
                  <th className="sortable num" onClick={() => toggleSort('order_quantity')}>Order Material Qty</th>
                  <th className="sortable num" onClick={() => toggleSort('purchased_quantity')}>Purchased Material Qty</th>
                  <th className="sortable num" onClick={() => toggleSort('stock_quantity')}>Stock Qty</th>
                  <th className="sortable num" onClick={() => toggleSort('total_available')}>Total Available Qty</th>
                  <th></th>
                </tr></thead>
                <tbody>
                  {paged.map((g, i) => {
                    const orderLots = lotsOf(g, 'order')
                    const purchasedLots = lotsOf(g, 'purchased')
                    const stockLots = lotsOf(g, 'stock')
                    return (
                      <Fragment key={g.key}>
                        <tr className="clickable" onClick={() => toggleGroup(g.key)}>
                          <td>{(page - 1) * pageSize + i + 1}</td>
                          <td className="mono">{g.material_code || '—'}</td>
                          <td>
                            <div className="cell-main">
                              <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                                {expanded[g.key] ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                                {g.name || '—'}
                              </strong>
                              <small>{g.lots.length} source record{g.lots.length === 1 ? '' : 's'}</small>
                            </div>
                          </td>
                          <td>{g.unit || '—'}</td>
                          <td className="num">{qty(g.order_quantity)}</td>
                          <td className="num">{qty(g.purchased_quantity)}</td>
                          <td className="num">{qty(g.stock_quantity)}</td>
                          <td className="num total-available"><strong>{qty(g.total_available)}</strong></td>
                          <td onClick={(e) => e.stopPropagation()}>
                            <button className="icon-btn" title="View source details" onClick={() => toggleGroup(g.key)}>
                              {expanded[g.key] ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            </button>
                          </td>
                        </tr>
                        {expanded[g.key] && (
                          <tr className="source-expand-row">
                            <td colSpan={9}>
                              <div className="source-expand">
                                <OrderDetails lots={orderLots} onOpen={openLot} />
                                <PurchasedDetails lots={purchasedLots} onOpen={openLot} />
                                <StockDetails lots={stockLots} onOpen={openLot} />
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
              {filtered.length === 0 && <Empty icon={Package} title={woSearch ? 'No materials found for this work order' : 'No materials'}
                message={woSearch ? `No inventory lots match work order "${woSearch}".` : 'Order materials, purchased materials and stock items will appear here.'} />}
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
