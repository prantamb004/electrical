import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ClipboardList, Users, CalendarCheck, Loader, CheckCircle2, Clock, Package,
  IndianRupee, TrendingUp, AlertTriangle, Wallet, ArrowUpRight, Filter, X,
  CalendarDays, Layers,
} from 'lucide-react'
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
  BarChart, Bar, PieChart, Pie, Cell, Legend,
} from 'recharts'
import { api } from '../api'
import { Card, StatCard, Badge, Loading, Progress, Empty } from '../components/ui'
import PersonAvatar from '../components/PersonAvatar'
import { useSettings } from '../settings'
import { inr, fmtDate, statusTone, isOverdue, monthStart, todayISO, unitsForDivision } from '../utils'
import DateInput from '../components/DateInput'

const STATUS_COLORS = {
  'Not Started': '#899a96',
  'In Progress': '#2563a8',
  'On Hold': '#b97612',
  Completed: '#0f7b5f',
  Cancelled: '#b93a3a',
}

function FilterBar({ filters, setFilters, divisions, orders, labourers }) {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const active = Object.entries(filters).filter(([, v]) => v).length
  return (
    <div className="page-actions no-print">
      <button className="btn btn-ghost" onClick={() => setOpen((v) => !v)}>
        <Filter size={15} /> Filters {active > 0 && <span className="tab-count">{active}</span>}
      </button>
      <button className="btn btn-primary" onClick={() => navigate('/assignments?new=1')}>
        <CalendarCheck size={15} /> New assignment
      </button>
      {open && (
        <div className="card" style={{ position: 'absolute', right: 26, marginTop: 92, zIndex: 25, width: 330 }}>
          <div className="card-head"><h3>Dashboard filters</h3>
            <button className="icon-btn" onClick={() => setOpen(false)}><X size={15} /></button></div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
            <label className="field"><span className="field-label">From date</span>
              <DateInput className="input" value={filters.from_date}
                onChange={(_v) => setFilters({ ...filters, from_date: _v })} /></label>
            <label className="field"><span className="field-label">To date</span>
              <DateInput className="input" value={filters.to_date}
                onChange={(_v) => setFilters({ ...filters, to_date: _v })} /></label>
            <label className="field"><span className="field-label">Division</span>
              <select className="select" value={filters.division_id} onChange={(e) => setFilters({ ...filters, division_id: e.target.value, supply_id: '', substation_id: '' })}>
                <option value="">All divisions</option>
                {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select></label>
            <label className="field"><span className="field-label">Supply</span>
              <select className="select" value={filters.supply_id} disabled={!filters.division_id}
                onChange={(e) => setFilters({ ...filters, supply_id: e.target.value, substation_id: e.target.value ? '' : filters.substation_id })}>
                <option value="">All supplies</option>
                {unitsForDivision(divisions, filters.division_id).supplies.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
              </select></label>
            <label className="field"><span className="field-label">Substation</span>
              <select className="select" value={filters.substation_id} disabled={!filters.division_id}
                onChange={(e) => setFilters({ ...filters, substation_id: e.target.value, supply_id: e.target.value ? '' : filters.supply_id })}>
                <option value="">All substations</option>
                {unitsForDivision(divisions, filters.division_id).substations.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
              </select></label>
            <label className="field"><span className="field-label">Order</span>
              <select className="select" value={filters.order_id} onChange={(e) => setFilters({ ...filters, order_id: e.target.value })}>
                <option value="">All orders</option>
                {orders.map((o) => <option key={o.id} value={o.id}>{o.order_number}</option>)}
              </select></label>
            <label className="field"><span className="field-label">Labourer</span>
              <select className="select" value={filters.labourer_id} onChange={(e) => setFilters({ ...filters, labourer_id: e.target.value })}>
                <option value="">All labourers</option>
                {labourers.map((l) => <option key={l.id} value={l.id}>{l.full_name}</option>)}
              </select></label>
            <button className="btn btn-ghost btn-sm" onClick={() => setFilters({ from_date: monthStart(), to_date: todayISO(), division_id: '', supply_id: '', substation_id: '', order_id: '', labourer_id: '' })}>
              Reset to this month
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function Dashboard() {
  const { companyName, stockEnabled } = useSettings()
  const [data, setData] = useState(null)
  const [divisions, setDivisions] = useState([])
  const [orders, setOrders] = useState([])
  const [labourers, setLabourers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filters, setFilters] = useState({
    from_date: monthStart(), to_date: todayISO(), division_id: '', supply_id: '', substation_id: '', order_id: '', labourer_id: '',
  })
  const navigate = useNavigate()

  useEffect(() => {
    Promise.all([api.get('/divisions'), api.get('/orders'), api.get('/labourers?active=true')])
      .then(([d, o, l]) => { setDivisions(d); setOrders(o); setLabourers(l) })
      .catch(() => {})
  }, [])

  useEffect(() => {
    setLoading(true)
    const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString()
    api.get(`/dashboard?${qs}`)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [filters])

  const m = data?.metrics

  const pieData = useMemo(() =>
    (data?.status_breakdown || []).filter((s) => s.count > 0).map((s) => ({ name: s.status, value: s.count })),
    [data])

  if (error) return <div className="alert alert-danger">{error}</div>

  return (
    <>
      <div className="print-head">
        <h2>Operations Dashboard</h2>
        <p>{companyName}{data && ` · Period ${fmtDate(data.period.from)} to ${fmtDate(data.period.to)}`}</p>
      </div>
      <div className="page-head">
        <div>
          <h1>Operations Dashboard</h1>
          <p>
            {data ? `Overview for ${fmtDate(data.period.from)} – ${fmtDate(data.period.to)}` : 'Loading overview...'}
            {' · '}Live from all divisions
          </p>
        </div>
        <FilterBar filters={filters} setFilters={setFilters} divisions={divisions} orders={orders} labourers={labourers} />
      </div>

      {loading && !data ? <Loading label="Building dashboard..." /> : (
        <>
          <div className="stats-grid">
            <StatCard icon={ClipboardList} label="Active Orders" value={m?.active_orders ?? 0}
              sub="Open, in progress & on hold" tone="primary" />
            <StatCard icon={CalendarCheck} label="Today's Tasks" value={m?.todays_tasks ?? 0}
              sub={`${m?.in_progress ?? 0} currently in progress`} tone="info" />
            <StatCard icon={Users} label="Active Labourers" value={m?.active_labourers ?? 0}
              sub={`${data?.attendance_today?.present ?? 0} present today · ${data?.attendance_today?.unmarked ?? 0} unmarked`} tone="violet" />
            <StatCard icon={CheckCircle2} label="Completed" value={m?.completed ?? 0}
              sub={`${m?.pending ?? 0} pending · ${m?.cancelled ?? 0} cancelled`} tone="success" />
            <StatCard icon={AlertTriangle} label="Overdue Work" value={m?.overdue ?? 0}
              sub="Past expected completion" tone={m?.overdue ? 'danger' : 'success'} />
            <StatCard icon={Package} label="Materials Pending" value={m?.materials_pending ?? 0}
              sub={stockEnabled ? `${m?.low_stock ?? 0} stock items low` : 'Stock register is disabled'} tone="warn" />
          </div>

          <div className="stats-grid">
            <StatCard icon={IndianRupee} label="Estimated Cost" value={inr(m?.estimated_total)}
              sub={`Labour ${inr(m?.labour_estimated)} · Material ${inr(m?.material_estimated)}`} tone="primary" />
            <StatCard icon={Wallet} label="Actual Expenditure" value={inr(m?.actual_total)}
              sub={`Received ${inr(m?.paid_total)} · Outstanding ${inr(m?.balance_total)}`} tone="accent" />
            <StatCard icon={TrendingUp} label="Budget Utilization" value={`${m?.budget_utilization ?? 0}%`}
              sub={`${m?.variance >= 0 ? 'Under' : 'Over'} budget by ${inr(Math.abs(m?.variance || 0))}`}
              tone={(m?.budget_utilization || 0) > 100 ? 'danger' : 'success'} />
            <StatCard icon={Layers} label="Divisions" value={data?.divisions?.length ?? 0}
              sub="Active business divisions" tone="info" />
          </div>

          <div className="grid-1-2" style={{ marginBottom: 16 }}>
            <Card>
              <div className="card-head">
                <div>
                  <h3>Cost Trend — Last 7 Days</h3>
                  <p>Estimated versus actual spend across assignments</p>
                </div>
                <div className="flex-gap">
                  <Badge tone="primary">Estimated</Badge>
                  <Badge tone="warn">Actual</Badge>
                </div>
              </div>
              <div className="card-body" style={{ paddingTop: 8 }}>
                <ResponsiveContainer width="100%" height={252}>
                  <AreaChart data={data?.trend || []} margin={{ top: 6, right: 10, left: -14, bottom: 0 }}>
                    <defs>
                      <linearGradient id="gEst" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#0f3d3e" stopOpacity={0.22} />
                        <stop offset="100%" stopColor="#0f3d3e" stopOpacity={0.01} />
                      </linearGradient>
                      <linearGradient id="gAct" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#d97706" stopOpacity={0.22} />
                        <stop offset="100%" stopColor="#d97706" stopOpacity={0.01} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#eef2f0" vertical={false} />
                    <XAxis dataKey="label" tickLine={false} axisLine={false} dy={5} />
                    <YAxis tickLine={false} axisLine={false} tickFormatter={(v) => `${Math.round(v / 1000)}k`} width={46} />
                    <Tooltip formatter={(v, n) => [inr(v), n === 'estimated' ? 'Estimated' : 'Actual']} labelFormatter={(l) => `Date ${l}`} />
                    <Area type="monotone" dataKey="estimated" stroke="#0f3d3e" strokeWidth={2} fill="url(#gEst)" />
                    <Area type="monotone" dataKey="actual" stroke="#d97706" strokeWidth={2} fill="url(#gAct)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <div className="card-head"><div><h3>Work Status</h3><p>Assignments in selected period</p></div></div>
              <div className="card-body" style={{ paddingTop: 4 }}>
                {pieData.length === 0 ? <Empty title="No assignments" message="Assignments in this period will appear here." /> : (
                  <ResponsiveContainer width="100%" height={252}>
                    <PieChart>
                      <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={54} outerRadius={82}
                        paddingAngle={2} stroke="none">
                        {pieData.map((e) => <Cell key={e.name} fill={STATUS_COLORS[e.name] || '#899a96'} />)}
                      </Pie>
                      <Tooltip formatter={(v, n) => [`${v} assignments`, n]} />
                      <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 11.5 }} />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </div>
            </Card>
          </div>

          <div className="grid-1-2" style={{ marginBottom: 16 }}>
            <Card>
              <div className="card-head">
                <div><h3>Recent Assignments</h3><p>Latest daily work across all sites</p></div>
                <button className="btn-link" onClick={() => navigate('/assignments')}>View all <ArrowUpRight size={13} /></button>
              </div>
              <div className="table-wrap">
                <table className="data">
                  <thead>
                    <tr><th>Assignment</th><th>Work</th><th>Labour</th><th>Status</th><th>Payment</th><th className="num">Est. Cost</th></tr>
                  </thead>
                  <tbody>
                    {(data?.recent_assignments || []).map((a) => (
                      <tr key={a.id} className="clickable" onClick={() => navigate(`/assignments/${a.id}`)}>
                        <td>
                          <div className="cell-main">
                            <strong className="mono">{a.assignment_code}</strong>
                            <small>{fmtDate(a.work_date)}</small>
                          </div>
                        </td>
                        <td>
                          <div className="cell-main">
                            <strong style={{ fontWeight: 550 }}>{a.project_description}</strong>
                            <small>{a.division_name || 'No division'} · {a.assignment_type || (a.order_number ? a.order_number : 'Adhoc')}</small>
                          </div>
                        </td>
                        <td>
                          <div className="avatar-stack">
                            {a.labourers.slice(0, 3).map((l) => (
                              <PersonAvatar key={l.id} name={l.full_name} photoUrl={l.photo_url} className="mini-avatar" />
                            ))}
                            {a.labourers.length > 3 && <div className="avatar-more">+{a.labourers.length - 3}</div>}
                            {a.labourers.length === 0 && <span className="muted small">Unassigned</span>}
                          </div>
                        </td>
                        <td>
                          <Badge tone={statusTone(a.status)} dot>{a.status}</Badge>
                          {isOverdue(a) && <div style={{ marginTop: 4 }}><Badge tone="danger">Overdue</Badge></div>}
                        </td>
                        <td><Badge tone={statusTone(a.payment_status)}>{a.payment_status || 'Unpaid'}</Badge></td>
                        <td className="num"><strong>{inr(a.total_estimated)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {(data?.recent_assignments || []).length === 0 && (
                  <Empty title="No assignments in this period" message="Create a daily assignment to start tracking work." />
                )}
              </div>
            </Card>

            <Card>
              <div className="card-head">
                <div><h3>Division Performance</h3><p>Assignments and spend by division</p></div>
              </div>
              <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 13, paddingTop: 8 }}>
                {(data?.divisions || []).length === 0 && <Empty title="No divisions" message="Add divisions to see performance." />}
                {(data?.divisions || []).map((d) => {
                  const pct = d.assignments ? Math.round((d.completed / d.assignments) * 100) : 0
                  return (
                    <div key={d.id}>
                      <div className="flex-between" style={{ marginBottom: 5 }}>
                        <div className="cell-main">
                          <strong>{d.name}</strong>
                          <small>{d.completed}/{d.assignments} completed · {inr(d.actual)} actual</small>
                        </div>
                        <span className="small" style={{ fontWeight: 650 }}>{pct}%</span>
                      </div>
                      <Progress value={pct} tone={pct >= 75 ? 'success' : pct >= 40 ? 'primary' : 'warn'} />
                    </div>
                  )
                })}
              </div>
            </Card>
          </div>

          <div className="grid-2">
            <Card>
              <div className="card-head">
                <div><h3>Upcoming Deadlines</h3><p>Assignments due soon</p></div>
                <CalendarDays size={16} className="muted" />
              </div>
              <div className="table-wrap">
                <table className="data">
                  <thead><tr><th>Assignment</th><th>Due</th><th>Status</th></tr></thead>
                  <tbody>
                    {(data?.upcoming || []).map((a) => (
                      <tr key={a.id} className="clickable" onClick={() => navigate(`/assignments/${a.id}`)}>
                        <td>
                          <div className="cell-main">
                            <strong className="mono">{a.assignment_code}</strong>
                            <small>{a.project_description}</small>
                          </div>
                        </td>
                        <td className="nowrap">{fmtDate(a.expected_completion)}</td>
                        <td><Badge tone={statusTone(a.status)} dot>{a.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {(data?.upcoming || []).length === 0 && <Empty title="Nothing due" message="No upcoming deadlines in this period." />}
              </div>
            </Card>

            <Card>
              <div className="card-head">
                <div><h3>Overdue Attention</h3><p>Work past its expected completion</p></div>
                <Badge tone={data?.overdue_items?.length ? 'danger' : 'success'}>
                  {data?.overdue_items?.length || 0} items
                </Badge>
              </div>
              <div className="table-wrap">
                <table className="data">
                  <thead><tr><th>Assignment</th><th>Expected</th><th>Division</th><th>Status</th></tr></thead>
                  <tbody>
                    {(data?.overdue_items || []).map((a) => (
                      <tr key={a.id} className="clickable" onClick={() => navigate(`/assignments/${a.id}`)}>
                        <td>
                          <div className="cell-main">
                            <strong className="mono">{a.assignment_code}</strong>
                            <small>{a.project_description}</small>
                          </div>
                        </td>
                        <td className="nowrap"><span style={{ color: 'var(--danger)', fontWeight: 600 }}>{fmtDate(a.expected_completion)}</span></td>
                        <td>{a.division_name || '—'}</td>
                        <td><Badge tone={statusTone(a.status)} dot>{a.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {(data?.overdue_items || []).length === 0 && (
                  <Empty icon={CheckCircle2} title="All on schedule" message="No assignments are past their expected completion date." />
                )}
              </div>
            </Card>
          </div>

          <Card className="mt-16">
            <div className="card-head">
              <div><h3>Cost Composition</h3><p>Labour, material and other expenses</p></div>
            </div>
            <div className="card-body" style={{ paddingTop: 4 }}>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={[
                  { name: 'Labour', estimated: m?.labour_estimated || 0, actual: m?.labour_actual || 0 },
                  { name: 'Material', estimated: m?.material_estimated || 0, actual: m?.material_actual || 0 },
                  { name: 'Other', estimated: (m?.estimated_total || 0) - (m?.labour_estimated || 0) - (m?.material_estimated || 0), actual: m?.other_actual || 0 },
                ]} margin={{ top: 8, right: 12, left: -12, bottom: 0 }} barGap={6}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#eef2f0" vertical={false} />
                  <XAxis dataKey="name" tickLine={false} axisLine={false} dy={5} />
                  <YAxis tickLine={false} axisLine={false} tickFormatter={(v) => `${Math.round(v / 1000)}k`} width={44} />
                  <Tooltip formatter={(v, n) => [inr(v), n === 'estimated' ? 'Estimated' : 'Actual']} cursor={{ fill: 'rgba(15,61,62,0.04)' }} />
                  <Bar dataKey="estimated" fill="#0f3d3e" radius={[5, 5, 0, 0]} maxBarSize={62} />
                  <Bar dataKey="actual" fill="#d97706" radius={[5, 5, 0, 0]} maxBarSize={62} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </>
      )}
    </>
  )
}
