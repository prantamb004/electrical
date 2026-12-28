import { useEffect, useMemo, useRef, useState } from 'react'
import { Routes, Route, NavLink, Navigate, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, ClipboardList, Layers, Users, CalendarCheck, Package,
  Receipt, FileBarChart, FileText, Settings as SettingsIcon, LogOut, Bell, Menu, X, Wallet,
  Search, Zap, ArrowRight, ChevronDown, ChevronRight, Building2, LayoutTemplate,
} from 'lucide-react'
import { useAuth } from './auth'
import { useSettings } from './settings'
import { api } from './api'
import { Spinner, Loading } from './components/ui'
import ErrorBoundary from './components/ErrorBoundary'
import { fmtDate, inr } from './utils'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Orders from './pages/Orders'
import OrderDetail from './pages/OrderDetail'
import OrderExtract from './pages/OrderExtract'
import Divisions from './pages/Divisions'
import CompanyClients from './pages/CompanyClients'
import Labourers from './pages/Labourers'
import LabourDetail from './pages/LabourDetail'
import Assignments from './pages/Assignments'
import AssignmentDetail from './pages/AssignmentDetail'
import Materials from './pages/Materials'
import MaterialUsage from './pages/MaterialUsage'
import OrderMaterial from './pages/OrderMaterial'
import TotalMaterial from './pages/TotalMaterial'
import Expenses from './pages/Expenses'
import Reports from './pages/Reports'
import GenerateBill from './pages/GenerateBill'
import SettingsPage from './pages/Settings'
import ShutdownTemplate from './pages/ShutdownTemplate'
import ShutdownList from './pages/ShutdownList'
import Stock from './pages/Stock'
import Payroll from './pages/Payroll'
import Attendance from './pages/Attendance'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/company-clients', label: 'Company / Client', icon: Building2 },
  { to: '/divisions', label: 'Divisions', icon: Layers },
  { to: '/orders', label: 'Orders', icon: ClipboardList },
  { to: '/assignments', label: 'Daily Assignments', icon: CalendarCheck },
  {
    key: 'materials',
    label: 'Material',
    icon: Package,
    children: [
      { to: '/materials/order', label: 'Order Material', end: true },
      { to: '/materials/purchased', label: 'Purchased Material', end: true },
      { to: '/materials/total', label: 'Total Material', end: true },
      { to: '/materials/stock', label: 'Stock', end: true },
    ],
  },
  { to: '/bills', label: 'Generate Bill', icon: FileText },
  {
    key: 'labours',
    label: 'Staffs',
    icon: Users,
    children: [
      { to: '/labourers', label: 'Staff List' },
      { to: '/attendance', label: 'Daily Attendance' },
      { to: '/payroll', label: 'Payroll', icon: Wallet },
    ],
  },
  { to: '/expenses', label: 'Expenses', icon: Receipt },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
  {
    key: 'templates',
    label: 'Template',
    icon: LayoutTemplate,
    children: [
      { to: '/templates/shutdown', label: 'Shutdown', end: true },
      { to: '/templates/shutdown/list', label: 'Shutdown List' },
    ],
  },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

function pathMatches(to, pathname, end) {
  if (end || to === '/') return pathname === to
  return pathname === to || pathname.startsWith(`${to}/`)
}

function groupMatches(item, pathname) {
  return (item.children || []).some((child) => pathMatches(child.to, pathname, child.end))
}

