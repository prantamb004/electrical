export const inr = (v) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(v) || 0)

export const inr2 = (v) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2 }).format(Number(v) || 0)

export const num = (v) => new Intl.NumberFormat('en-IN').format(Number(v) || 0)

export const fmtDate = (iso) => {
  if (!iso) return '—'
  const d = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(d.getTime())) return iso
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  return `${dd}-${mm}-${d.getFullYear()}`
}

export const fmtDateTime = (iso) => {
  if (!iso) return '—'
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`)
  if (Number.isNaN(d.getTime())) return iso
  return `${fmtDate(d.toISOString().slice(0, 10))} ${d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}`
}

export const todayISO = () => {
  const d = new Date()
  const off = d.getTimezoneOffset()
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10)
}

export const addDays = (iso, days) => {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

export const monthStart = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

export const currentMonth = () => todayISO().slice(0, 7)

export const salaryTypeLabel = (type) => (
  type === 'monthly' ? 'Monthly Salary' : type === 'other' ? 'Other' : 'Daily Wage'
)

export const salaryTypeTone = (type) => (
  type === 'monthly' ? 'info' : type === 'other' ? 'violet' : 'neutral'
)

export const rateLabel = (l) => (
  l?.salary_type === 'monthly'
    ? `${inr(l.monthly_salary)} / month`
    : l?.salary_type === 'other'
      ? 'Qty × rate'
      : `${inr(l.daily_wage)} / day`
)

export const statusTone = (status) => {
  const map = {
    'Not Started': 'neutral',
    'In Progress': 'info',
    'On Hold': 'warn',
    Completed: 'success',
    Cancelled: 'danger',
    Open: 'info',
    Closed: 'neutral',
    Active: 'success',
    Inactive: 'neutral',
    Required: 'warn',
    Requested: 'info',
    Purchased: 'violet',
    Issued: 'info',
    'Partially Used': 'warn',
    Low: 'neutral',
    Medium: 'info',
    High: 'warn',
    Urgent: 'danger',
    draft: 'neutral',
    reviewed: 'info',
    finalized: 'success',
    partial: 'warn',
    paid: 'success',
    open: 'warn',
    recovered: 'success',
    reversed: 'danger',
    Open: 'warn',
    Pending: 'warn',
    Outstanding: 'warn',
    'Partially Recovered': 'warn',
    'Partially Adjusted': 'warn',
    'Not Received': 'neutral',
    'Partially Received': 'warn',
    'Fully Received': 'success',
    Received: 'success',
    'Fully Recovered': 'success',
    'Fully Adjusted': 'success',
    Reversed: 'danger',
    Unpaid: 'warn',
    'Partially Paid': 'info',
    Paid: 'success',
    Draft: 'neutral',
    Adhoc: 'violet',
    'With Order': 'primary',
    Present: 'success',
    Absent: 'danger',
    'Not Marked': 'neutral',
  }
  return map[status] || 'neutral'
}

export const fileSize = (bytes) => {
  if (!bytes) return '0 KB'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export const csvEscape = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`

export const initials = (name = '') =>
  name.split(' ').filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join('')

export const isOverdue = (a) =>
  a.expected_completion && a.status !== 'Completed' && a.status !== 'Cancelled' &&
  a.expected_completion < todayISO()

export const siteLabel = (row) => row?.site_label || 'Not Applicable'

export const unitsForDivision = (divisions, divisionId) => {
  const d = divisions.find((x) => String(x.id) === String(divisionId))
  return {
    supplies: (d?.supplies || []).filter((s) => s.active !== false),
    substations: (d?.substations || []).filter((s) => s.active !== false),
  }
}

export const assignmentType = (row) => row?.assignment_type || (row?.order_id ? 'With Order' : 'Adhoc')

export const paymentTone = (status) => statusTone(status)

export const orgPayload = (form) => ({
  division_id: form.division_id || null,
  supply_id: form.supply_id || null,
  substation_id: form.substation_id || null,
})
