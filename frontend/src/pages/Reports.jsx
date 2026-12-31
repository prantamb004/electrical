import { useEffect, useMemo, useState } from 'react'
import {
  FileBarChart, Download, FileSpreadsheet, FileText, Filter, Printer,
  Table2, CalendarRange, Layers, ClipboardList,
} from 'lucide-react'
import { api, downloadReport } from '../api'
import { useToast } from '../components/Toast'
import { Card, Loading, Empty, Spinner, Pagination } from '../components/ui'
import { useSettings } from '../settings'
import { inr, num, todayISO, monthStart, unitsForDivision } from '../utils'
import DateInput from '../components/DateInput'

const REPORT_CARDS = [
  { key: 'daily-labour', label: 'Daily Labour Allocation', desc: 'Which labourer worked where, per day', icon: CalendarRange },
  { key: 'labour-history', label: 'Labourer-wise Work History', desc: 'Complete work log per labourer', icon: Filter },
  { key: 'order-progress', label: 'Order-wise Work Progress', desc: 'Progress and cost against each order', icon: ClipboardList },
  { key: 'division', label: 'Division-wise Assignments', desc: 'Assignment and cost split by division', icon: Layers },
  { key: 'materials', label: 'Material Requirements & Usage', desc: 'Estimated versus used quantities and cost', icon: Table2 },
  { key: 'expenses', label: 'Daily & Monthly Expenses', desc: 'All expenses with payments and balances', icon: FileText },
  { key: 'costs', label: 'Estimated vs Actual Costs', desc: 'Variance analysis per assignment', icon: FileBarChart },
  { key: 'completed', label: 'Completed Work & Documents', desc: 'Handover-ready completed assignments', icon: FileSpreadsheet },
  { key: 'advances', label: 'Labour Advance Payments', desc: 'Advances given, recovered and outstanding balances', icon: FileBarChart },
  { key: 'consolidated-payroll', label: 'Consolidated Payroll Register', desc: '4-sheet payroll workbook: summary, monthly split, ledger, attendance', icon: FileSpreadsheet },
]

