import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertTriangle, ChevronDown, ChevronRight, Copy, Download, FilePlus2,
  FileSpreadsheet, FileText, Pencil, RefreshCw, Trash2, X,
} from 'lucide-react'
import {
  api, downloadShutdownRecordPdf, downloadShutdownRegister,
} from '../api'
import { useToast } from '../components/Toast'
import { Badge, Card, Empty, Loading, Modal, SearchBox, Spinner } from '../components/ui'
import { fmtDate, statusTone, todayISO } from '../utils'
import DateInput from '../components/DateInput'

const STATUSES = ['Draft', 'Issued', 'In Progress', 'Completed', 'Cancelled']
const CHIPS = ['All', ...STATUSES]
const PERIOD_PRESETS = [
  { key: 'this-month', label: 'This Month' },
  { key: 'last-month', label: 'Last Month' },
  { key: 'last-30', label: 'Last 30 Days' },
  { key: 'this-quarter', label: 'This Quarter' },
  { key: 'this-year', label: 'This Year' },
]

const pad2 = (n) => String(n).padStart(2, '0')
const isoOf = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
const monthRange = (year, month) => {
  const last = new Date(year, month, 0).getDate()
  return { from: `${year}-${pad2(month)}-01`, to: `${year}-${pad2(month)}-${pad2(last)}` }
}
const presetRange = (key, now = new Date()) => {
  const y = now.getFullYear()
  const m = now.getMonth() + 1
  if (key === 'this-month') return monthRange(y, m)
  if (key === 'last-month') {
    const prev = new Date(y, m - 2, 1)
    return monthRange(prev.getFullYear(), prev.getMonth() + 1)
  }
  if (key === 'last-30') {
    const start = new Date(now)
    start.setDate(start.getDate() - 29)
    return { from: isoOf(start), to: isoOf(now) }
  }
  if (key === 'this-quarter') {
    const startMonth = Math.floor((m - 1) / 3) * 3 + 1
    return { from: monthRange(y, startMonth).from, to: monthRange(y, startMonth + 2).to }
  }
  if (key === 'this-year') {
    return { from: `${y}-01-01`, to: `${y}-12-31` }
  }
  return { from: '', to: '' }
}

const workmenInt = (value) => {
  const digits = String(value == null ? '' : value).replace(/[^\d]/g, '')
  return digits ? parseInt(digits, 10) : 0
}

const timeRange = (row) => {
  if (row.start_time && row.end_time) return `${row.start_time} \u2013 ${row.end_time}`
  return row.start_time || row.end_time || '\u2014'
}