function GlobalSearch() {
  const [q, setQ] = useState('')
  const [results, setResults] = useState(null)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const boxRef = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    const close = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  useEffect(() => {
    if (q.trim().length < 1) { setResults(null); return }
    setBusy(true)
    const t = setTimeout(() => {
      api.get(`/search?q=${encodeURIComponent(q.trim())}`)
        .then((r) => { setResults(r); setOpen(true) })
        .catch(() => {})
        .finally(() => setBusy(false))
    }, 250)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        document.getElementById('global-search-input')?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const groups = useMemo(() => {
    if (!results) return []
    return [
      { key: 'orders', label: 'Orders', items: results.orders, icon: ClipboardList, path: (x) => `/orders/${x.id}`, title: (x) => x.order_number, sub: (x) => `${x.project_name || x.client_name || 'Order'} · Scheme ${inr(x.scheme_value)}` },
      { key: 'labourers', label: 'Labourers', items: results.labourers, icon: Users, path: (x) => `/labourers/${x.id}`, title: (x) => x.full_name, sub: (x) => `${x.labour_code} · ${x.category}` },
      { key: 'assignments', label: 'Assignments', items: results.assignments, icon: CalendarCheck, path: (x) => `/assignments/${x.id}`, title: (x) => x.assignment_code, sub: (x) => `${x.project_description || 'Work'} · ${fmtDate(x.work_date)}` },
      { key: 'materials', label: 'Materials', items: results.materials, icon: Package, path: (x) => `/assignments/${x.assignment_id}`, title: (x) => x.name, sub: (x) => `${x.assignment_code} · ${x.qty_required} ${x.unit}` },
      { key: 'catalog', label: 'Rate list', items: results.catalog, icon: Package, path: (x) => `/materials/catalog?q=${encodeURIComponent(x.material_code || x.name)}`, title: (x) => x.name, sub: (x) => `${x.material_code || 'No code'} · ${inr(x.rate)} / ${x.unit}` },
      { key: 'order_materials', label: 'Order materials', items: results.order_materials, icon: Package, path: (x) => `/orders/${x.order_id}`, title: (x) => x.description || x.material_code, sub: (x) => `${x.material_code || 'No code'} · ${x.quantity ?? '—'} ${x.unit || ''}`.trim() },
    ].filter((g) => g.items?.length)
  }, [results])

  const go = (path) => { setOpen(false); setQ(''); navigate(path) }

  return (
    <div className="global-search" ref={boxRef}>
      <Search size={17} />
      <input
        id="global-search-input"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => results && setOpen(true)}
        placeholder="Search orders, labourers, work, materials..."
      />
      <kbd>{busy ? <Spinner size={12} /> : 'Ctrl K'}</kbd>
      {open && (
        <div className="search-pop">
          {groups.length === 0 && !busy && <div className="search-empty">No matches for “{q}”</div>}
          {groups.map((g) => (
            <div key={g.key} className="search-group">
              <div className="search-group-head">{g.label}</div>
              {g.items.map((item) => (
                <button key={item.id} className="search-item" onClick={() => go(g.path(item))}>
                  <span className="search-item-icon"><g.icon size={15} /></span>
                  <span className="search-item-text">
                    <strong>{g.title(item)}</strong>
                    <small>{g.sub(item)}</small>
                  </span>
                  <ArrowRight size={13} />
                </button>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

const SIDEBAR_COLLAPSED_KEY = 'sep_sidebar_collapsed'

function readSidebarCollapsed() {
  try {
    return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1'
  } catch { return false }
}

function writeSidebarCollapsed(value) {
  try { localStorage.setItem(SIDEBAR_COLLAPSED_KEY, value ? '1' : '0') } catch { /* ignore */ }
}

function useMediaQuery(query) {
  const [matches, setMatches] = useState(() => (
    typeof window !== 'undefined' && window.matchMedia(query).matches
  ))
  useEffect(() => {
    const mq = window.matchMedia(query)
    const onChange = () => setMatches(mq.matches)
    onChange()
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [query])
  return matches
}

function Sidebar({ open, onClose, collapsed, onExpand }) {
  const { user, logout } = useAuth()
  const { companyName, stockEnabled } = useSettings()
  const navigate = useNavigate()
  const loc = useLocation()
  const [expanded, setExpanded] = useState(() => {
    const init = {}
    NAV.forEach((item) => {
      if (item.children && groupMatches(item, loc.pathname)) init[item.key] = true
    })
    return init
  })
  const navItems = NAV.map((item) => {
    if (item.key !== 'materials') return item
    return {
      ...item,
      children: (item.children || []).filter((child) => child.to !== '/materials/stock' || stockEnabled),
    }
  })

  useEffect(() => { onClose?.() }, [loc.pathname]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    NAV.forEach((item) => {
      if (item.children && groupMatches(item, loc.pathname)) {
        setExpanded((prev) => (prev[item.key] ? prev : { ...prev, [item.key]: true }))
      }
    })
  }, [loc.pathname])

  return (
    <>
      {open && <div className="sidebar-scrim" onClick={onClose} />}
      <aside className={`sidebar ${open ? 'open' : ''} ${collapsed ? 'collapsed' : ''}`}>
        <div className="brand">
          <div className="brand-mark"><Zap size={21} /></div>
          <div className="brand-text">
            <strong>{companyName}</strong>
            <span>Contractor Portal</span>
          </div>
          <button className="icon-btn sidebar-close" onClick={onClose} aria-label="Close menu"><X size={18} /></button>
        </div>
        <nav className="nav">
          <div className="nav-section-label">Workspace</div>
          {navItems.map((item) => {
            const Icon = item.icon
            if (item.children) {
              const isOpen = !!expanded[item.key] || groupMatches(item, loc.pathname)
              const current = groupMatches(item, loc.pathname)
              return (
                <div key={item.key} className={`nav-group ${isOpen ? 'open' : ''} ${current ? 'current' : ''}`}>
                  <button
                    type="button"
                    className={`nav-item nav-parent ${current ? 'current' : ''}`}
                    aria-expanded={isOpen}
                    title={item.label}
                    onClick={() => {
                      if (collapsed) {
                        onExpand?.()
                        setExpanded((prev) => ({ ...prev, [item.key]: true }))
                        return
                      }
                      setExpanded((prev) => ({ ...prev, [item.key]: isOpen ? false : true }))
                    }}
                  >
                    <Icon size={18} />
                    <span className="nav-label">{item.label}</span>
                    <ChevronDown size={15} className={`nav-caret ${isOpen ? 'open' : ''}`} />
                  </button>
                  {isOpen && (
                    <div className="nav-sub">
                      {item.children.map((child) => (
                        <NavLink
                          key={child.to}
                          to={child.to}
                          end={child.end}
                          className={({ isActive }) => `nav-item nav-subitem ${isActive || pathMatches(child.to, loc.pathname, child.end) ? 'active' : ''}`}
                        >
                          <span>{child.label}</span>
                        </NavLink>
                      ))}
                    </div>
                  )}
                </div>
              )
            }
            return (
              <NavLink key={item.to} to={item.to} end={item.end} title={item.label}
                className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
                <Icon size={18} />
                <span className="nav-label">{item.label}</span>
              </NavLink>
            )
          })}
        </nav>
        <div className="sidebar-foot">
          <div className="user-chip" title={user?.full_name || ''}>
            <div className="avatar">{user?.full_name?.split(' ').map((w) => w[0]).slice(0, 2).join('')}</div>
            <div className="user-meta">
              <strong>{user?.full_name || 'Administrator'}</strong>
              <span>{user?.role === 'admin' ? 'Contractor Admin' : (user?.role || '')}</span>
            </div>
          </div>
          <button className="btn btn-ghost btn-block" title="Sign out" onClick={() => { logout(); navigate('/login') }}>
            <LogOut size={16} /> <span className="nav-label">Sign out</span>
          </button>
        </div>
      </aside>
    </>
  )
}

function topbarPageLabel(pathname) {
  for (const item of NAV) {
    if (item.to && pathMatches(item.to, pathname, item.end)) return item.label
    if (item.children) {
      const child = item.children.find((c) => pathMatches(c.to, pathname, c.end))
      if (child) return child.label
    }
  }
  return 'Dashboard'
}

function Topbar({ onMenu, overdue, collapsed }) {
  const [notifOpen, setNotifOpen] = useState(false)
  const ref = useRef(null)
  const navigate = useNavigate()
  const loc = useLocation()
  const { user } = useAuth()
  const pageLabel = topbarPageLabel(loc.pathname)
  const roleLabel = user?.role === 'admin' ? 'Contractor Admin' : (user?.role || '')
  const initials = (user?.full_name || 'A').split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()

  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setNotifOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  return (
    <header className="topbar">
      <button className="icon-btn menu-btn" onClick={onMenu} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        aria-expanded={!collapsed} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}><Menu size={20} /></button>
      <div className="topbar-crumbs" aria-label="Breadcrumb">
        <span>Workspace</span>
        <ChevronRight size={13} />
        <strong>{pageLabel}</strong>
      </div>
      <GlobalSearch />
      <div className="topbar-right">
        <div className="notif" ref={ref}>
          <button className="icon-btn notif-btn" onClick={() => setNotifOpen((v) => !v)} aria-label="Notifications">
            <Bell size={18} />
            {overdue > 0 && <span className="notif-dot">{overdue > 9 ? '9+' : overdue}</span>}
          </button>
          {notifOpen && (
            <div className="notif-pop">
              <div className="notif-head">Attention required</div>
              {overdue > 0 ? (
                <button className="notif-item" onClick={() => { setNotifOpen(false); navigate('/assignments?overdue=1') }}>
                  <strong>{overdue} overdue assignment{overdue > 1 ? 's' : ''}</strong>
                  <small>Expected completion date has passed</small>
                </button>
              ) : (
                <div className="notif-empty">All work is on schedule.</div>
              )}
              <button className="notif-item" onClick={() => { setNotifOpen(false); navigate('/materials/purchased') }}>
                <strong>Pending material requests</strong>
                <small>Review Required and Requested materials</small>
              </button>
            </div>
          )}
        </div>
        <div className="topbar-date">
          <span>Today</span>
          <strong>{fmtDate(new Date().toISOString().slice(0, 10))}</strong>
        </div>
        <div className="topbar-user" title={user?.full_name || ''}>
          <span className="avatar topbar-avatar">{initials}</span>
          <span className="topbar-user-meta">
            <strong>{user?.full_name || 'Administrator'}</strong>
            <small>{roleLabel}</small>
          </span>
        </div>
      </div>
    </header>
  )
}

function Shell() {
  const location = useLocation()
  const { stockEnabled } = useSettings()
  const isMobile = useMediaQuery('(max-width: 960px)')
  const [menuOpen, setMenuOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(readSidebarCollapsed)
  const [overdue, setOverdue] = useState(0)

  useEffect(() => {
    api.get('/dashboard').then((d) => setOverdue(d.metrics.overdue || 0)).catch(() => {})
  }, [])

  const toggleSidebar = () => {
    if (isMobile) {
      setMenuOpen((v) => !v)
      return
    }
    setCollapsed((prev) => {
      const next = !prev
      writeSidebarCollapsed(next)
      return next
    })
  }

  const handleSidebarClose = () => {
    if (isMobile) setMenuOpen(false)
  }

  return (
    <div className={`shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
      <Sidebar open={menuOpen} onClose={handleSidebarClose} collapsed={collapsed} onExpand={() => setCollapsed(false)} />
      <div className="main">
        <Topbar onMenu={toggleSidebar} overdue={overdue} collapsed={collapsed} />
        <main className="content">
          <ErrorBoundary key={location.pathname}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/orders/extract/:id" element={<OrderExtract />} />
            <Route path="/orders/:id" element={<OrderDetail />} />
            <Route path="/divisions" element={<Divisions />} />
            <Route path="/company-clients" element={<CompanyClients />} />
            <Route path="/labourers" element={<Labourers />} />
            <Route path="/labourers/:id" element={<LabourDetail />} />
            <Route path="/attendance" element={<Attendance />} />
            <Route path="/assignments" element={<Assignments />} />
            <Route path="/assignments/:id" element={<AssignmentDetail />} />
            <Route path="/materials/order" element={<OrderMaterial />} />
            <Route path="/materials/purchased" element={<MaterialUsage />} />
            <Route path="/materials/total" element={<TotalMaterial />} />
            <Route path="/materials/catalog" element={<Materials />} />
            <Route path="/materials/usage" element={<Navigate to="/materials/purchased" replace />} />
            <Route path="/materials" element={<Navigate to="/materials/order" replace />} />
            <Route path="/materials/stock" element={stockEnabled ? <Stock /> : <Navigate to="/settings" replace />} />
            <Route path="/stock" element={<Navigate to="/materials/stock" replace />} />
            <Route path="/expenses" element={<Expenses />} />
            <Route path="/payroll" element={<Payroll />} />
            <Route path="/bills" element={<GenerateBill />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/templates" element={<Navigate to="/templates/shutdown" replace />} />
            <Route path="/templates/shutdown" element={<ShutdownTemplate />} />
            <Route path="/templates/shutdown/list" element={<ShutdownList />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  )
}

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <div className="app-loading"><Spinner size={30} /><span>Loading portal...</span></div>
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route path="/*" element={user ? <Shell /> : <Navigate to="/login" replace />} />
    </Routes>
  )
}