export default function Reports() {
  const { companyName } = useSettings()
  const [type, setType] = useState('costs')
  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [divisions, setDivisions] = useState([])
  const [orders, setOrders] = useState([])
  const [labourers, setLabourers] = useState([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [filters, setFilters] = useState({
    from_date: monthStart(), to_date: todayISO(), division_id: '', supply_id: '', substation_id: '', order_id: '',
    labourer_id: '', status: '', assignment_type: '', payment_method: '', recovery_status: '',
  })
  const toast = useToast()

  useEffect(() => {
    Promise.all([api.get('/divisions'), api.get('/orders'), api.get('/labourers')])
      .then(([d, o, l]) => { setDivisions(d); setOrders(o); setLabourers(l) })
      .catch(() => {})
  }, [])

  const queryString = useMemo(() => {
    const qs = new URLSearchParams({ type })
    Object.entries(filters).forEach(([k, v]) => { if (v) qs.set(k, v) })
    return qs.toString()
  }, [type, filters])

  useEffect(() => {
    setLoading(true)
    setPage(1)
    api.get(`/reports/preview?${queryString}`)
      .then(setPreview)
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }, [queryString]) // eslint-disable-line react-hooks/exhaustive-deps

  const exportReport = async (format) => {
    setBusy(format)
    try {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v))
      await downloadReport(type, format, params)
      toast.success(`${format === 'excel' ? 'Excel' : 'PDF'} report downloaded`)
    } catch (e) {
      toast.error(e.message)
    } finally { setBusy('') }
  }

  const paged = preview?.rows?.slice((page - 1) * pageSize, page * pageSize) || []
  const activeCard = REPORT_CARDS.find((c) => c.key === type)
  const numericCols = useMemo(() => new Set(preview?.numeric_cols || []), [preview])
  const currencyCols = useMemo(() => new Set(preview?.currency_cols || []), [preview])

  return (
    <>
      <div className="page-head no-print">
        <div><h1>Reports</h1><p>Downloadable operational and cost reports in Excel and PDF.</p></div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={() => window.print()}><Printer size={15} /> Print</button>
          <button className="btn btn-ghost" onClick={() => exportReport('pdf')} disabled={!!busy}>
            {busy === 'pdf' ? <Spinner size={15} /> : <FileText size={15} />} Export PDF
          </button>
          <button className="btn btn-primary" onClick={() => exportReport('excel')} disabled={!!busy}>
            {busy === 'excel' ? <Spinner size={15} /> : <FileSpreadsheet size={15} />} Export Excel
          </button>
        </div>
      </div>

      <div className="grid-2 no-print" style={{ marginBottom: 16 }}>
        <Card>
          <div className="card-head"><h3>Report library</h3><span className="small muted">{REPORT_CARDS.length} reports</span></div>
          <div className="card-body" style={{ padding: 10 }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(210px, 1fr))', gap: 8 }}>
              {REPORT_CARDS.map((r) => (
                <button key={r.key} onClick={() => setType(r.key)}
                  style={{
                    textAlign: 'left', border: `1px solid ${type === r.key ? '#a9c7c2' : 'var(--line)'}`,
                    background: type === r.key ? 'var(--primary-soft)' : '#fff', borderRadius: 9,
                    padding: '10px 11px', display: 'flex', gap: 9, alignItems: 'flex-start',
                  }}>
                  <span style={{
                    width: 28, height: 28, borderRadius: 7, flex: '0 0 28px', display: 'grid', placeItems: 'center',
                    background: type === r.key ? '#fff' : 'var(--surface-2)', color: type === r.key ? 'var(--primary)' : 'var(--ink-3)',
                  }}><r.icon size={15} /></span>
                  <span style={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 0 }}>
                    <strong style={{ fontSize: 12.4, fontWeight: 600 }}>{r.label}</strong>
                    <small style={{ fontSize: 11, color: 'var(--ink-3)', lineHeight: 1.35 }}>{r.desc}</small>
                  </span>
                </button>
              ))}
            </div>
          </div>
        </Card>

        <Card>
          <div className="card-head"><h3>Filters</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => setFilters({ from_date: '', to_date: '', division_id: '', supply_id: '', substation_id: '', order_id: '', labourer_id: '', status: '', assignment_type: '', payment_method: '', recovery_status: '' })}>
              Clear all
            </button>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <label className="field"><span className="field-label">From date</span>
                <DateInput className="input" value={filters.from_date} onChange={(_v) => setFilters({ ...filters, from_date: _v })} />
              </label>
              <label className="field"><span className="field-label">To date</span>
                <DateInput className="input" value={filters.to_date} onChange={(_v) => setFilters({ ...filters, to_date: _v })} />
              </label>
              <p className="field-hint" style={{ gridColumn: '1 / -1' }}>
                Assignment dates use the completion date when available, otherwise the assignment work date. Inclusive of From and To.
              </p>
              <label className="field"><span className="field-label">Division</span>
                <select className="select" value={filters.division_id} onChange={(e) => setFilters({ ...filters, division_id: e.target.value, supply_id: '', substation_id: '' })}>
                  <option value="">All divisions</option>
                  {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </label>
              <label className="field"><span className="field-label">Supply</span>
                <select className="select" value={filters.supply_id} disabled={!filters.division_id}
                  onChange={(e) => setFilters({ ...filters, supply_id: e.target.value, substation_id: e.target.value ? '' : filters.substation_id })}>
                  <option value="">All supplies</option>
                  {unitsForDivision(divisions, filters.division_id).supplies.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
                </select>
              </label>
              <label className="field"><span className="field-label">Substation</span>
                <select className="select" value={filters.substation_id} disabled={!filters.division_id}
                  onChange={(e) => setFilters({ ...filters, substation_id: e.target.value, supply_id: e.target.value ? '' : filters.supply_id })}>
                  <option value="">All substations</option>
                  {unitsForDivision(divisions, filters.division_id).substations.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
                </select>
              </label>
              <label className="field"><span className="field-label">Order</span>
                <select className="select" value={filters.order_id} onChange={(e) => setFilters({ ...filters, order_id: e.target.value })}>
                  <option value="">All orders</option>
                  {orders.map((o) => <option key={o.id} value={o.id}>{o.order_number}</option>)}
                </select>
              </label>
              <label className="field"><span className="field-label">Labourer</span>
                <select className="select" value={filters.labourer_id} onChange={(e) => setFilters({ ...filters, labourer_id: e.target.value })}>
                  <option value="">All labourers</option>
                  {labourers.map((l) => <option key={l.id} value={l.id}>{l.full_name}</option>)}
                </select>
              </label>
              <label className="field"><span className="field-label">Assignment type</span>
                <select className="select" value={filters.assignment_type} onChange={(e) => setFilters({ ...filters, assignment_type: e.target.value })}>
                  <option value="">All Types</option>
                  <option value="With Order">With Order</option>
                  <option value="Adhoc">Adhoc</option>
                </select>
              </label>
              <label className="field"><span className="field-label">Status</span>
                <select className="select" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                  <option value="">All statuses</option>
                  {['Not Started', 'In Progress', 'On Hold', 'Completed', 'Cancelled',
                    'Required', 'Requested', 'Purchased', 'Issued', 'Partially Used'].map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              {type === 'advances' && (
                <>
                  <label className="field"><span className="field-label">Recovery status</span>
                    <select className="select" value={filters.recovery_status} onChange={(e) => setFilters({ ...filters, recovery_status: e.target.value })}>
                      <option value="">All recovery statuses</option>
                      <option value="open">Open</option>
                      <option value="partial">Partially Recovered</option>
                      <option value="recovered">Fully Recovered</option>
                      <option value="reversed">Reversed</option>
                    </select>
                  </label>
                  <label className="field"><span className="field-label">Payment method</span>
                    <select className="select" value={filters.payment_method} onChange={(e) => setFilters({ ...filters, payment_method: e.target.value })}>
                      <option value="">All methods</option>
                      {['Cash', 'Bank Transfer', 'UPI', 'Other'].map((m) => <option key={m}>{m}</option>)}
                    </select>
                  </label>
                </>
              )}
            </div>
            <div className="alert alert-info mt-16">
              <FileBarChart size={15} />
              <span>Filters apply to the preview and both Excel and PDF exports.</span>
            </div>
          </div>
        </Card>
      </div>

      <div className="print-head">
        <h2>{activeCard?.label}</h2>
        <p>{preview?.meta?.from || 'All'} to {preview?.meta?.to || 'All'} · {companyName}</p>
      </div>

      <Card>
        <div className="card-head">
          <div>
            <h3>{activeCard?.label}</h3>
            <p>{preview ? `${preview.rows.length} record${preview.rows.length === 1 ? '' : 's'}` : 'Loading...'}
              {preview?.meta?.from && ` · ${preview.meta.from} to ${preview.meta.to}`}</p>
          </div>
          <div className="flex-gap no-print">
            <button className="btn btn-ghost btn-sm" onClick={() => exportReport('excel')} disabled={!!busy}>
              {busy === 'excel' ? <Spinner size={13} /> : <FileSpreadsheet size={13} />} Excel
            </button>
            <button className="btn btn-ghost btn-sm" onClick={() => exportReport('pdf')} disabled={!!busy}>
              {busy === 'pdf' ? <Spinner size={13} /> : <FileText size={13} />} PDF
            </button>
          </div>
        </div>
        {loading ? <Loading label="Building report..." /> : !preview || preview.rows.length === 0 ? (
          <Empty icon={FileBarChart} title="No records match these filters"
            message="Try widening the date range or clearing filters to see available data." />
        ) : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr>{preview.headers.map((h, i) => <th key={i} className={numericCols.has(i) ? 'num' : ''}>{h}</th>)}</tr></thead>
                <tbody>
                  {paged.map((row, ri) => (
                    <tr key={ri}>
                      {row.map((cell, ci) => {
                        const isNum = numericCols.has(ci)
                        const isCurrency = currencyCols.has(ci)
                        const wrap = !isNum && String(cell ?? '').length > 24
                        return <td key={ci} className={isNum ? 'num' : wrap ? '' : 'nowrap'} style={wrap ? { whiteSpace: 'normal', maxWidth: 240 } : undefined}>
                          {isCurrency && typeof cell === 'number' ? inr(cell) : cell}
                        </td>
                      })}
                    </tr>
                  ))}
                </tbody>
                {preview.totals && (
                  <tfoot>
                    <tr style={{ background: 'var(--surface-2)', borderTop: '1.5px solid var(--line)' }}>
                      {preview.totals.map((t, i) => (
                        <td key={i} className={typeof t === 'number' ? 'num' : ''} style={{ fontWeight: 700 }}>
                          {i === 0 ? 'Totals' : typeof t === 'number' ? (currencyCols.has(i) ? inr(t) : num(t)) : ''}
                        </td>
                      ))}
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
            <Pagination page={page} pageSize={pageSize} total={preview.rows.length} onPage={setPage} onPageSize={setPageSize} />
          </>
        )}
      </Card>
    </>
  )
}