export default function ShutdownList() {
  const toast = useToast()
  const navigate = useNavigate()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [filters, setFilters] = useState({
    from: '', to: '', division: '', q: '', status: 'All',
  })
  const [preset, setPreset] = useState('')
  const [view, setView] = useState('all')
  const [includeDrafts, setIncludeDrafts] = useState(false)
  const [summary, setSummary] = useState(null)
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [summaryError, setSummaryError] = useState('')
  const [activeDivision, setActiveDivision] = useState('')
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [statusBusy, setStatusBusy] = useState({})

  const loadItems = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (filters.from) params.set('from', filters.from)
      if (filters.to) params.set('to', filters.to)
      if (filters.division) params.set('division', filters.division)
      if (filters.q.trim()) params.set('q', filters.q.trim())
      if (filters.status && filters.status !== 'All') params.set('status', filters.status)
      const qs = params.toString()
      const data = await api.get(`/shutdowns${qs ? `?${qs}` : ''}`)
      setItems(Array.isArray(data) ? data : (data.items || []))
    } catch (e) {
      setError(e.message || 'Unable to load shutdowns.')
      setItems([])
    } finally {
      setLoading(false)
    }
  }, [filters])

  const loadSummary = useCallback(async () => {
    setSummaryLoading(true)
    setSummaryError('')
    try {
      const params = new URLSearchParams()
      if (filters.from) params.set('from', filters.from)
      if (filters.to) params.set('to', filters.to)
      if (filters.division) params.set('division', filters.division)
      if (filters.q.trim()) params.set('q', filters.q.trim())
      if (filters.status && filters.status !== 'All') params.set('status', filters.status)
      params.set('include_drafts', includeDrafts ? 'true' : 'false')
      const data = await api.get(`/shutdowns/summary-by-division?${params.toString()}`)
      setSummary(data)
    } catch (e) {
      setSummaryError(e.message || 'Unable to load the division-wise summary.')
      setSummary(null)
    } finally {
      setSummaryLoading(false)
    }
  }, [filters, includeDrafts])

  useEffect(() => {
    const timer = setTimeout(() => { loadItems() }, 200)
    return () => clearTimeout(timer)
  }, [loadItems])

  useEffect(() => {
    const timer = setTimeout(() => { loadSummary() }, 200)
    return () => clearTimeout(timer)
  }, [loadSummary])

  const divisionOptions = useMemo(() => {
    const set = new Set()
    items.forEach((row) => {
      if ((row.division || '').trim()) set.add(row.division.trim())
    })
    if (summary?.summary) {
      summary.summary.forEach((row) => {
        if (row.division && row.division !== 'Unassigned') set.add(row.division)
      })
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b))
  }, [items, summary])

  const kpis = useMemo(() => {
    const counts = { total: items.length, Issued: 0, 'In Progress': 0, Completed: 0, Cancelled: 0, Draft: 0 }
    let workmen = 0
    items.forEach((row) => {
      const status = row.status || 'Draft'
      if (status in counts) counts[status] += 1
      workmen += workmenInt(row.workmen_count)
    })
    return { ...counts, workmen }
  }, [items])

  const filteredSummary = useMemo(() => {
    const rows = summary?.summary || []
    if (!includeDrafts) return rows
    return rows
  }, [summary, includeDrafts])

  const summaryTotals = useMemo(() => {
    const total = filteredSummary.reduce((acc, row) => {
      acc.total += row.total || 0
      acc.issued += row.issued || 0
      acc.in_progress += row.in_progress || 0
      acc.completed += row.completed || 0
      acc.cancelled += row.cancelled || 0
      acc.draft += row.draft || 0
      acc.workmen += row.workmen || 0
      return acc
    }, { total: 0, issued: 0, in_progress: 0, completed: 0, cancelled: 0, draft: 0, workmen: 0 })
    return total
  }, [filteredSummary])

  const drilldownItems = useMemo(() => {
    if (!activeDivision) return items
    return items.filter((row) => ((row.division || '').trim() || 'Unassigned') === activeDivision)
  }, [items, activeDivision])

  const activePreset = (key) => {
    const now = new Date()
    const range = presetRange(key, now)
    return filters.from === range.from && filters.to === range.to
  }

  const applyPreset = (key) => {
    const range = presetRange(key)
    setPreset(key)
    setActiveDivision('')
    setFilters((prev) => ({ ...prev, from: range.from, to: range.to }))
  }

  const clearFilters = () => {
    setPreset('')
    setActiveDivision('')
    setFilters({ from: '', to: '', division: '', q: '', status: 'All' })
  }

  const exportRegister = async (format) => {
    setBusy(format)
    try {
      const payload = {
        format,
        from: filters.from || undefined,
        to: filters.to || undefined,
        division: filters.division || undefined,
        q: filters.q.trim() || undefined,
        status: filters.status && filters.status !== 'All' ? filters.status : undefined,
        include_drafts: includeDrafts ? 'true' : 'false',
      }
      await downloadShutdownRegister(payload)
      toast.success(format === 'pdf' ? 'Shutdown register PDF downloaded.' : 'Shutdown register Excel downloaded.')
    } catch (e) {
      toast.error(e.message || 'Unable to export the shutdown register.')
    } finally {
      setBusy('')
    }
  }

  const changeStatus = async (row, status) => {
    if (!status || status === row.status) return
    setStatusBusy((prev) => ({ ...prev, [row.id]: true }))
    try {
      const updated = await api.patch(`/shutdowns/${row.id}/status`, { status })
      setItems((prev) => prev.map((r) => (r.id === row.id ? { ...r, ...updated } : r)))
      toast.success(`${row.tracking_id || 'Shutdown'} marked ${updated.status}.`)
      loadSummary()
    } catch (e) {
      toast.error(e.message || 'Unable to update the status.')
    } finally {
      setStatusBusy((prev) => {
        const next = { ...prev }
        delete next[row.id]
        return next
      })
    }
  }

  const duplicateRow = async (row) => {
    setBusy(`dup-${row.id}`)
    try {
      const created = await api.post(`/shutdowns/${row.id}/duplicate`, {})
      toast.success(`Duplicated as Draft ${created.tracking_id}. Open it to update the details.`)
      await loadItems()
      if (view === 'summary') loadSummary()
    } catch (e) {
      toast.error(e.message || 'Unable to duplicate the shutdown.')
    } finally {
      setBusy('')
    }
  }

  const downloadPdf = async (row) => {
    setBusy(`pdf-${row.id}`)
    try {
      await downloadShutdownRecordPdf(row.id)
      toast.success(`Downloading ${row.tracking_id || 'shutdown'} PDF.`)
      await loadItems()
      if (view === 'summary') loadSummary()
    } catch (e) {
      toast.error(e.message || 'Unable to download the PDF.')
    } finally {
      setBusy('')
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await api.del(`/shutdowns/${deleteTarget.id}`)
      toast.success(`${deleteTarget.tracking_id || 'Shutdown'} deleted.`)
      setDeleteTarget(null)
      await loadItems()
      loadSummary()
    } catch (e) {
      toast.error(e.message || 'Unable to delete the shutdown.')
    } finally {
      setDeleting(false)
    }
  }

  const openEditor = (row, { fromList = false } = {}) => {
    navigate(`/templates/shutdown?id=${row.id}${fromList ? '&from=list' : ''}`)
  }

  const openSummaryDivision = (division) => {
    setActiveDivision(division)
    setPreset('')
    setFilters((prev) => ({ ...prev, division, q: '', status: 'All' }))
    setView('all')
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Shutdown List</h1>
          <p>Track every Safety Induction shutdown, update its status and review Division-wise Summary.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-ghost" onClick={() => loadItems()} disabled={loading}>
            {loading ? <Spinner size={15} /> : <RefreshCw size={15} />} Refresh
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => exportRegister('xlsx')} disabled={!!busy}>
            {busy === 'xlsx' ? <Spinner size={15} /> : <FileSpreadsheet size={15} />} Export Excel
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => exportRegister('pdf')} disabled={!!busy}>
            {busy === 'pdf' ? <Spinner size={15} /> : <FileText size={15} />} Export PDF
          </button>
          <Link to="/templates/shutdown" className="btn btn-primary">
            <FilePlus2 size={16} /> New Shutdown Form
          </Link>
        </div>
      </div>

      <div className="pay-kpi-bar sh-kpi-bar" aria-label="Shutdown summary">
        <div className="pay-kpi-main sh-kpi-main">
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Total Shutdowns</span>
            <strong className="pay-kpi-value">{kpis.total}</strong>
            <small className="pay-kpi-sub">{kpis.workmen} workmen deployed</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Issued</span>
            <strong className="pay-kpi-value">{kpis.Issued}</strong>
            <small className="pay-kpi-sub">Waiting to start</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">In Progress</span>
            <strong className="pay-kpi-value">{kpis['In Progress']}</strong>
            <small className="pay-kpi-sub">Work underway</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Completed</span>
            <strong className="pay-kpi-value">{kpis.Completed}</strong>
            <small className="pay-kpi-sub">Safety work closed</small>
          </div>
        </div>
      </div>

      <Card className="sh-filter-card">
        <div className="pay-period-presets" role="group" aria-label="Period presets">
          {PERIOD_PRESETS.map((p) => (
            <button key={p.key} type="button"
              className={`pay-preset ${activePreset(p.key) ? 'active' : ''}`}
              aria-pressed={activePreset(p.key)}
              onClick={() => applyPreset(p.key)}>
              {p.label}
            </button>
          ))}
        </div>
        <div className="sh-filter-row">
          <label className="sh-date-field">
            <span>From</span>
            <DateInput className="input" value={filters.from}
              onChange={(e) => { setPreset(''); setFilters((prev) => ({ ...prev, from: e.target.value })) }} />
          </label>
          <label className="sh-date-field">
            <span>To</span>
            <DateInput className="input" value={filters.to}
              onChange={(e) => { setPreset(''); setFilters((prev) => ({ ...prev, to: e.target.value })) }} />
          </label>
          <select className="select sh-div-select" value={filters.division}
            onChange={(e) => { setPreset(''); setActiveDivision(e.target.value); setFilters((prev) => ({ ...prev, division: e.target.value })) }}>
            <option value="">All divisions</option>
            {divisionOptions.map((name) => <option key={name} value={name}>{name}</option>)}
            <option value="Unassigned">Unassigned</option>
          </select>
          <SearchBox value={filters.q} onChange={(value) => setFilters((prev) => ({ ...prev, q: value }))}
            placeholder="Search tracking ID, memo, feeder, subject..." />
          <button type="button" className="btn btn-ghost btn-sm" onClick={clearFilters}>
            <X size={14} /> Clear
          </button>
        </div>
        <div className="sh-filter-bottom">
          <div className="pay-sheet-chips" aria-label="Status filter">
            {CHIPS.map((status) => (
              <button key={status} type="button"
                className={`pay-sheet-chip ${filters.status === status ? 'active' : ''}`}
                onClick={() => setFilters((prev) => ({ ...prev, status }))}>
                {status}
              </button>
            ))}
          </div>
          <div className="reg-seg" role="group" aria-label="Shutdown view mode">
            <button type="button" className={view === 'all' ? 'active' : ''} onClick={() => setView('all')}>
              <FileText size={14} /> All Shutdowns
            </button>
            <button type="button" className={view === 'summary' ? 'active' : ''} onClick={() => setView('summary')}>
              <FileSpreadsheet size={14} /> Division-wise Summary
            </button>
          </div>
        </div>
      </Card>

      {view === 'summary' && (
        <Card className="sh-summary-card">
          <div className="card-head sh-summary-head">
            <div className="shutdown-card-title">
              <FileSpreadsheet size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>Division-wise Summary</h3>
                <p>Drafts are hidden by default. Click a division to see its shutdowns.</p>
              </div>
            </div>
            <label className="sh-include-drafts">
              <input type="checkbox" checked={includeDrafts}
                onChange={(e) => setIncludeDrafts(e.target.checked)} />
              Include Drafts
            </label>
          </div>
          <div className="card-body sh-summary-body">
            {summaryLoading ? (
              <Loading label="Building the division summary..." />
            ) : summaryError ? (
              <div className="sh-inline-error">
                <AlertTriangle size={18} />
                <p>{summaryError}</p>
                <button type="button" className="btn btn-ghost btn-sm" onClick={loadSummary}>Retry</button>
              </div>
            ) : filteredSummary.length === 0 ? (
              <Empty icon={FileSpreadsheet} title="No shutdowns to summarise"
                message="Create or issue a shutdown form for the selected period, or include drafts to see draft entries." />
            ) : (
              <div className="table-wrap">
                <table className="data sh-summary-table">
                  <thead>
                    <tr>
                      <th>Division</th>
                      <th className="num">Total Shutdowns</th>
                      <th className="num">Issued</th>
                      <th className="num">In Progress</th>
                      <th className="num">Completed</th>
                      <th className="num">Cancelled</th>
                      <th className="num">Total Workmen Deployed</th>
                      <th>View</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredSummary.map((row) => (
                      <tr key={row.division} className="sh-summary-row" onClick={() => openSummaryDivision(row.division)}>
                        <td><strong>{row.division}</strong></td>
                        <td className="num">{row.total}</td>
                        <td className="num">{row.issued}</td>
                        <td className="num">{row.in_progress}</td>
                        <td className="num">{row.completed}</td>
                        <td className="num">{row.cancelled}</td>
                        <td className="num">{row.workmen}</td>
                        <td>
                          <button type="button" className="btn btn-ghost btn-sm"
                            onClick={(e) => { e.stopPropagation(); openSummaryDivision(row.division) }}>
                            View shutdowns <ChevronRight size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr className="sh-summary-total">
                      <td><strong>TOTAL</strong></td>
                      <td className="num">{summaryTotals.total}</td>
                      <td className="num">{summaryTotals.issued}</td>
                      <td className="num">{summaryTotals.in_progress}</td>
                      <td className="num">{summaryTotals.completed}</td>
                      <td className="num">{summaryTotals.cancelled}</td>
                      <td className="num">{summaryTotals.workmen}</td>
                      <td />
                    </tr>
                  </tfoot>
                </table>
              </div>
            )}
          </div>
        </Card>
      )}

      {view === 'all' && (
        <Card className="sh-list-card">
          <div className="card-head sh-list-head">
            <div className="shutdown-card-title">
              <FileText size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>All Shutdowns <span className="sh-count">{activeDivision ? drilldownItems.length : items.length}</span></h3>
                <p>
                  {activeDivision
                    ? `Showing shutdowns for ${activeDivision}.`
                    : 'Every issued, in-progress, completed and draft shutdown.'}
                </p>
              </div>
            </div>
            {activeDivision && (
              <button type="button" className="btn btn-ghost btn-sm"
                onClick={() => { setActiveDivision(''); setFilters((prev) => ({ ...prev, division: '' })) }}>
                <X size={14} /> Clear division filter
              </button>
            )}
          </div>
          <div className="card-body sh-list-body">
            {loading ? (
              <Loading label="Loading shutdowns..." />
            ) : error ? (
              <div className="sh-inline-error">
                <AlertTriangle size={18} />
                <p>{error}</p>
                <button type="button" className="btn btn-ghost btn-sm" onClick={loadItems}>Retry</button>
              </div>
            ) : drilldownItems.length === 0 ? (
              <Empty icon={FileText} title="No shutdowns found"
                message="Try widening the period, clearing filters, or create a new shutdown form."
                action={(
                  <Link to="/templates/shutdown" className="btn btn-primary">
                    <FilePlus2 size={15} /> New Shutdown Form
                  </Link>
                )} />
            ) : (
              <div className="table-wrap">
                <table className="data sh-table">
                  <thead>
                    <tr>
                      <th>Tracking ID</th>
                      <th>Date</th>
                      <th>Time</th>
                      <th>Division</th>
                      <th>Work / Subject</th>
                      <th>Feeder / Location</th>
                      <th className="num">Workmen</th>
                      <th>Memo / L.O.I.</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {drilldownItems.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <div className="cell-main">
                            <strong>{row.tracking_id || '\u2014'}</strong>
                            {row.order_ref && <small>{row.order_ref}</small>}
                          </div>
                        </td>
                        <td>{fmtDate(row.shutdown_date)}</td>
                        <td>{timeRange(row)}</td>
                        <td>{row.division || '\u2014'}</td>
                        <td>
                          <div className="cell-main sh-subject-cell">
                            <span>{row.work_subject || '\u2014'}</span>
                          </div>
                        </td>
                        <td>
                          <div className="cell-main">
                            <span>{row.feeder || '\u2014'}</span>
                            {row.location && <small>{row.location}</small>}
                          </div>
                        </td>
                        <td className="num">{workmenInt(row.workmen_count) || '\u2014'}</td>
                        <td>
                          <div className="cell-main">
                            <span>{row.memo_no || '\u2014'}</span>
                            {row.loi_no && <small>{row.loi_no}</small>}
                          </div>
                        </td>
                        <td>
                          <div className="sh-status-cell">
                            <Badge tone={statusTone(row.status || 'Draft')}>{row.status || 'Draft'}</Badge>
                            <select
                              className="select sh-status-select"
                              value={row.status || 'Draft'}
                              disabled={!!statusBusy[row.id]}
                              aria-label={`Change status for ${row.tracking_id || 'shutdown'}`}
                              onChange={(e) => changeStatus(row, e.target.value)}
                            >
                              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                            </select>
                          </div>
                        </td>
                        <td>
                          <div className="cell-actions shutdown-row-actions">
                            <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy}
                              onClick={() => openEditor(row, { fromList: true })}>
                              <Pencil size={14} /> Edit
                            </button>
                            <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy || busy === `dup-${row.id}`}
                              onClick={() => duplicateRow(row)}>
                              {busy === `dup-${row.id}` ? <Spinner size={14} /> : <Copy size={14} />} Duplicate
                            </button>
                            <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy}
                              onClick={() => downloadPdf(row)}>
                              {busy === `pdf-${row.id}` ? <Spinner size={14} /> : <Download size={14} />} PDF
                            </button>
                            <button type="button" className="icon-btn danger" title="Delete shutdown"
                              disabled={!!busy} onClick={() => setDeleteTarget(row)}>
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {activeDivision && drilldownItems.length > 0 && (
              <div className="sh-drilldown-note">
                <ChevronDown size={14} /> Showing {drilldownItems.length} shutdown(s) for {activeDivision} &middot;
                <button type="button" className="sh-link-btn" onClick={() => { setActiveDivision(''); setFilters((prev) => ({ ...prev, division: '' })) }}>
                  show all divisions
                </button>
              </div>
            )}
          </div>
        </Card>
      )}

      <Modal
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete shutdown?"
        size="sm"
        footer={(
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setDeleteTarget(null)} disabled={deleting}>Cancel</button>
            <button type="button" className="btn btn-danger" onClick={confirmDelete} disabled={deleting}>
              {deleting ? <Spinner size={15} /> : <Trash2 size={15} />} Delete
            </button>
          </>
        )}
      >
        <p className="confirm-text">
          {deleteTarget?.tracking_id ? `Shutdown ${deleteTarget.tracking_id}` : 'This shutdown'} will be permanently removed from the Shutdown List. This cannot be undone.
        </p>
      </Modal>
    </>
  )
}
