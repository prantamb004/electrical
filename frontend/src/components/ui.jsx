import { useEffect } from 'react'
import { X, Loader2, ChevronLeft, ChevronRight, Search, AlertTriangle } from 'lucide-react'

export function Badge({ children, tone = 'neutral', dot = false }) {
  return (
    <span className={`badge badge-${tone}`}>
      {dot && <span className="badge-dot" />}
      {children}
    </span>
  )
}

export function Card({ children, className = '', ...props }) {
  return <div className={`card ${className}`} {...props}>{children}</div>
}

export function StatCard({ label, value, sub, icon: Icon, tone = 'primary', trend }) {
  return (
    <div className={`stat-card stat-${tone}`}>
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        {Icon && <span className="stat-icon"><Icon size={18} /></span>}
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-foot">
        <span className="stat-sub">{sub}</span>
        {trend !== undefined && trend !== null && (
          <span className={`stat-trend ${trend >= 0 ? 'up' : 'down'}`}>
            {trend >= 0 ? '+' : ''}{trend}%
          </span>
        )}
      </div>
    </div>
  )
}

export function Modal({ open, onClose, title, subtitle, children, footer, size = 'md', className = '', backdropClassName = '' }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <div className={`modal-backdrop ${backdropClassName}`.trim()} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
        <div className={`modal modal-${size} ${className}`.trim()} role="dialog" aria-modal="true">
        <div className="modal-head">
          <div>
            <h3>{title}</h3>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

export function Spinner({ size = 20 }) {
  return <Loader2 size={size} className="spin" />
}

export function Loading({ label = 'Loading data...' }) {
  return (
    <div className="loading-block">
      <Spinner size={24} />
      <span>{label}</span>
    </div>
  )
}

export function Empty({ icon: Icon = AlertTriangle, title, message, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon"><Icon size={24} /></div>
      <h4>{title}</h4>
      {message && <p>{message}</p>}
      {action}
    </div>
  )
}

export function Pagination({ page, pageSize, total, onPage, onPageSize }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1
  const end = Math.min(page * pageSize, total)
  return (
    <div className="pagination">
      <span className="page-info">Showing {start}-{end} of {total}</span>
      <div className="page-controls">
        <select value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))} aria-label="Rows per page">
          {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n} / page</option>)}
        </select>
        <button className="icon-btn" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">
          <ChevronLeft size={16} />
        </button>
        <span className="page-num">{page} / {pages}</span>
        <button className="icon-btn" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  )
}

export function Field({ label, children, required, hint, error, className = '' }) {
  return (
    <label className={`field ${className}`}>
      <span className="field-label">{label}{required && <em>*</em>}</span>
      {children}
      {hint && !error && <span className="field-hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  )
}

export function SearchBox({ value, onChange, placeholder = 'Search...' }) {
  return (
    <div className="search-box">
      <Search size={16} />
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
      {value && <button onClick={() => onChange('')} aria-label="Clear search"><X size={14} /></button>}
    </div>
  )
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="tabs">
      {tabs.map((t) => (
        <button key={t.key} className={`tab ${active === t.key ? 'active' : ''}`} onClick={() => onChange(t.key)}>
          {t.label}
          {t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Progress({ value = 0, tone = 'primary' }) {
  return (
    <div className="progress">
      <div className={`progress-bar progress-${tone}`} style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  )
}

export function ConfirmDialog({ open, onClose, onConfirm, title, message, confirmLabel = 'Delete', busy, backdropClassName = '' }) {
  return (
    <Modal open={open} onClose={onClose} title={title || 'Are you sure?'} size="sm" backdropClassName={backdropClassName}
      footer={(
        <>
          <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn btn-danger" onClick={onConfirm} disabled={busy}>
            {busy ? <Spinner size={15} /> : confirmLabel}
          </button>
        </>
      )}>
      <p className="confirm-text">{message}</p>
    </Modal>
  )
}
