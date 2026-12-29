import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useSearchParams } from 'react-router-dom'
import {
  Wallet, CalendarRange, RefreshCw,
  FileSpreadsheet, FileText, Pencil, Banknote, FilterX, Search, AlertTriangle, Printer,
  ChevronDown, ChevronRight, Maximize2, Minimize2, MoreVertical, RotateCcw,
  LayoutList, Table2, Eye, Lock, BookOpen,
} from 'lucide-react'
import { api, downloadPayrollExport, downloadPayrollStatement } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, Empty, Modal, Field, Spinner, SearchBox,
} from '../components/ui'
import PersonAvatar from '../components/PersonAvatar'
import SalarySlip from '../components/SalarySlip'
import { inr, inr2, fmtDate, statusTone, currentMonth, salaryTypeLabel, todayISO } from '../utils'

const METHODS = ['Cash', 'Bank Transfer', 'UPI', 'Other']
const PAYMENT_STATUSES = ['Unpaid', 'Partially Paid', 'Paid']

const money = (v) => Math.round((Number(v) || 0) * 100) / 100

const monthLabel = (value) => {
  if (!value) return ''
  const [year, mo] = String(value).split('-')
  const d = new Date(Number(year), Number(mo) - 1, 1)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleString('en-IN', { month: 'long', year: 'numeric' })
}

const monthBounds = (value) => {
  const key = value || currentMonth()
  const [year, mo] = String(key).split('-')
  const last = new Date(Number(year), Number(mo), 0).getDate()
  if (!year || !mo || Number.isNaN(last)) {
    return { from_date: `${key}-01`, to_date: `${key}-28` }
  }
  return {
    from_date: `${year}-${mo}-01`,
    to_date: `${year}-${mo}-${String(last).padStart(2, '0')}`,
  }
}

const pad2 = (n) => String(n).padStart(2, '0')
const parseISODate = (value) => {
  const [y, m, d] = String(value || '').split('-').map(Number)
  if (!y || !m || !d) return null
  const dt = new Date(y, m - 1, d)
  return Number.isNaN(dt.getTime()) ? null : dt
}
const rangeForMonth = (year, month) => {
  const last = new Date(year, month, 0).getDate()
  return { from_date: `${year}-${pad2(month)}-01`, to_date: `${year}-${pad2(month)}-${pad2(last)}` }
}
const singleMonthKey = (fromDate, toDate) => {
  const start = parseISODate(fromDate)
  const end = parseISODate(toDate)
  if (!start || !end) return ''
  if (start.getFullYear() !== end.getFullYear() || start.getMonth() !== end.getMonth()) return ''
  const last = new Date(end.getFullYear(), end.getMonth() + 1, 0).getDate()
  if (start.getDate() !== 1 || end.getDate() !== last) return ''
  return `${end.getFullYear()}-${pad2(end.getMonth() + 1)}`
}
const fyStartYear = (now = new Date()) => (now.getMonth() + 1 >= 4 ? now.getFullYear() : now.getFullYear() - 1)
const periodPresetRange = (key, now = new Date()) => {
  const y = now.getFullYear()
  const m = now.getMonth() + 1
  if (key === 'this-month') return rangeForMonth(y, m)
  if (key === 'last-month') {
    const prev = new Date(y, m - 2, 1)
    return rangeForMonth(prev.getFullYear(), prev.getMonth() + 1)
  }
  if (key === 'this-quarter') {
    const startMonth = Math.floor((m - 1) / 3) * 3 + 1
    return {
      from_date: rangeForMonth(y, startMonth).from_date,
      to_date: rangeForMonth(y, startMonth + 2).to_date,
    }
  }
  if (key === 'this-fy') {
    const start = fyStartYear(now)
    return { from_date: `${start}-04-01`, to_date: `${start + 1}-03-31` }
  }
  if (key === 'last-fy') {
    const start = fyStartYear(now) - 1
    return { from_date: `${start}-04-01`, to_date: `${start + 1}-03-31` }
  }
  return null
}
const PERIOD_PRESETS = [
  { key: 'this-month', label: 'This Month' },
  { key: 'last-month', label: 'Last Month' },
  { key: 'this-quarter', label: 'This Quarter' },
  { key: 'this-fy', label: 'This FY (Apr–Mar)' },
  { key: 'last-fy', label: 'Last FY' },
]

const suggestedAdvanceDeduction = (line, form = {}) => {
  const additions = money(form.other_additions ?? line?.other_additions ?? line?.adjustment_amount)
  const otherDed = money(form.other_deductions ?? line?.other_deductions)
  const otPay = line?.salary_type === 'other' ? 0 : money(line?.overtime_amount)
  const gross = money((line?.base_earnings || 0) + otPay + additions)
  const previous = money(line?.previous_advance ?? line?.advance_outstanding)
  const available = money(Math.max(0, gross - otherDed))
  return money(Math.min(previous, available))
}

const adjustmentStatusOf = (previous, deducted, remainingAdvance) => {
  const prev = money(previous)
  const adj = money(deducted)
  const rem = money(remainingAdvance)
  if (prev <= 0 && adj <= 0 && rem <= 0) return ''
  if (rem <= 0) return 'Fully Adjusted'
  if (adj > 0) return 'Partially Adjusted'
  return 'Pending'
}

const livePay = (line, form = {}, useStored = false) => {
  const paid = money(line?.paid_amount)
  if (useStored && line) {
    const net = money(line.net_payable)
    const previous = money(line.previous_advance ?? line.advance_outstanding)
    const deduction = money(line.advance_deduction)
    const remainingAdvance = money(line.remaining_advance ?? Math.max(0, previous - deduction))
    return {
      base: money(line.base_earnings),
      ot: line.salary_type === 'other' ? 0 : money(line.overtime_amount),
      additions: money(line.other_additions ?? line.adjustment_amount),
      otherEarnings: line.salary_type === 'other' ? money(line.other_additions ?? line.adjustment_amount) : money((line.overtime_amount || 0) + (line.other_additions ?? line.adjustment_amount)),
      deductions: money(line.other_deductions),
      given: money(line.period_advance_total),
      gross: money(line.gross_amount),
      previous,
      outstanding: previous,
      deduction,
      remainingAdvance,
      net,
      netRecoverable: remainingAdvance,
      paid,
      remaining: money(Math.max(0, net - paid)),
      canPay: money(Math.max(0, net - paid)) > 0,
      adjustmentStatus: line.adjustment_status || adjustmentStatusOf(previous, deduction, remainingAdvance),
    }
  }
  const base = money(line?.base_earnings)
  const ot = line?.salary_type === 'other' ? 0 : money(line?.overtime_amount)
  const additions = money(form.other_additions ?? line?.other_additions ?? line?.adjustment_amount)
  const given = money(line?.period_advance_total)
  const gross = money(base + ot + additions)
  const deductions = money(Math.min(Math.max(0, money(form.other_deductions ?? line?.other_deductions)), gross))
  const previous = money(line?.previous_advance ?? line?.advance_outstanding)
  const requested = form.advance_deduction === '' || form.advance_deduction === undefined
    ? suggestedAdvanceDeduction(line, form)
    : money(form.advance_deduction)
  const available = money(Math.max(0, gross - deductions))
  const deduction = money(Math.min(Math.max(0, requested), previous, available))
  const remainingAdvance = money(Math.max(0, previous - deduction))
  const net = money(Math.max(0, gross - deduction - deductions))
  const remaining = money(Math.max(0, net - paid))
  return {
    base,
    ot,
    additions,
    otherEarnings: money(ot + additions),
    deductions,
    given,
    gross,
    previous,
    outstanding: previous,
    deduction,
    remainingAdvance,
    net,
    netRecoverable: remainingAdvance,
    paid,
    remaining,
    canPay: remaining > 0,
    adjustmentStatus: adjustmentStatusOf(previous, deduction, remainingAdvance),
  }
}

const lineRemaining = (line) => money(Math.max(0, money(line?.net_payable) - money(line?.paid_amount)))

const lineCanPay = (line) => lineRemaining(line) > 0

const lineKey = (line) => String(line?.id || line?.labourer_id || '')

const paymentDigest = async (text) => {
  try {
    if (typeof crypto !== 'undefined' && crypto.subtle) {
      const bytes = new TextEncoder().encode(text)
      const hash = await crypto.subtle.digest('SHA-256', bytes)
      return Array.from(new Uint8Array(hash)).slice(0, 16).map((b) => b.toString(16).padStart(2, '0')).join('')
    }
  } catch { /* fall through to deterministic fallback */ }
  let a = 2166136261
  for (let i = 0; i < text.length; i += 1) {
    a ^= text.charCodeAt(i)
    a = Math.imul(a, 16777619)
  }
  return `k${(a >>> 0).toString(16)}`
}

const bulkIdempotencyKeys = async (settlementId, items, shared, nonce) => {
  const keys = {}
  for (const item of items) {
    const seed = [
      'bulk', nonce || '', settlementId, item.line_id, item.labourer_id, item.amount,
      shared.payment_date, shared.method, shared.reference_number, shared.notes,
    ].join('|')
    keys[item.line_id] = await paymentDigest(seed)
  }
  return keys
}

const linePaymentStatus = (line) => {
  const net = money(line?.net_payable)
  const paid = money(line?.paid_amount)
  const previous = money(line?.previous_advance ?? line?.advance_outstanding)
  const deducted = money(line?.advance_deduction ?? line?.adjusted_this_month)
  const remainingAdvance = money(line?.remaining_advance ?? Math.max(0, previous - deducted))
  if (net <= 0) return line?.adjustment_status || adjustmentStatusOf(previous, deducted, remainingAdvance) || 'Paid'
  return line?.payment_status || (paid > 0
    ? (paid + 0.009 >= net ? 'Paid' : 'Partially Paid')
    : 'Unpaid')
}

const sheetStatusTone = (status, remaining) => {
  if (status === 'Paid' || status === 'Fully Adjusted') return 'success'
  if (status === 'Partially Paid' || status === 'Partially Adjusted') return 'warn'
  if (status === 'Unpaid') return remaining > 0 ? 'danger' : 'warn'
  return statusTone(status)
}

const PAY_LOCKED_LEFT = [
  { key: 'select', width: 36, label: '' },
  { key: 'expand', width: 32, label: '' },
  { key: 'labourer', width: 155, label: 'Labourer' },
]
const PAY_SCROLL = [
  { key: 'type', width: 104, label: 'Type' },
  { key: 'rate', width: 104, label: 'Rate' },
  { key: 'work', width: 104, label: 'Present / Qty', group: 'work', align: 'num' },
  { key: 'ot_hours', width: 68, label: 'OT Hrs', group: 'work', align: 'num' },
  { key: 'base', width: 96, label: 'Base', group: 'earn', align: 'num' },
  { key: 'ot_pay', width: 90, label: 'OT Pay', group: 'earn', align: 'num' },
  { key: 'additions', width: 96, label: 'Additions', group: 'earn', align: 'num' },
  { key: 'gross', width: 102, label: 'Gross', group: 'earn', align: 'num' },
  { key: 'adv_given', width: 94, label: 'Adv Given', group: 'recover', align: 'num' },
  { key: 'adv_deducted', width: 102, label: 'Adv Deducted', group: 'recover', align: 'num' },
  { key: 'other_ded', width: 92, label: 'Other Ded.', group: 'recover', align: 'num' },
  { key: 'closing_adv', width: 116, label: 'Closing Adv Due', group: 'recover', align: 'num' },
  { key: 'net', width: 108, label: 'Net Payable', align: 'num' },
  { key: 'paid', width: 105, label: 'Already Paid', align: 'num' },
  { key: 'status', width: 104, label: 'Status' },
]
const PAY_LOCKED_RIGHT = [
  { key: 'balance', width: 115, label: 'Balance Payable', align: 'num' },
  { key: 'actions', width: 96, label: 'Actions' },
]
const PAY_COLS = [...PAY_LOCKED_LEFT, ...PAY_SCROLL, ...PAY_LOCKED_RIGHT]
const PAY_LEFT_OFFSETS = (() => {
  const map = {}
  let left = 0
  PAY_LOCKED_LEFT.forEach((col) => { map[col.key] = left; left += col.width })
  return map
})()
const PAY_RIGHT_OFFSETS = (() => {
  const map = {}
  let right = 0
  ;[...PAY_LOCKED_RIGHT].reverse().forEach((col) => { map[col.key] = right; right += col.width })
  return map
})()
const PAY_LEFT_WIDTH = PAY_LOCKED_LEFT.reduce((sum, col) => sum + col.width, 0)
const PAY_RIGHT_WIDTH = PAY_LOCKED_RIGHT.reduce((sum, col) => sum + col.width, 0)
const PAY_TABLE_WIDTH = PAY_COLS.reduce((sum, col) => sum + col.width, 0)
const PAY_SHEET_COLS = PAY_COLS.length
const PAY_CSS_VARS = (() => {
  const vars = { '--pay-w-left': `${PAY_LEFT_WIDTH}px`, '--pay-w-right': `${PAY_RIGHT_WIDTH}px` }
  PAY_LOCKED_LEFT.forEach((col) => {
    vars[`--pay-l-${col.key}`] = `${PAY_LEFT_OFFSETS[col.key]}px`
    vars[`--pay-w-${col.key}`] = `${col.width}px`
  })
  PAY_LOCKED_RIGHT.forEach((col) => {
    vars[`--pay-r-${col.key}`] = `${PAY_RIGHT_OFFSETS[col.key]}px`
    vars[`--pay-w-${col.key}`] = `${col.width}px`
  })
  return vars
})()
const PAY_SHEET_FILTERS = [
  { key: 'balanceDue', label: 'Balance Due Only' },
  { key: 'salary:monthly', label: 'Monthly Salary' },
  { key: 'salary:daily', label: 'Daily Wage' },
  { key: 'salary:other', label: 'Qty × Rate' },
  { key: 'openAdvance', label: 'Has Open Advance' },
  { key: 'status:Unpaid', label: 'Unpaid' },
  { key: 'status:Partially Paid', label: 'Partially Paid' },
  { key: 'status:Paid', label: 'Paid' },
]
const PAY_VIEW_KEY = 'sep_payroll_view'

function PayrollRowMenu({ line, canRun, onView, onAdjust, onOvertime, onPay, onPayslip }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ top: 0, left: 0 })
  const btnRef = useRef(null)
  const menuRef = useRef(null)
  const canEditLine = !!line?.id && !!canRun
  const editTitle = !canRun ? 'Switch to a single month to record payments or finalize' : (line?.id ? '' : 'Prepare payroll for this month first')
  const hasOt = line?.salary_type !== 'other' && (line?.overtime_details || []).length > 0
  const itemCount = 4 + (hasOt ? 1 : 0)
  const menuH = itemCount * 36 + 26

  const place = () => {
    const btn = btnRef.current
    if (!btn) return
    const rect = btn.getBoundingClientRect()
    const menuW = 216
    const left = Math.max(8, Math.min(rect.right - menuW, window.innerWidth - menuW - 8))
    const below = rect.bottom + 6
    const top = below + menuH > window.innerHeight - 8 ? Math.max(8, rect.top - menuH - 6) : below
    setPos({ top, left })
  }

  useEffect(() => {
    if (!open) return undefined
    place()
    const onDown = (e) => {
      if (btnRef.current?.contains(e.target)) return
      if (menuRef.current?.contains(e.target)) return
      setOpen(false)
    }
    const onKey = (e) => { if (e.key === 'Escape') { setOpen(false); btnRef.current?.focus() } }
    const onMove = () => setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    window.addEventListener('resize', onMove)
    window.addEventListener('scroll', onMove, true)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('resize', onMove)
      window.removeEventListener('scroll', onMove, true)
    }
  }, [open])

  const choose = (fn) => (e) => {
    e.stopPropagation()
    setOpen(false)
    fn()
  }

  return (
    <>
      <button ref={btnRef} type="button"
        className={`row-menu-btn ${open ? 'open' : ''}`}
        aria-label="Payroll row actions" aria-haspopup="menu" aria-expanded={open} title="Actions"
        onClick={(e) => { e.stopPropagation(); setOpen((v) => !v) }}>
        <MoreVertical size={16} />
      </button>
      {open && createPortal(
        <div ref={menuRef} className="row-menu" role="menu"
          style={{ top: pos.top, left: pos.left }} onClick={(e) => e.stopPropagation()}>
          <button type="button" role="menuitem" className="row-menu-item" onClick={choose(onView)}>
            <Eye size={15} /> View / Salary Slip
          </button>
          <button type="button" role="menuitem" className="row-menu-item" onClick={choose(onPayslip)}>
            <Printer size={15} /> Payslip (PDF / Print)
          </button>
          <button type="button" role="menuitem" className="row-menu-item"
            disabled={!canEditLine} title={editTitle} onClick={choose(onAdjust)}>
            <Pencil size={15} /> Adjust / Deductions
          </button>
          {hasOt && (
            <button type="button" role="menuitem" className="row-menu-item" onClick={choose(onOvertime)}>
              <CalendarRange size={15} /> Overtime details
            </button>
          )}
          <div className="row-menu-sep" />
          <button type="button" role="menuitem" className="row-menu-item"
            disabled={!canEditLine} title={editTitle}
            onClick={choose(onPay)}>
            <Banknote size={15} /> {lineCanPay(line) ? 'Pay Salary' : 'View / Pay'}
          </button>
        </div>,
        document.body,
      )}
    </>
  )
}

function PayrollExcelRow({
  line, index, expanded, tab, canRun, selected, onSelect, onToggle, onTab, onView, onAdjust, onOvertime, onPay, onPayslip,
}) {
  const key = line.id || line.labourer_id
  const remaining = lineRemaining(line)
  const selectable = Boolean(canRun && line.id && remaining > 0)
  const payStatus = linePaymentStatus(line)
  const isOther = line.salary_type === 'other'
  const closingAdvance = money(line.closing_advance ?? line.remaining_advance)
  const attendanceDays = line.attendance_days || []
  const assignmentRows = line.selected_assignments || line.eligible_assignments || line.work_items || []
  const periodAdvances = line.period_advances || []
  const recoveries = (line.period_recoveries || line.recoveries || []).filter((r) => !r.reversed_at)
  const payments = line.payments || []
  const workLabel = isOther
    ? ((line.quantity_totals || []).map((q) => `${q.quantity} ${q.unit || ''}`.trim()).join(', ') || '—')
    : (line.present_days ?? line.payable_days ?? 0)
  const noQty = isOther && money(line.base_earnings) <= 0 && !assignmentRows.length && !(line.quantity_totals || []).length
  const rateText = line.salary_type === 'monthly'
    ? `${inr(line.monthly_salary)}/mo`
    : line.salary_type === 'other' ? 'Qty × rate' : `${inr(line.daily_wage)}/day`

  const leftCell = (colKey, content, extraClass = '') => (
    <td key={colKey}
      className={`pay-x-sticky pay-x-left pay-x-l-${colKey} ${colKey === 'labourer' ? 'pay-x-sticky-edge-left' : ''} ${extraClass}`}>
      {content}
    </td>
  )
  const rightCell = (colKey, content, extraClass = '') => (
    <td key={colKey}
      className={`pay-x-sticky pay-x-right pay-x-r-${colKey} ${colKey === 'balance' ? 'pay-x-sticky-edge-right' : ''} ${extraClass}`}>
      {content}
    </td>
  )

  return (
    <>
      <tr className={`pay-x-row ${index % 2 === 1 ? 'is-alt' : ''} ${expanded ? 'is-expanded' : ''} ${selected ? 'is-selected' : ''}`}>
        {leftCell('select', (
          <input type="checkbox" className="pay-x-check" checked={!!selected} disabled={!selectable}
            aria-label={`Select ${line.labourer_name} for bulk payment`}
            title={selectable
              ? 'Select for bulk payment'
              : (!canRun ? 'Switch to a single month to record payments' : 'No balance payable to select')}
            onClick={(e) => e.stopPropagation()}
            onChange={() => onSelect(key, !selected)} />
        ))}
        {leftCell('expand', (
          <button type="button" className="pay-x-expand-btn"
            aria-label={expanded ? 'Collapse row details' : 'Expand row details'}
            aria-expanded={expanded} title="Attendance, advance ledger and payment history"
            onClick={() => onToggle(key)}>
            {expanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
          </button>
        ))}
        {leftCell('labourer', (
          <div className="pay-x-name">
            <strong title={line.labourer_name}>{line.labourer_name}</strong>
            <small>
              <span className="mono pay-x-id">{line.labour_code}</span>
              <span className="pay-x-name-sep"> · </span>
              <span>{line.category}</span>
            </small>
          </div>
        ))}
        <td>
          <Badge tone={line.salary_type === 'monthly' ? 'info' : isOther ? 'violet' : 'neutral'}>
            {isOther ? 'Qty × rate' : salaryTypeLabel(line.salary_type)}
          </Badge>
        </td>
        <td><span className="pay-x-rate" title={rateText}>{rateText}</span></td>

        <td className="pay-x-num">{workLabel}</td>
        <td className="pay-x-num">{isOther ? '—' : (line.overtime_hours || 0)}</td>
        <td className="pay-x-num">
          {inr(line.base_earnings)}
          {noQty && <span className="pay-x-nobase-inline" title="Base is ₹0 because no assignment quantity was logged for this range">No Qty</span>}
        </td>
        <td className="pay-x-num">{isOther ? '—' : inr(line.overtime_amount)}</td>
        <td className="pay-x-num">{inr(line.other_additions || line.adjustment_amount)}</td>
        <td className="pay-x-num pay-x-strong">{inr(line.gross_amount)}</td>
        <td className="pay-x-num">{inr(line.period_advance_total)}</td>
        <td className="pay-x-num">{inr(line.advance_deduction)}</td>
        <td className="pay-x-num">{inr(line.other_deductions)}</td>
        <td className="pay-x-num">{inr(closingAdvance)}</td>

        <td className="pay-x-num">{inr(line.net_payable)}</td>
        <td className="pay-x-num">{inr(line.paid_amount)}</td>
        <td className="pay-x-num">
          <Badge tone={sheetStatusTone(payStatus, remaining)}>{payStatus}</Badge>
        </td>
        {rightCell('balance',
          <strong className={remaining > 0 ? 'pay-x-due' : 'pay-x-zero'}>{inr(remaining)}</strong>,
          'pay-x-num')}
        {rightCell('actions', (
          <div className="pay-x-actions">
            {remaining > 0 && line.id && canRun && (
              <button type="button" className="btn btn-primary btn-sm pay-x-quick-pay"
                onClick={() => onPay()}>Pay</button>
            )}
            <PayrollRowMenu line={line} canRun={canRun} onView={onView} onAdjust={onAdjust}
              onOvertime={onOvertime} onPay={onPay} onPayslip={onPayslip} />
          </div>
        ))}
      </tr>
      {expanded && (
        <tr className="pay-x-expand-row">
          <td colSpan={PAY_SHEET_COLS}>
            <div className="pay-x-expand-panel">
              <div className="pay-x-expand-head">
                <div className="pay-x-expand-title">
                  <strong>{line.labourer_name}</strong>
                  <span className="mono">{line.labour_code}</span>
                  {isOther ? (
                    <span className="small muted">
                      {(line.quantity_totals || []).map((q) => `${q.quantity} ${q.unit || ''}`.trim()).join(', ') || 'No assignment quantity logged'}
                    </span>
                  ) : (
                    <span className="small muted">
                      Present {line.present_days ?? 0} · Absent {line.absent_days ?? 0} · Not marked {line.unmarked_days ?? 0} · OT {line.overtime_hours || 0} hrs
                    </span>
                  )}
                </div>
                <div className="pay-x-mini-tabs" role="tablist" aria-label="Row details">
                  <button type="button" role="tab" aria-selected={tab === 'attendance'}
                    className={tab === 'attendance' ? 'active' : ''}
                    onClick={() => onTab(key, 'attendance')}>
                    {isOther ? 'Qty Log' : 'Attendance Log'}
                  </button>
                  <button type="button" role="tab" aria-selected={tab === 'advance'}
                    className={tab === 'advance' ? 'active' : ''}
                    onClick={() => onTab(key, 'advance')}>
                    Advance Ledger
                  </button>
                  <button type="button" role="tab" aria-selected={tab === 'payments'}
                    className={tab === 'payments' ? 'active' : ''}
                    onClick={() => onTab(key, 'payments')}>
                    Payment History
                  </button>
                </div>
                <button type="button" className="btn btn-ghost btn-sm" onClick={onPayslip}
                  title="Open printable salary slip with payment summary">
                  <Printer size={13} /> Payslip
                </button>
              </div>

              {tab === 'attendance' && (
                isOther ? (
                  assignmentRows.length > 0 ? (
                    <div className="table-wrap pay-x-mini-table">
                      <table className="data compact">
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Assignment</th>
                            <th className="num">Qty</th>
                            <th>Unit</th>
                            <th className="num">Rate</th>
                            <th className="num">Amount</th>
                            <th className="num">Paid</th>
                            <th className="num">Remaining</th>
                          </tr>
                        </thead>
                        <tbody>
                          {assignmentRows.map((row) => (
                            <tr key={`${row.assignment_id || row.id}-${row.work_date || ''}`}>
                              <td>{fmtDate(row.work_date)}</td>
                              <td>
                                <div className="cell-main">
                                  <strong>{row.assignment_code || row.order_number || 'Assignment'}</strong>
                                  <small>{row.project_description || row.order_number || ''}</small>
                                </div>
                              </td>
                              <td className="num">{row.quantity || 0}</td>
                              <td>{row.unit || '—'}</td>
                              <td className="num">{inr2(row.rate_per_unit)}</td>
                              <td className="num">{inr2(row.amount || row.line_amount)}</td>
                              <td className="num">{inr2(row.paid_amount)}</td>
                              <td className="num"><strong>{inr2(row.remaining)}</strong></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="small muted pay-x-empty">No assignment quantity logged for this range.</p>
                  )
                ) : attendanceDays.length > 0 ? (
                  <div className="table-wrap pay-x-mini-table">
                    <table className="data compact">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Status</th>
                          <th className="num">Hours</th>
                          <th className="num">OT hrs</th>
                          <th className="num">OT pay</th>
                          <th>Approval</th>
                          <th>Notes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {attendanceDays.map((d) => (
                          <tr key={d.work_date || d.date}>
                            <td>{fmtDate(d.work_date || d.date)}</td>
                            <td><Badge tone={statusTone(d.status)}>{d.status}</Badge></td>
                            <td className="num">{d.hours_worked || 0}</td>
                            <td className="num">{d.overtime_hours || 0}</td>
                            <td className="num">{inr(d.overtime_amount)}</td>
                            <td>
                              {d.status === 'Present'
                                ? (d.overtime_approved ? 'Approved' : (d.hours_incomplete ? 'Hours missing' : 'Not approved'))
                                : '—'}
                            </td>
                            <td>{d.notes || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="small muted pay-x-empty">No attendance marked for this range.</p>
                )
              )}

              {tab === 'advance' && (
                <div className="pay-x-advance-wrap">
                  <div className="pay-x-flow">
                    <div><span>Opening advance</span><strong>{inr2(line.opening_advance ?? line.previous_advance)}</strong></div>
                    <div><span>Advance given</span><strong>{inr2(line.period_advance_total)}</strong></div>
                    <div><span>Advance deducted</span><strong>{inr2(line.advance_deduction)}</strong></div>
                    <div><span>Closing advance due</span><strong>{inr2(closingAdvance)}</strong></div>
                  </div>
                  {(periodAdvances.length > 0 || recoveries.length > 0) ? (
                    <div className="table-wrap pay-x-mini-table">
                      <table className="data compact">
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Entry</th>
                            <th>Reference</th>
                            <th>Mode / Note</th>
                            <th className="num">Amount</th>
                          </tr>
                        </thead>
                        <tbody>
                          {periodAdvances.map((a, i) => (
                            <tr key={`adv-${a.id || a.advance_code || i}`}>
                              <td>{fmtDate(a.advance_date)}</td>
                              <td><Badge tone="info">Advance given</Badge></td>
                              <td className="mono">{a.advance_code || '—'}</td>
                              <td>{[a.payment_method, a.reference_number, a.notes].filter(Boolean).join(' · ') || '—'}</td>
                              <td className="num">{inr2(a.amount)}</td>
                            </tr>
                          ))}
                          {recoveries.map((r, i) => (
                            <tr key={`rec-${r.id || i}`}>
                              <td>{fmtDate(r.settlement_month ? `${r.settlement_month}-01` : (r.created_at || '').slice(0, 10))}</td>
                              <td><Badge tone="success">Advance recovered</Badge></td>
                              <td className="mono">{r.advance_code || '—'}</td>
                              <td>{r.settlement_month ? `Settlement ${r.settlement_month}` : '—'}</td>
                              <td className="num">{inr2(r.amount)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="small muted pay-x-empty">No advances or recoveries recorded in this period.</p>
                  )}
                </div>
              )}

              {tab === 'payments' && (
                payments.length > 0 ? (
                  <div className="table-wrap pay-x-mini-table">
                    <table className="data compact">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Method</th>
                          <th>Reference</th>
                          <th>Note</th>
                          <th className="num">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {payments.map((p, i) => (
                          <tr key={p.id || i}>
                            <td>{fmtDate(p.payment_date)}</td>
                            <td>{p.method || '—'}</td>
                            <td className="mono">{p.reference_number || '—'}</td>
                            <td>{p.notes || '—'}</td>
                            <td className="num">{inr2(p.amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="small muted pay-x-empty">No salary payments recorded for this period.</p>
                )
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  )
}

function PayrollExcelSheet({
  lines, totals, expanded, tabs, canRun, selectedKeys, onSelectRow, onSelectAll, onToggleRow, onTab,
  onView, onAdjust, onOvertime, onPay, onPayslip,
}) {
  const selectableLines = lines.filter((l) => l.id && lineRemaining(l) > 0)
  const allSelectableSelected = canRun && selectableLines.length > 0 && selectableLines.every((l) => selectedKeys.has(String(l.id)))
  const someSelected = canRun && selectableLines.some((l) => selectedKeys.has(String(l.id)))
  const sum = (fn) => lines.reduce((s, l) => s + (Number(fn(l)) || 0), 0)
  const footer = {
    work: sum((l) => (l.salary_type === 'other' ? 0 : (l.present_days ?? l.payable_days ?? 0))),
    ot_hours: sum((l) => (l.salary_type === 'other' ? 0 : (l.overtime_hours || 0))),
    base: sum((l) => l.base_earnings),
    ot_pay: sum((l) => (l.salary_type === 'other' ? 0 : (l.overtime_amount || 0))),
    additions: sum((l) => l.other_additions || l.adjustment_amount),
    gross: sum((l) => l.gross_amount),
    adv_given: sum((l) => l.period_advance_total),
    adv_deducted: sum((l) => l.advance_deduction),
    other_ded: sum((l) => l.other_deductions),
    closing_adv: sum((l) => l.closing_advance ?? l.remaining_advance),
    net: sum((l) => l.net_payable),
    paid: sum((l) => l.paid_amount),
    balance: sum((l) => lineRemaining(l)),
  }
  const leftTh = (col) => (
    <th key={col.key}
      className={`pay-x-sticky pay-x-left pay-x-l-${col.key} ${col.key === 'labourer' ? 'pay-x-sticky-edge-left' : ''}`}>
      {col.label}
    </th>
  )
  const rightTh = (col) => (
    <th key={col.key}
      className={`pay-x-sticky pay-x-right pay-x-r-${col.key} ${col.key === 'balance' ? 'pay-x-sticky-edge-right' : ''}`}>
      {col.label}
    </th>
  )
  const leftFoot = (colKey, content) => (
    <td key={colKey}
      className={`pay-x-sticky pay-x-left pay-x-l-${colKey} ${colKey === 'labourer' ? 'pay-x-sticky-edge-left' : ''}`}>
      {content}
    </td>
  )
  const rightFoot = (colKey, content) => (
    <td key={colKey}
      className={`pay-x-sticky pay-x-right pay-x-r-${colKey} ${colKey === 'balance' ? 'pay-x-sticky-edge-right' : ''}`}>
      {content}
    </td>
  )

  return (
    <div className="pay-sheet-scroll">
      <table className="pay-sheet" style={{ ...PAY_CSS_VARS, width: PAY_TABLE_WIDTH }}>
        <colgroup>
          {PAY_COLS.map((col) => <col key={col.key} style={{ width: col.width }} />)}
        </colgroup>
        <thead>
          <tr className="pay-grp-row">
            <th colSpan={PAY_LOCKED_LEFT.length} className="pay-grp-th pay-grp-identity pay-grp-identity-lock pay-x-sticky pay-x-left">
              Identity
            </th>
            <th colSpan={2} className="pay-grp-th pay-grp-meta">Salary</th>
            <th colSpan={2} className="pay-grp-th pay-grp-work">Attendance</th>
            <th colSpan={4} className="pay-grp-th pay-grp-earn">Earnings</th>
            <th colSpan={4} className="pay-grp-th pay-grp-recover">Recoveries</th>
            <th colSpan={3} className="pay-grp-th pay-grp-settle">Settlement</th>
            <th colSpan={PAY_LOCKED_RIGHT.length} className="pay-grp-th pay-grp-balance pay-grp-balance-lock pay-x-sticky pay-x-right">
              Balance
            </th>
          </tr>
          <tr className="pay-col-row">
            <th className="pay-x-check-th pay-x-check-col pay-x-sticky pay-x-left pay-x-l-select">
              <input type="checkbox" className="pay-x-check" ref={(el) => { if (el) el.indeterminate = someSelected && !allSelectableSelected }}
                checked={allSelectableSelected} disabled={!canRun || selectableLines.length === 0}
                aria-label="Select all payable rows for bulk payment"
                title={!canRun ? 'Switch to a single month to record payments' : (selectableLines.length ? 'Select all rows with balance payable' : 'No rows have balance payable')}
                onChange={() => onSelectAll(!allSelectableSelected, selectableLines.map((l) => String(l.id)))} />
            </th>
            {PAY_LOCKED_LEFT.slice(1).map((col) => leftTh(col))}
            {PAY_SCROLL.map((col) => (
              <th key={col.key} className={`pay-x-col-${col.group || 'meta'} ${col.align === 'num' ? 'pay-x-num' : ''}`}>
                {col.label}
              </th>
            ))}
            {PAY_LOCKED_RIGHT.map((col) => rightTh(col))}
          </tr>
        </thead>
        <tbody>
          {lines.map((line, index) => {
            const key = line.id || line.labourer_id
            return (
              <PayrollExcelRow key={key} line={line} index={index} canRun={canRun}
                expanded={!!expanded[key]} tab={tabs[key] || 'attendance'}
                selected={!!line.id && selectedKeys.has(String(line.id))}
                onSelect={onSelectRow} onToggle={onToggleRow} onTab={onTab}
                onView={() => onView(line)} onAdjust={() => onAdjust(line)}
                onOvertime={() => onOvertime(line)} onPay={() => onPay(line)}
                onPayslip={() => onPayslip(line)} />
            )
          })}
        </tbody>
        <tfoot>
          <tr className="pay-x-total-row">
            {leftFoot('select', '')}
            {leftFoot('expand', '')}
            {leftFoot('labourer', `TOTAL · ${totals.labourer_count} labourer${totals.labourer_count === 1 ? '' : 's'}`)}
            <td />
            <td />
            <td className="pay-x-num">{footer.work}</td>
            <td className="pay-x-num">{footer.ot_hours}</td>
            <td className="pay-x-num">{inr(footer.base)}</td>
            <td className="pay-x-num">{inr(footer.ot_pay)}</td>
            <td className="pay-x-num">{inr(footer.additions)}</td>
            <td className="pay-x-num">{inr(footer.gross)}</td>
            <td className="pay-x-num">{inr(footer.adv_given)}</td>
            <td className="pay-x-num">{inr(footer.adv_deducted)}</td>
            <td className="pay-x-num">{inr(footer.other_ded)}</td>
            <td className="pay-x-num">{inr(footer.closing_adv)}</td>
            <td className="pay-x-num">{inr(footer.net)}</td>
            <td className="pay-x-num">{inr(footer.paid)}</td>
            <td className="pay-x-num">—</td>
            {rightFoot('balance', inr(footer.balance))}
            {rightFoot('actions', '')}
          </tr>
        </tfoot>
      </table>
      {lines.length === 0 && (
        <Empty icon={Wallet} title="No payroll records for these filters"
          message="No labourers match the selected period and filters. Change the period or clear the filter chips." />
      )}
    </div>
  )
}

export default function Payroll() {
  const [params, setParams] = useSearchParams()
  const toast = useToast()
  const initialMonth = params.get('month') || currentMonth()
  const initialBounds = monthBounds(initialMonth)
  const initialRange = {
    from_date: params.get('from_date') || initialBounds.from_date,
    to_date: params.get('to_date') || initialBounds.to_date,
  }
  const [month, setMonth] = useState(initialMonth)
  const [preview, setPreview] = useState(null)
  const [settlement, setSettlement] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState('')
  const [editLine, setEditLine] = useState(null)
  const [payLine, setPayLine] = useState(null)
  const [form, setForm] = useState({})
  const [payForm, setPayForm] = useState({ amount: '', payment_date: todayISO(), method: 'Cash', reference_number: '', notes: '' })
  const [amountTouched, setAmountTouched] = useState(false)
  const [confirm, setConfirm] = useState('')
  const [detail, setDetail] = useState(null)
  const [otLine, setOtLine] = useState(null)
  const [draft, setDraft] = useState({
    labourer_id: params.get('labourer_id') || '',
    salary_type: params.get('salary_type') || '',
    payment_status: params.get('payment_status') || '',
    search: params.get('search') || '',
    ...initialRange,
  })
  const [filters, setFilters] = useState(draft)
  const [view, setViewState] = useState(() => {
    try { return localStorage.getItem(PAY_VIEW_KEY) === 'smart' ? 'smart' : 'excel' } catch { return 'excel' }
  })
  const [fullScreen, setFullScreen] = useState(false)
  const [expandedRows, setExpandedRows] = useState({})
  const [rowTabs, setRowTabs] = useState({})
  const [sheetSearch, setSheetSearch] = useState('')
  const [sheetChips, setSheetChips] = useState({ balanceDue: false, openAdvance: false, salary: '', status: '' })
  const [showMoreKpis, setShowMoreKpis] = useState(false)
  const [customOpen, setCustomOpen] = useState(false)
  const [monthOpen, setMonthOpen] = useState(false)
  const [finalizeConfirm, setFinalizeConfirm] = useState(false)
  const [reopenConfirm, setReopenConfirm] = useState(false)
  const [reloadTick, setReloadTick] = useState(0)
  const [selectedKeys, setSelectedKeys] = useState(() => new Set())
  const [bulkOpen, setBulkOpen] = useState(false)
  const [bulkForm, setBulkForm] = useState({ payment_date: todayISO(), method: 'Cash', reference_number: '', notes: '' })
  const [bulkConfirm, setBulkConfirm] = useState(false)
  const [bulkErrors, setBulkErrors] = useState([])
  const [payslipLine, setPayslipLine] = useState(null)
  const payKey = useRef('')
  const bulkKey = useRef('')
  const bulkRetryKeys = useRef({})
  const bulkRunning = useRef(false)

  const setView = (next) => {
    setViewState(next)
    try { localStorage.setItem(PAY_VIEW_KEY, next) } catch { /* ignore storage errors */ }
    if (next !== 'excel') setFullScreen(false)
  }

  const toggleSheetChip = (chip) => {
    if (chip.startsWith('salary:')) {
      const value = chip.slice('salary:'.length)
      setSheetChips((prev) => ({ ...prev, salary: prev.salary === value ? '' : value }))
    } else if (chip.startsWith('status:')) {
      const value = chip.slice('status:'.length)
      setSheetChips((prev) => ({ ...prev, status: prev.status === value ? '' : value }))
    } else {
      setSheetChips((prev) => ({ ...prev, [chip]: !prev[chip] }))
    }
  }

  const sheetChipActive = (chip) => {
    if (chip.startsWith('salary:')) return sheetChips.salary === chip.slice('salary:'.length)
    if (chip.startsWith('status:')) return sheetChips.status === chip.slice('status:'.length)
    return !!sheetChips[chip]
  }

  const toggleRow = (key) => setExpandedRows((prev) => ({ ...prev, [key]: !prev[key] }))
  const setRowTab = (key, tab) => setRowTabs((prev) => ({ ...prev, [key]: tab }))

  const filterParams = (extra = {}) => {
    const next = {}
    const nextMonth = extra.month !== undefined ? extra.month : month
    if (nextMonth) next.month = nextMonth
    ;['from_date', 'to_date', 'labourer_id', 'salary_type', 'payment_status', 'search'].forEach((key) => {
      if (extra[key]) next[key] = extra[key]
    })
    return next
  }

  const loadSeq = useRef(0)
  const load = async (range = filters) => {
    const fromDate = range.from_date || monthBounds(month).from_date
    const toDate = range.to_date || monthBounds(month).to_date
    const periodMonth = singleMonthKey(fromDate, toDate)
    const seq = loadSeq.current + 1
    loadSeq.current = seq
    setLoading(true)
    setLoadError('')
    try {
      if (periodMonth) {
        const row = await api.post('/payroll/settlements', { month: periodMonth })
        if (loadSeq.current !== seq) return
        setSettlement(row)
        setMonth(periodMonth)
      } else {
        setSettlement(null)
      }
      const qs = new URLSearchParams({ from_date: fromDate, to_date: toDate })
      if (periodMonth) qs.set('month', periodMonth)
      const data = await api.get(`/payroll/preview?${qs}`)
      if (loadSeq.current !== seq) return
      setPreview(data)
    } catch (e) {
      if (loadSeq.current !== seq) return
      if (e.status !== 401) {
        setLoadError(e.message || 'Could not load payroll. Please try again.')
        toast.error(e.message)
      }
    } finally {
      if (loadSeq.current === seq) setLoading(false)
    }
  }

  useEffect(() => { load(filters) }, [filters.from_date, filters.to_date, reloadTick]) // eslint-disable-line react-hooks/exhaustive-deps

  const applyRange = (fromDate, toDate, extra = {}) => {
    if (fromDate && toDate && toDate < fromDate) {
      toast.error('To date cannot be earlier than from date')
      return
    }
    const next = {
      ...filters,
      ...extra,
      from_date: fromDate,
      to_date: toDate,
    }
    setDraft((prev) => ({ ...prev, ...next }))
    setFilters(next)
    const periodMonth = singleMonthKey(fromDate, toDate)
    if (periodMonth) setMonth(periodMonth)
    setParams(filterParams({ ...next, month: periodMonth }))
  }

  const activePreset = PERIOD_PRESETS.find((p) => {
    const range = periodPresetRange(p.key)
    return range && range.from_date === filters.from_date && range.to_date === filters.to_date
  })?.key || (singleMonthKey(filters.from_date, filters.to_date) ? 'month' : 'custom')
  const singleMonth = singleMonthKey(filters.from_date, filters.to_date)
  const isSingleMonth = !!singleMonth
  const consolidatedMode = !isSingleMonth
  const customRangeActive = activePreset === 'custom'

  const selectMonth = (value) => {
    if (!value) {
      toast.error('Select a payroll month')
      return
    }
    const bounds = monthBounds(value)
    setMonth(value)
    applyRange(bounds.from_date, bounds.to_date)
  }

  const selectPreset = (key) => {
    const range = periodPresetRange(key)
    if (!range) return
    applyRange(range.from_date, range.to_date)
  }

  const applyCustomRange = () => {
    if (!draft.from_date || !draft.to_date) {
      toast.error('Select both From and To dates')
      return false
    }
    if (draft.to_date < draft.from_date) {
      toast.error('To date cannot be earlier than from date')
      return false
    }
    applyRange(draft.from_date, draft.to_date)
    return true
  }

  const applyFilters = () => {
    if (draft.from_date && draft.to_date && draft.to_date < draft.from_date) {
      toast.error('To date cannot be earlier than from date')
      return
    }
    const next = {
      ...draft,
      from_date: draft.from_date || monthBounds(month).from_date,
      to_date: draft.to_date || monthBounds(month).to_date,
    }
    applyRange(next.from_date, next.to_date, {
      labourer_id: next.labourer_id,
      salary_type: next.salary_type,
      payment_status: next.payment_status,
      search: next.search,
    })
    setReloadTick((t) => t + 1)
  }

  const resetFilters = () => {
    const baseMonth = singleMonth || month
    const bounds = monthBounds(baseMonth)
    const blank = { labourer_id: '', salary_type: '', payment_status: '', search: '', ...bounds }
    setDraft(blank)
    setFilters(blank)
    setParams({ month: baseMonth, from_date: bounds.from_date, to_date: bounds.to_date })
    setReloadTick((t) => t + 1)
  }

  const sourceLines = preview ? (preview.lines || []) : (settlement?.lines || [])
  const periodFrom = preview?.from_date || filters.from_date
  const periodTo = preview?.to_date || filters.to_date
  const periodText = periodFrom && periodTo ? `${fmtDate(periodFrom)} to ${fmtDate(periodTo)}` : monthLabel(month)
  const lines = useMemo(() => sourceLines.filter((line) => {
    if (filters.labourer_id && String(line.labourer_id) !== String(filters.labourer_id)) return false
    if (filters.salary_type && (line.salary_type || 'daily') !== filters.salary_type) return false
    const paymentStatus = line.payment_status || (line.paid_amount > 0
      ? (line.paid_amount + 0.009 >= (line.net_payable || 0) ? 'Paid' : 'Partially Paid')
      : 'Unpaid')
    if (filters.payment_status && paymentStatus !== filters.payment_status) return false
    if (filters.search) {
      const t = filters.search.toLowerCase()
      if (!`${line.labourer_name || ''} ${line.labour_code || ''} ${line.category || ''}`.toLowerCase().includes(t)) return false
    }
    return true
  }), [sourceLines, filters])

  const displayLines = useMemo(() => lines.filter((line) => {
    const status = linePaymentStatus(line)
    const remaining = lineRemaining(line)
    const closingAdvance = money(line.closing_advance ?? line.remaining_advance)
    if (sheetChips.balanceDue && !(remaining > 0)) return false
    if (sheetChips.salary && (line.salary_type || 'daily') !== sheetChips.salary) return false
    if (sheetChips.openAdvance && !(closingAdvance > 0)) return false
    if (sheetChips.status && status !== sheetChips.status) return false
    if (sheetSearch.trim()) {
      const t = sheetSearch.trim().toLowerCase()
      if (!`${line.labourer_name || ''} ${line.labour_code || ''} ${line.category || ''}`.toLowerCase().includes(t)) return false
    }
    return true
  }), [lines, sheetChips, sheetSearch])

  const sheetActiveFilterCount = [
    sheetChips.balanceDue, sheetChips.openAdvance, sheetChips.salary, sheetChips.status, sheetSearch.trim(),
  ].filter(Boolean).length

  const clearSheetFilters = () => {
    setSheetChips({ balanceDue: false, openAdvance: false, salary: '', status: '' })
    setSheetSearch('')
  }

  const totals = useMemo(() => {
    const sum = (key) => lines.reduce((s, l) => s + (Number(l[key]) || 0), 0)
    const remaining = lines.reduce((s, l) => s + lineRemaining(l), 0)
    return {
      labourer_count: lines.length,
      gross_amount: sum('gross_amount'),
      overtime_amount: sum('overtime_amount'),
      period_advance_total: sum('period_advance_total'),
      advance_deduction: sum('advance_deduction'),
      other_deductions: sum('other_deductions'),
      other_additions: sum('other_additions') || sum('adjustment_amount'),
      net_payable: sum('net_payable'),
      paid_amount: sum('paid_amount'),
      remaining,
      unmarked_days: sum('unmarked_days'),
    }
  }, [lines])

  const sheetTotals = useMemo(() => {
    const sum = (key) => displayLines.reduce((s, l) => s + (Number(l[key]) || 0), 0)
    return {
      labourer_count: displayLines.length,
      gross_amount: sum('gross_amount'),
      overtime_amount: sum('overtime_amount'),
      period_advance_total: sum('period_advance_total'),
      advance_deduction: sum('advance_deduction'),
      other_deductions: sum('other_deductions'),
      other_additions: sum('other_additions') || sum('adjustment_amount'),
      net_payable: sum('net_payable'),
      paid_amount: sum('paid_amount'),
      remaining: displayLines.reduce((s, l) => s + lineRemaining(l), 0),
      unmarked_days: sum('unmarked_days'),
    }
  }, [displayLines])

  useEffect(() => {
    if (!fullScreen) return undefined
    const onKey = (e) => { if (e.key === 'Escape') setFullScreen(false) }
    document.body.classList.add('pay-sheet-locked')
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.classList.remove('pay-sheet-locked')
      window.removeEventListener('keydown', onKey)
    }
  }, [fullScreen])

  const openAdjust = (line) => {
    if (!runMode) {
      toast.error(runModeBlock || 'Adjustments are available in Payroll Run Mode only')
      return
    }
    setEditLine(line)
    setForm({
      overtime_hours: line.overtime_hours || (line.overtime_days ? line.overtime_days * 8 : 0),
      other_additions: line.other_additions || line.adjustment_amount || 0,
      other_addition_notes: line.other_addition_notes || line.adjustment_reason || '',
      adjustment_amount: line.adjustment_amount || 0,
      adjustment_reason: line.adjustment_reason || '',
      other_deductions: line.other_deductions || 0,
      other_deduction_notes: line.other_deduction_notes || '',
      advance_deduction: money(line.advance_deduction),
      notes: line.notes || '',
    })
  }

  const status = settlement?.status || preview?.status || 'open'
  const isFinalized = status === 'finalized'
  const canEdit = !!settlement && !isFinalized
  const runMode = isSingleMonth && !isFinalized
  const runModeBlock = consolidatedMode
    ? 'Switch to a single month to record payments or finalize'
    : isFinalized ? 'This month is finalized and locked. Reopen the month to edit.' : ''
  const runModeHint = consolidatedMode
    ? 'Consolidated Report Mode — read-only roll-up across the selected range. Excel and PDF export are enabled; Pay, Adjust and Finalize are disabled. Switch to a single month to record payments or finalize.'
    : isFinalized
      ? `Finalized and locked for ${monthLabel(singleMonth || month)}. Reopen the month to edit payments or adjustments.`
      : `Payroll Run Mode — payments, adjustments and finalize are enabled for ${monthLabel(singleMonth || month)}.`
  const labourers = preview?.labourers || []
  const warnings = preview?.warnings || []
  const defaultBulkDate = todayISO()
  const bulkMethod = bulkForm.method === 'Bank' ? 'Bank Transfer' : bulkForm.method

  useEffect(() => {
    setSelectedKeys(new Set())
    setBulkOpen(false)
    setBulkErrors([])
  }, [filters.from_date, filters.to_date, sheetSearch, sheetChips.balanceDue, sheetChips.salary, sheetChips.status])

  useEffect(() => {
    if (!runMode || displayLines.length === 0) {
      setSelectedKeys((prev) => (prev.size ? new Set() : prev))
      return
    }
    setSelectedKeys((prev) => {
      if (!prev.size) return prev
      const payable = new Set(displayLines.filter((l) => l.id && lineRemaining(l) > 0).map((l) => String(l.id)))
      const next = new Set([...prev].filter((k) => payable.has(k)))
      return next.size === prev.size ? prev : next
    })
  }, [displayLines, runMode])

  const selectedLines = useMemo(
    () => displayLines.filter((l) => l.id && selectedKeys.has(String(l.id)) && lineRemaining(l) > 0),
    [displayLines, selectedKeys],
  )
  const selectedTotal = useMemo(() => selectedLines.reduce((s, l) => s + lineRemaining(l), 0), [selectedLines])

  const toggleSelectRow = (key, checked) => {
    if (!runMode) {
      toast.error(runModeBlock || 'Bulk payment is available in Payroll Run Mode only')
      return
    }
    setSelectedKeys((prev) => {
      const next = new Set(prev)
      if (checked) next.add(String(key))
      else next.delete(String(key))
      return next
    })
  }

  const selectAllRows = (checked, keys) => {
    if (!runMode) {
      toast.error(runModeBlock || 'Bulk payment is available in Payroll Run Mode only')
      return
    }
    setSelectedKeys(checked ? new Set(keys.map(String)) : new Set())
  }

  const openBulkPay = () => {
    if (!runMode) {
      toast.error(runModeBlock || 'Bulk payment is available in Payroll Run Mode only')
      return
    }
    if (!selectedLines.length) {
      toast.error('Select at least one row with balance payable')
      return
    }
    bulkKey.current = `bulk-${Date.now()}-${Math.random().toString(16).slice(2)}`
    bulkRetryKeys.current = {}
    setBulkErrors([])
    setBulkConfirm(false)
    setBulkForm({ payment_date: defaultBulkDate, method: 'Cash', reference_number: '', notes: '' })
    setBulkOpen(true)
  }

  const closeBulk = () => {
    if (busy === 'bulk' || bulkRunning.current) return
    setBulkOpen(false)
    setBulkConfirm(false)
    setBulkErrors([])
  }
  const payLive = useMemo(() => livePay(payLine, form), [payLine, form])
  const editLive = useMemo(() => livePay(editLine, form), [editLine, form])
  useEffect(() => {
    if (!payLine || amountTouched) return
    setPayForm((prev) => ({ ...prev, amount: payLive.remaining }))
  }, [payLine, payLive.remaining, amountTouched])

  const saveLine = async () => {
    if (!runMode) {
      toast.error(runModeBlock || 'Adjustments are available in Payroll Run Mode only')
      return
    }
    setBusy('line')
    try {
      await api.put(`/payroll/settlements/${settlement.id}/lines/${editLine.id}`, {
        other_additions: Number(form.other_additions ?? form.adjustment_amount) || 0,
        other_addition_notes: form.other_addition_notes || form.adjustment_reason || '',
        adjustment_amount: Number(form.other_additions ?? form.adjustment_amount) || 0,
        adjustment_reason: form.other_addition_notes || form.adjustment_reason || '',
        other_deductions: Number(form.other_deductions) || 0,
        other_deduction_notes: form.other_deduction_notes || '',
        advance_deduction: form.advance_deduction === '' ? suggestedAdvanceDeduction(editLine, form) : Number(form.advance_deduction),
        notes: form.notes || '',
      })
      toast.success('Payroll line updated')
      setEditLine(null)
      load(filters)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const savePayAdjustments = async () => {
    if (!canEdit || !payLine?.id) return payLine
    const row = await api.put(`/payroll/settlements/${settlement.id}/lines/${payLine.id}`, {
      other_additions: Number(form.other_additions) || 0,
      other_addition_notes: form.other_addition_notes || '',
      other_deductions: Number(form.other_deductions) || 0,
      other_deduction_notes: form.other_deduction_notes || '',
      advance_deduction: form.advance_deduction === '' ? suggestedAdvanceDeduction(payLine, form) : Number(form.advance_deduction),
    })
    setPayLine(row)
    return row
  }

  const bulkPay = async () => {
    if (bulkRunning.current || busy === 'bulk') return
    if (!runMode || !settlement?.id) return
    if (!bulkForm.payment_date) { toast.error('Payment date is required'); return }
    if (['Bank Transfer', 'UPI'].includes(bulkMethod) && !(bulkForm.reference_number || '').trim()) {
      toast.error('Transaction / reference number is required for digital payments')
      return
    }
    const lines = selectedLines
    if (!lines.length) { toast.error('Select at least one row with balance payable'); return }
    const items = lines.map((line) => ({
      line,
      line_id: line.id,
      labourer_id: line.labourer_id,
      amount: lineRemaining(line),
    }))
    bulkRunning.current = true
    setBusy('bulk')
    setBulkErrors([])
    try {
      const keys = await bulkIdempotencyKeys(settlement.id, items, { ...bulkForm, method: bulkMethod }, bulkKey.current)
      Object.entries(bulkRetryKeys.current || {}).forEach(([lineId, key]) => { keys[lineId] = key })
      const failures = []
      const paidIds = []
      for (const item of items) {
        const payload = {
          amount: item.amount,
          payment_date: bulkForm.payment_date,
          method: bulkMethod,
          reference_number: (bulkForm.reference_number || '').trim(),
          notes: (bulkForm.notes || '').trim(),
          idempotency_key: keys[item.line_id],
        }
        try {
          await api.post(`/payroll/settlements/${settlement.id}/lines/${item.line_id}/payments`, payload)
          paidIds.push(String(item.line_id))
        } catch (e) {
          failures.push({ line_id: item.line_id, key: keys[item.line_id], message: `${item.line.labourer_name} (${inr2(item.amount)}): ${e.message}` })
        }
      }
      // Drop keys for rows that succeeded so any retry generates fresh keys for them.
      if (paidIds.length) {
        setSelectedKeys((prev) => {
          const next = new Set(prev)
          paidIds.forEach((id) => next.delete(id))
          return next
        })
      }
      if (failures.length) {
        setBulkErrors(failures.map((f) => f.message))
        setBulkConfirm(false)
        bulkRetryKeys.current = {}
        failures.forEach((f) => { bulkRetryKeys.current[String(f.line_id)] = f.key })
        toast.error(`${failures.length} of ${items.length} payment(s) failed. Review and retry.`)
      } else {
        bulkRetryKeys.current = {}
        toast.success(`${items.length} salary payment${items.length === 1 ? '' : 's'} recorded · ${inr2(items.reduce((s, i) => s + i.amount, 0))}`)
        setBulkOpen(false)
        setBulkConfirm(false)
      }
      if (paidIds.length) load(filters)
    } catch (e) {
      setBulkErrors([e.message])
      toast.error(e.message)
    } finally {
      bulkRunning.current = false
      setBusy('')
    }
  }

  const openPayslip = (line) => {
    setDetail(null)
    setPayslipLine(line)
  }

  const pay = async () => {
    if (!payLive.canPay) { toast.error('Pay Salary is enabled only when net payable is greater than zero'); return }
    const amount = money(payForm.amount)
    if (!(amount > 0)) { toast.error('Payment amount must be greater than zero'); return }
    if (amount - payLive.remaining > 0.009) {
      toast.error(`Payment cannot exceed remaining payable of ${inr2(payLive.remaining)}`); return
    }
    if (['Bank Transfer', 'UPI'].includes(payForm.method) && !(payForm.reference_number || '').trim()) {
      toast.error('Transaction / reference number is required for digital payments'); return
    }
    setBusy('pay')
    try {
      await api.post(`/payroll/settlements/${settlement.id}/lines/${payLine.id}/payments`, {
        ...payForm, amount, idempotency_key: payKey.current,
      })
      toast.success(amount + 0.009 >= payLive.remaining ? 'Full salary payment recorded' : 'Partial salary payment recorded')
      setPayLine(null)
      setConfirm('')
      load(filters)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const finalizeMonth = async () => {
    if (!settlement?.id || !runMode) return
    setBusy('finalize')
    try {
      await api.post(`/payroll/settlements/${settlement.id}/finalize`, {
        confirm_unmarked: true,
        confirm_overtime: true,
      })
      toast.success(`Payroll finalized and locked for ${monthLabel(singleMonth || month)}`)
      setFinalizeConfirm(false)
      setReloadTick((t) => t + 1)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const reopenMonth = async () => {
    if (!settlement?.id) return
    setBusy('reopen')
    try {
      await api.post(`/payroll/settlements/${settlement.id}/reopen`, {})
      toast.success(`Payroll reopened for ${monthLabel(singleMonth || month)}`)
      setReopenConfirm(false)
      setReloadTick((t) => t + 1)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const download = async (format) => {
    setBusy(format)
    try {
      if (format === 'excel') {
        await downloadPayrollExport({
          from_date: filters.from_date,
          to_date: filters.to_date,
          month: singleMonth || '',
          labourer_id: filters.labourer_id,
          salary_type: filters.salary_type,
          payment_status: filters.payment_status,
          search: filters.search,
        })
      } else if (isSingleMonth && settlement?.id) {
        await downloadPayrollStatement(settlement.id, format)
      } else {
        await downloadPayrollExport({
          from_date: filters.from_date,
          to_date: filters.to_date,
          month: singleMonth || '',
          labourer_id: filters.labourer_id,
          salary_type: filters.salary_type,
          payment_status: filters.payment_status,
          search: filters.search,
          format: 'pdf',
        })
      }
      toast.success(`${format === 'excel' ? 'Excel' : 'PDF'} downloaded`)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const printSalarySlip = () => {
    document.body.classList.add('printing-slip')
    const cleanup = () => {
      document.body.classList.remove('printing-slip')
      window.removeEventListener('afterprint', cleanup)
    }
    window.addEventListener('afterprint', cleanup)
    window.print()
    window.setTimeout(cleanup, 1500)
  }

  const openPaySalary = (line) => {
    setDetail(null)
    if (!runMode) {
      toast.error(runModeBlock || 'Payments are available in Payroll Run Mode only')
      return
    }
    const remaining = money(Math.max(0, (line.net_payable || 0) - (line.paid_amount || 0)))
    const nextForm = {
      other_additions: line.other_additions || line.adjustment_amount || 0,
      other_addition_notes: line.other_addition_notes || line.adjustment_reason || '',
      other_deductions: line.other_deductions || 0,
      other_deduction_notes: line.other_deduction_notes || '',
      advance_deduction: money(line.advance_deduction),
    }
    payKey.current = `${line.id}-${Date.now()}-${Math.random().toString(16).slice(2)}`
    setConfirm('')
    setEditLine(null)
    setAmountTouched(false)
    setPayLine(line)
    setForm(nextForm)
    setPayForm({ amount: remaining, payment_date: todayISO(), method: 'Cash', reference_number: '', notes: '' })
  }

  const adjustAdvance = async () => {
    if (!canEdit || !payLine?.id || !runMode) return
    const suggested = suggestedAdvanceDeduction(payLine, form)
    setForm((prev) => ({ ...prev, advance_deduction: suggested }))
    setBusy('line')
    try {
      const row = await api.put(`/payroll/settlements/${settlement.id}/lines/${payLine.id}`, {
        other_additions: Number(form.other_additions) || 0,
        other_addition_notes: form.other_addition_notes || '',
        other_deductions: Number(form.other_deductions) || 0,
        other_deduction_notes: form.other_deduction_notes || '',
        advance_deduction: suggested,
      })
      setPayLine(row)
      toast.success(suggested > 0
        ? `Advance adjusted by ${inr2(suggested)}. Remaining ${inr2(Math.max(0, money(payLine.previous_advance ?? payLine.advance_outstanding) - suggested))} carried forward.`
        : 'No advance available to adjust this month.')
      load(filters)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Payroll</h1>
          <p>Labour-wise earnings from attendance or assignment quantity × rate, plus advances, deductions, net payable and payments.</p>
        </div>
        <div className="page-actions">
          <a className="btn btn-ghost" href="/M_S_I_S_Enterprise_Payroll_User_Manual.pdf" target="_blank" rel="noopener noreferrer">
            <BookOpen size={15} /> User Manual
          </a>
          <button className="btn btn-ghost" onClick={() => load(filters)}><RefreshCw size={15} /> Refresh</button>
          <button className="btn btn-ghost" disabled={busy === 'excel'} onClick={() => download('excel')}>
            <FileSpreadsheet size={15} /> Export to Excel
          </button>
          <button className="btn btn-ghost" disabled={busy === 'pdf'} onClick={() => download('pdf')}>
            <FileText size={15} /> PDF
          </button>
        </div>
      </div>

      <Card className="pay-period-card">
        <div className="pay-period-head">
          <div className="pay-period-title">
            <h3>Payroll Period</h3>
            <p>Choose one month for pay runs, or a quarter / financial year / custom range for a read-only consolidated report.</p>
          </div>
          <span className={`pay-mode-badge ${consolidatedMode ? 'is-consolidated' : isFinalized ? 'is-locked' : 'is-run'}`}>
            {consolidatedMode ? <FileSpreadsheet size={14} /> : isFinalized ? <Lock size={14} /> : <CalendarRange size={14} />}
            {consolidatedMode ? 'Consolidated Report Mode' : isFinalized ? 'Finalized / Locked' : 'Payroll Run Mode'}
          </span>
        </div>
        <div className="pay-period-presets" role="group" aria-label="Period presets">
          {PERIOD_PRESETS.map((preset) => (
            <button key={preset.key} type="button"
              className={`pay-preset ${activePreset === preset.key ? 'active' : ''}`}
              aria-pressed={activePreset === preset.key}
              onClick={() => selectPreset(preset.key)}>
              {preset.label}
            </button>
          ))}
          <button type="button" className={`pay-preset pay-preset-custom ${customRangeActive ? 'active' : ''}`}
            aria-pressed={customRangeActive}
            onClick={() => setCustomOpen(true)}>
            <Pencil size={12} /> Custom Range
          </button>
          <button type="button" className={`pay-preset ${activePreset === 'month' ? 'active' : ''}`}
            aria-pressed={activePreset === 'month'}
            title="Select any single payroll month"
            onClick={() => setMonthOpen(true)}>
            <CalendarRange size={12} /> Pick Month
          </button>
        </div>
        <div className="pay-period-summary">
          <div className="pay-period-range">
            <span>Selected period</span>
            <strong>{periodText}</strong>
            {singleMonth && <Badge tone="info">{monthLabel(singleMonth)}</Badge>}
          </div>
          <p className="pay-period-hint">{runModeHint}</p>
        </div>
        <div className="pay-period-filters">
          <select className="select" value={draft.labourer_id} onChange={(e) => setDraft({ ...draft, labourer_id: e.target.value })}>
            <option value="">All labourers</option>
            {labourers.map((l) => <option key={l.id} value={l.id}>{l.full_name} · {l.labour_code}</option>)}
          </select>
          <select className="select" value={draft.salary_type} onChange={(e) => setDraft({ ...draft, salary_type: e.target.value })}>
            <option value="">All salary types</option>
            <option value="daily">Daily Wage</option>
            <option value="monthly">Monthly Salary</option>
            <option value="other">Other</option>
          </select>
          <select className="select" value={draft.payment_status} onChange={(e) => setDraft({ ...draft, payment_status: e.target.value })}>
            <option value="">All payment statuses</option>
            {PAYMENT_STATUSES.map((s) => <option key={s}>{s}</option>)}
          </select>
          <SearchBox value={draft.search} onChange={(v) => setDraft({ ...draft, search: v })} placeholder="Search labourer, ID..." />
          <button className="btn btn-primary btn-sm" onClick={applyFilters}><Search size={13} /> Apply filters</button>
          <button className="btn btn-ghost btn-sm" onClick={resetFilters}><FilterX size={13} /> Reset filters</button>
        </div>
      </Card>

      <Modal open={customOpen} onClose={() => setCustomOpen(false)} title="Custom date range"
        subtitle="Inclusive of From and To dates. Any range spanning more than one month opens in Consolidated Report Mode."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setCustomOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={() => { if (applyCustomRange()) setCustomOpen(false) }}>Apply range</button>
        </>}>
        <div className="form-grid">
          <Field label="From date" required>
            <input type="date" className="input" value={draft.from_date}
              onChange={(e) => setDraft({ ...draft, from_date: e.target.value })} />
          </Field>
          <Field label="To date" required>
            <input type="date" className="input" value={draft.to_date}
              onChange={(e) => setDraft({ ...draft, to_date: e.target.value })} />
          </Field>
        </div>
      </Modal>

      <Modal open={monthOpen} onClose={() => setMonthOpen(false)} title="Select payroll month"
        subtitle="A single full month runs in Payroll Run Mode so you can pay, adjust and finalize."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setMonthOpen(false)}>Cancel</button>
          <button className="btn btn-primary" onClick={() => { selectMonth(month); setMonthOpen(false) }}>Apply month</button>
        </>}>
        <Field label="Payroll month" required hint="Fixed monthly salaries are paid once for this full month, never pro-rated.">
          <input type="month" className="input" value={month} onChange={(e) => setMonth(e.target.value)} />
        </Field>
      </Modal>

      <div className="pay-kpi-bar" aria-label="Payroll summary">
        <button type="button" className="btn btn-ghost btn-sm pay-kpi-more" aria-expanded={showMoreKpis}
          onClick={() => setShowMoreKpis((v) => !v)}>
          {showMoreKpis ? <ChevronDown size={14} /> : <ChevronRight size={14} />} More KPIs
        </button>
        <div className="pay-kpi-main">
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Gross Earnings</span>
            <strong className="pay-kpi-value">{inr(totals.gross_amount)}</strong>
            <small className="pay-kpi-sub">incl. OT &amp; additions · {totals.labourer_count} labourer{totals.labourer_count === 1 ? '' : 's'}</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Adv. Recovered</span>
            <strong className="pay-kpi-value">{inr(totals.advance_deduction)}</strong>
            <small className="pay-kpi-sub">Adv Given: {inr(totals.period_advance_total)}</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Net Payable</span>
            <strong className="pay-kpi-value">{inr(totals.net_payable)}</strong>
            <small className="pay-kpi-sub">After recoveries &amp; deductions</small>
          </div>
          <div className="pay-kpi-item">
            <span className="pay-kpi-label">Already Paid</span>
            <strong className="pay-kpi-value">{inr(totals.paid_amount)}</strong>
            <small className="pay-kpi-sub">Recorded salary payments</small>
          </div>
          <div className="pay-kpi-item pay-kpi-highlight">
            <span className="pay-kpi-label">Balance Payable</span>
            <strong className="pay-kpi-value">{inr(totals.remaining)}</strong>
            <small className="pay-kpi-sub">Still unpaid</small>
          </div>
        </div>
        {showMoreKpis && (
          <div className="pay-kpi-breakdown" aria-label="Payroll breakdown">
            <div className="pay-kpi-pill"><span>OT Pay</span><strong>{inr(totals.overtime_amount)}</strong></div>
            <div className="pay-kpi-pill"><span>Other Additions</span><strong>{inr(totals.other_additions)}</strong></div>
            <div className="pay-kpi-pill"><span>Other Deductions</span><strong>{inr(totals.other_deductions)}</strong></div>
            <div className={`pay-kpi-pill ${totals.unmarked_days > 0 ? 'is-warn' : ''}`}>
              <span><AlertTriangle size={12} /> Not Marked Days</span>
              <strong>{totals.unmarked_days}</strong>
            </div>
          </div>
        )}
      </div>

      {(warnings.length > 0 || totals.unmarked_days > 0) && (
        <div className="alert alert-warn" style={{ marginBottom: 16 }}>
          <AlertTriangle size={15} /> {warnings.join(' ') || `${totals.unmarked_days} day(s) are still Not Marked.`}
        </div>
      )}

      <Card className={`pay-sheet-card ${fullScreen ? 'is-fullscreen' : ''}`}>
        <div className="card-head pay-sheet-head">
          <div className="pay-sheet-title">
            <h3>Labour-Wise Salary · {periodText}</h3>
            <div className="pay-sheet-meta">
              <Badge tone={statusTone(status)}>{status}</Badge>
              {view === 'excel' && <span className="small muted">Sheet: {displayLines.length} of {lines.length} rows</span>}
            </div>
          </div>
          <div className="page-actions">
            <div className="reg-seg" role="group" aria-label="Payroll view mode">
              <button type="button" className={view === 'smart' ? 'active' : ''} onClick={() => setView('smart')}>
                <LayoutList size={14} /> Smart View
              </button>
              <button type="button" className={view === 'excel' ? 'active' : ''} onClick={() => setView('excel')}>
                <Table2 size={14} /> Excel Sheet Preview
              </button>
            </div>
            {view === 'excel' && (
              <button type="button" className="btn btn-ghost btn-sm" aria-pressed={fullScreen}
                onClick={() => setFullScreen((v) => !v)}>
                {fullScreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />} {fullScreen ? 'Exit Full-Screen' : 'Full-Screen Sheet'}
              </button>
            )}
            <button type="button" className="btn btn-ghost btn-sm"
              disabled={!runMode || !selectedLines.length || busy === 'bulk'}
              title={!runMode ? (runModeBlock || 'Switch to a single month to record payments or finalize') : (selectedLines.length ? `Bulk pay ${selectedLines.length} selected labourer(s)` : 'Select rows with balance payable to bulk pay')}
              onClick={openBulkPay}>
              <Banknote size={14} /> Bulk Pay Selected{selectedLines.length ? ` (${selectedLines.length})` : ''}
            </button>
            <button className="btn btn-ghost btn-sm" onClick={() => load(filters)} disabled={loading}>
              {loading ? <Spinner size={14} /> : <RefreshCw size={14} />} Recalculate
            </button>
            {isSingleMonth && isFinalized ? (
              <span title="Reopen this finalized month to edit payments or adjustments">
                <button className="btn btn-ghost btn-sm" disabled={busy === 'reopen'} onClick={() => setReopenConfirm(true)}>
                  <Lock size={14} /> Reopen Month
                </button>
              </span>
            ) : (
              <span title={runMode ? 'Lock finalized payroll totals for this month' : runModeBlock}>
                <button className="btn btn-primary btn-sm" disabled={!runMode || busy === 'finalize'}
                  onClick={() => setFinalizeConfirm(true)}>
                  <Lock size={14} /> Finalize / Lock Month
                </button>
              </span>
            )}
          </div>
        </div>

        {isFinalized && (
          <div className="alert alert-warn" role="status" style={{ margin: '0 16px 12px' }}>
            <Lock size={15} />
            <div>
              <strong>{monthLabel(singleMonth || month)} is finalized and locked.</strong>{' '}
              Attendance edits are blocked for this month so finalized totals cannot silently shift.
              Reopen the month to edit payments, adjustments or attendance.
            </div>
          </div>
        )}

        {view === 'excel' && (
          <div className="pay-sheet-controls">
            <SearchBox value={sheetSearch} onChange={setSheetSearch} placeholder="Search name / ID..." />
            <div className="pay-sheet-chips" aria-label="Quick filters">
              {PAY_SHEET_FILTERS.map((chip) => (
                <button type="button" key={chip.key}
                  className={`pay-sheet-chip ${sheetChipActive(chip.key) ? 'active' : ''}`}
                  aria-pressed={sheetChipActive(chip.key)}
                  onClick={() => toggleSheetChip(chip.key)}>
                  {chip.label}
                </button>
              ))}
            </div>
            {sheetActiveFilterCount > 0 && (
              <button type="button" className="btn-link pay-sheet-clear" onClick={clearSheetFilters}>
                <RotateCcw size={12} /> Clear {sheetActiveFilterCount}
              </button>
            )}
          </div>
        )}

        {view === 'excel' && selectedLines.length > 0 && (
          <div className="pay-x-selected-bar">
            <span>{selectedLines.length} selected · Total payout <strong>{inr2(selectedTotal)}</strong></span>
            <span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}>
              <button type="button" className="btn btn-primary btn-sm" disabled={!runMode || busy === 'bulk'} onClick={openBulkPay}>
                <Banknote size={14} /> Bulk Pay Selected
              </button>
              <button type="button" className="btn btn-ghost btn-sm" disabled={busy === 'bulk'} onClick={() => setSelectedKeys(new Set())}>
                Clear selection
              </button>
            </span>
          </div>
        )}

        {loading ? <Loading label="Loading payroll..." /> : loadError ? (
          <Empty icon={AlertTriangle} title="Could not load payroll" message={loadError}
            action={(
              <button className="btn btn-primary" onClick={() => load(filters)}>
                <RefreshCw size={15} /> Retry
              </button>
            )} />
        ) : view === 'excel' ? (
          <PayrollExcelSheet lines={displayLines} totals={sheetTotals} canRun={runMode}
            selectedKeys={selectedKeys} onSelectRow={toggleSelectRow} onSelectAll={selectAllRows}
            expanded={expandedRows} tabs={rowTabs}
            onToggleRow={toggleRow} onTab={setRowTab}
            onView={(line) => setDetail(line)}
            onAdjust={(line) => line.id && openAdjust(line)}
            onOvertime={(line) => setOtLine(line)}
            onPay={(line) => openPaySalary(line)}
            onPayslip={openPayslip} />
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Labourer</th>
                  <th>Type</th>
                  <th className="num">Present / Qty</th>
                  <th className="num">OT hrs</th>
                  <th className="num">Base</th>
                  <th className="num">OT pay</th>
                  <th className="num">Additions</th>
                  <th className="num">Gross</th>
                  <th className="num">Adv given</th>
                  <th className="num">Adv deducted</th>
                  <th className="num">Deductions</th>
                  <th className="num">Net</th>
                  <th className="num">Paid</th>
                  <th className="num">Balance</th>
                  <th>Payment</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {lines.map((line) => {
                  const remaining = lineRemaining(line)
                  const payStatus = linePaymentStatus(line)
                  return (
                    <tr key={line.labourer_id || line.id}>
                      <td>
                        <div className="avatar-row">
                          <PersonAvatar name={line.labourer_name} photoUrl={line.photo_url} />
                          <div className="cell-main">
                            <strong>{line.labourer_name}</strong>
                            <small className="mono">{line.labour_code} · {line.category}</small>
                          </div>
                        </div>
                      </td>
                      <td>
                        <Badge tone={line.salary_type === 'monthly' ? 'info' : line.salary_type === 'other' ? 'violet' : 'neutral'}>{salaryTypeLabel(line.salary_type)}</Badge>
                        <div className="small muted">
                          {line.salary_type === 'monthly'
                            ? inr(line.monthly_salary)
                            : line.salary_type === 'other'
                              ? ((line.quantity_totals || []).map((q) => `${q.quantity} ${q.unit}`).join(', ') || 'Qty × rate')
                              : `${inr(line.daily_wage)}/day`}
                        </div>
                      </td>
                      <td className="num">{line.salary_type === 'other' ? ((line.quantity_totals || []).map((q) => `${q.quantity} ${q.unit || ''}`.trim()).join(', ') || '—') : (line.present_days ?? line.payable_days)}</td>
                      <td className="num">{line.salary_type === 'other' ? '—' : (line.overtime_hours || 0)}</td>
                      <td className="num">{inr(line.base_earnings)}</td>
                      <td className="num">{line.salary_type === 'other' ? '—' : inr(line.overtime_amount)}</td>
                      <td className="num">{inr(line.other_additions || line.adjustment_amount)}</td>
                      <td className="num">{inr(line.gross_amount)}</td>
                      <td className="num">{inr(line.period_advance_total)}</td>
                      <td className="num">{inr(line.advance_deduction)}</td>
                      <td className="num">{inr(line.other_deductions)}</td>
                      <td className="num"><strong>{inr(line.net_payable)}</strong></td>
                      <td className="num">{inr(line.paid_amount)}</td>
                      <td className="num"><strong>{inr(remaining)}</strong></td>
                      <td><Badge tone={statusTone(payStatus)}>{payStatus}</Badge></td>
                      <td>
                        <div className="cell-actions">
                          <button className="icon-btn" title="Salary slip" onClick={() => setDetail(line)}><FileText size={15} /></button>
                          {line.salary_type !== 'other' && (line.overtime_details || []).length > 0 && (
                            <button className="icon-btn" title="Overtime details" onClick={() => setOtLine(line)}><CalendarRange size={15} /></button>
                          )}
                          {line.id && runMode && (
                            <button className="icon-btn" title="Adjust" onClick={() => openAdjust(line)}><Pencil size={15} /></button>
                          )}
                          <button className="btn btn-primary btn-sm"
                            title={!runMode ? (runModeBlock || 'Switch to a single month to record payments') : (lineCanPay(line) ? 'Pay Salary' : 'Open breakdown. Pay is disabled because net payable is Rs 0.')}
                            disabled={!line.id || !runMode}
                            onClick={() => openPaySalary(line)}>
                            <Banknote size={14} /> {lineCanPay(line) ? 'Pay Salary' : 'View / Adjust'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {lines.length === 0 && (
              <Empty icon={Wallet} title="No payroll records for these filters"
                message="No labourers match the selected period and filters. Change the date range or other filters and apply again." />
            )}
          </div>
        )}
      </Card>

      <Modal open={!!(detail || payslipLine)} onClose={() => { setDetail(null); setPayslipLine(null) }}
        title={(detail || payslipLine) ? `Salary Slip · ${(detail || payslipLine).labourer_name}` : 'Salary Slip'}
        subtitle={(detail || payslipLine) ? `${monthLabel(month)} · ${salaryTypeLabel((detail || payslipLine).salary_type)}` : ''}
        size="lg" className="salary-slip-modal"
        footer={<>
          <button className="btn btn-ghost" onClick={() => { setDetail(null); setPayslipLine(null) }}>Close</button>
          <button className="btn btn-primary" onClick={printSalarySlip}>
            <Printer size={15} /> Print Salary Slip
          </button>
          {(detail || payslipLine)?.id && runMode && (
            <button className="btn btn-ghost" onClick={() => { const line = detail || payslipLine; setDetail(null); setPayslipLine(null); openPaySalary(line) }}>
              <Banknote size={15} /> {lineCanPay(detail || payslipLine) ? 'Pay Salary' : 'View / Adjust'}
            </button>
          )}
        </>}>
        {(detail || payslipLine) && <SalarySlip line={detail || payslipLine} month={month} settlement={settlement} />}
      </Modal>

      <Modal open={!!editLine} onClose={() => setEditLine(null)} title={editLine ? `Adjust ${editLine.labourer_name}` : ''}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setEditLine(null)}>Cancel</button>
          <button className="btn btn-primary" onClick={saveLine} disabled={busy === 'line'}>{busy === 'line' ? <Spinner size={15} /> : 'Save line'}</button>
        </>}>
        <div className="form-grid">
          {editLine?.salary_type !== 'other' && (
            <Field label="Approved overtime hours" hint="Taken from attendance. Change hours and approval on Daily Attendance. Manual override is not used for payroll.">
              <input type="number" min="0" className="input" value={form.overtime_hours} readOnly />
            </Field>
          )}
          <Field label="Other additions (₹)" hint={`Authorized extras added to gross. Live net ${inr2(editLive.net)}`}>
            <input type="number" min="0" className="input" value={form.other_additions} onChange={(e) => setForm({ ...form, other_additions: e.target.value })} />
          </Field>
          <Field label="Addition notes" className="span-2">
            <input className="input" value={form.other_addition_notes} onChange={(e) => setForm({ ...form, other_addition_notes: e.target.value })} />
          </Field>
          <Field label="Adjusted this month (₹)" hint={`Previous advance ${inr(editLine?.previous_advance ?? editLine?.advance_outstanding)}. Cannot exceed outstanding or remaining net.`}>
            <input type="number" min="0" className="input" value={form.advance_deduction} onChange={(e) => setForm({ ...form, advance_deduction: e.target.value })} />
          </Field>
          <Field label="Other authorized deductions (₹)">
            <input type="number" min="0" className="input" value={form.other_deductions} onChange={(e) => setForm({ ...form, other_deductions: e.target.value })} />
          </Field>
          <Field label="Other deduction notes" className="span-2">
            <input className="input" value={form.other_deduction_notes} onChange={(e) => setForm({ ...form, other_deduction_notes: e.target.value })} />
          </Field>
          <Field label="Notes" className="span-2">
            <input className="input" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </Field>
        </div>
      </Modal>

      <Modal open={!!payLine} onClose={() => { if (confirm) { setConfirm(''); return } setPayLine(null) }}
        title={payLine ? `Pay Salary · ${payLine.labourer_name}` : ''}
        subtitle={payLine ? `${monthLabel(month)} · ${payLive.canPay ? `Payable ${inr2(payLive.remaining)}` : 'Payable Rs 0'}` : ''}
        size="lg"
        footer={<>
          <button className="btn btn-ghost" onClick={() => { if (confirm) { setConfirm(''); return } setPayLine(null) }}>Cancel</button>
          <button className="btn btn-ghost" disabled={busy === 'line' || payLive.previous <= 0 || !runMode} onClick={adjustAdvance}>
            {busy === 'line' ? <Spinner size={15} /> : 'Adjust Advance'}
          </button>
          {confirm === 'pay' ? (
            <button className="btn btn-primary" onClick={pay} disabled={busy === 'pay' || !payLive.canPay || !runMode}>
              {busy === 'pay' ? <Spinner size={15} /> : `Confirm ${inr2(payForm.amount)}`}
            </button>
          ) : (
            <button className="btn btn-primary" disabled={!payLive.canPay || !!busy || !runMode} onClick={async () => {
              const amount = money(payForm.amount)
              if (!(amount > 0)) { toast.error('Payment amount must be greater than zero'); return }
              if (amount - payLive.remaining > 0.009) {
                toast.error(`Payment cannot exceed remaining payable of ${inr2(payLive.remaining)}`); return
              }
              if (['Bank Transfer', 'UPI'].includes(payForm.method) && !(payForm.reference_number || '').trim()) {
                toast.error('Transaction / reference number is required for digital payments'); return
              }
              try {
                await savePayAdjustments()
                setConfirm('pay')
              } catch (e) { toast.error(e.message) }
            }}><Banknote size={15} /> Pay Salary</button>
          )}
        </>}>
        {payLine && (
          <div className="pay-layout">
            <div>
              <div className="kv-grid" style={{ marginBottom: 16 }}>
                <div className="kv"><span className="kv-label">Labourer</span><span className="kv-value">{payLine.labourer_name}</span></div>
                <div className="kv"><span className="kv-label">Labour ID</span><span className="kv-value mono">{payLine.labour_code}</span></div>
                <div className="kv"><span className="kv-label">Month</span><span className="kv-value">{monthLabel(month)}</span></div>
                <div className="kv"><span className="kv-label">Salary type</span><span className="kv-value">{salaryTypeLabel(payLine.salary_type)}</span></div>
                {payLine.salary_type === 'other' ? (
                  <div className="kv"><span className="kv-label">Qty × rate</span><span className="kv-value">{(payLine.quantity_totals || []).map((q) => `${q.quantity} ${q.unit || ''}`.trim()).join(', ') || '—'}</span></div>
                ) : (
                  <>
                    <div className="kv"><span className="kv-label">Present</span><span className="kv-value">{payLine.present_days ?? payLine.payable_days}</span></div>
                    <div className="kv"><span className="kv-label">OT hours</span><span className="kv-value">{payLine.overtime_hours || 0}</span></div>
                  </>
                )}
                <div className="kv"><span className="kv-label">Advance status</span><span className="kv-value">{payLive.adjustmentStatus || '—'}</span></div>
                <div className="kv"><span className="kv-label">Advances given this month</span><span className="kv-value money">{inr2(payLive.given)}</span></div>
              </div>
              {(payLine.warnings || []).length > 0 && (
                <div className="alert alert-warn" style={{ marginBottom: 14 }}>
                  <AlertTriangle size={15} /> {payLine.warnings.join(' ')}
                </div>
              )}
              {!payLive.canPay && (
                <div className="alert alert-warn" style={{ marginBottom: 14 }}>
                  <AlertTriangle size={15} /> Net payable is Rs 0. Remaining advance {inr2(payLive.remainingAdvance)} is carried forward. Pay Salary stays disabled until payable is greater than zero.
                </div>
              )}
              {confirm === 'pay' && (
                <div className="alert alert-info" style={{ marginBottom: 14 }}>
                  Confirm {money(payForm.amount) + 0.009 >= payLive.remaining ? 'full' : 'partial'} payment of {inr2(payForm.amount)} by {payForm.method} on {fmtDate(payForm.payment_date)}. Remaining after this payment: {inr2(Math.max(0, payLive.remaining - money(payForm.amount)))}.
                </div>
              )}
              <div className="form-grid">
                <Field
                  label={payLine.salary_type === 'other' ? 'Other additions (₹)' : 'Other earnings (₹)'}
                  hint={payLine.salary_type === 'other'
                    ? 'Authorized extras added to gross. Assignment quantity × rate is already in base earnings. Not overtime.'
                    : 'Overtime and authorized extras added to gross. Not an advance.'}
                >
                  <input type="number" min="0" className="input" value={form.other_additions}
                    onChange={(e) => setForm({ ...form, other_additions: e.target.value })} />
                </Field>
                <Field label="Other deductions (₹)" hint="Authorized deductions. Net cannot go negative.">
                  <input type="number" min="0" className="input" value={form.other_deductions}
                    onChange={(e) => setForm({ ...form, other_deductions: e.target.value })} />
                </Field>
                <Field label="Addition notes">
                  <input className="input" value={form.other_addition_notes || ''}
                    onChange={(e) => setForm({ ...form, other_addition_notes: e.target.value })} />
                </Field>
                <Field label="Deduction notes">
                  <input className="input" value={form.other_deduction_notes || ''}
                    onChange={(e) => setForm({ ...form, other_deduction_notes: e.target.value })} />
                </Field>
                {payLive.canPay && (
                  <>
                    <Field label="Amount to pay (₹)" required hint={`Defaults to remaining ${inr2(payLive.remaining)}. Partial payments are allowed.`}>
                      <input type="number" min="0" max={payLive.remaining} className="input" value={payForm.amount}
                        onChange={(e) => { setAmountTouched(true); setPayForm({ ...payForm, amount: e.target.value }); setConfirm('') }} />
                    </Field>
                    <Field label="Payment date" required>
                      <input type="date" className="input" value={payForm.payment_date}
                        onChange={(e) => setPayForm({ ...payForm, payment_date: e.target.value })} />
                    </Field>
                    <Field label="Payment method" required>
                      <select className="select" value={payForm.method}
                        onChange={(e) => setPayForm({ ...payForm, method: e.target.value })}>
                        {METHODS.map((m) => <option key={m}>{m}</option>)}
                      </select>
                    </Field>
                    <Field label="Transaction / reference number" hint="Required for Bank Transfer and UPI">
                      <input className="input" value={payForm.reference_number}
                        onChange={(e) => setPayForm({ ...payForm, reference_number: e.target.value })} />
                    </Field>
                    <Field label="Remarks" className="span-2">
                      <input className="input" value={payForm.notes}
                        onChange={(e) => setPayForm({ ...payForm, notes: e.target.value })} />
                    </Field>
                  </>
                )}
              </div>
               {payLine.salary_type === 'other' && ((payLine.selected_assignments || payLine.eligible_assignments || payLine.assignment_items || []).length > 0) && (
                 <div className="mt-16">
                   <p className="small muted" style={{ marginBottom: 8 }}>Unpaid assignment work</p>
                   <div className="table-wrap">
                     <table className="data">
                       <thead>
                         <tr>
                           <th>Date</th>
                           <th>Assignment</th>
                           <th className="num">Qty</th>
                           <th>Unit</th>
                           <th className="num">Rate</th>
                           <th className="num">Amount</th>
                           <th className="num">Paid</th>
                           <th className="num">Remaining</th>
                         </tr>
                       </thead>
                       <tbody>
                         {(payLine.selected_assignments || payLine.eligible_assignments || payLine.assignment_items || []).map((row) => (
                           <tr key={row.id || row.assignment_id}>
                             <td>{fmtDate(row.work_date)}</td>
                             <td>
                               <div className="cell-main">
                                 <strong>{row.assignment_code || row.order_number || 'Assignment'}</strong>
                                 <small>{row.project_description || row.order_number || ''}</small>
                               </div>
                             </td>
                             <td className="num">{row.quantity || 0}</td>
                             <td>{row.unit || '—'}</td>
                             <td className="num">{inr2(row.rate_per_unit)}</td>
                             <td className="num">{inr2(row.amount || row.line_amount)}</td>
                             <td className="num">{inr2(row.paid_amount)}</td>
                             <td className="num"><strong>{inr2(row.remaining)}</strong></td>
                           </tr>
                         ))}
                       </tbody>
                     </table>
                   </div>
                 </div>
               )}
               {(payLine.payments || []).length > 0 && (
                <div className="mt-16">
                  <p className="small muted" style={{ marginBottom: 8 }}>Payment history</p>
                  {payLine.payments.map((p) => (
                    <div key={p.id} className="flex-between" style={{ marginBottom: 6 }}>
                      <span>{fmtDate(p.payment_date)} · {p.method}{p.reference_number ? ` · ${p.reference_number}` : ''}</span>
                      <span className="small muted">{inr2(p.amount)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="pay-summary">
              <h4>Salary breakdown</h4>
              <div className="pay-row"><span>{payLine.salary_type === 'other' ? 'Assignment earnings' : payLine.salary_type === 'monthly' ? 'Monthly Salary' : 'Daily wage earnings'}</span><span>{inr2(payLive.base)}</span></div>
              {payLine.salary_type === 'other' ? (
                <div className="pay-row add"><span>Other additions</span><span>+ {inr2(payLive.additions)}</span></div>
              ) : (
                <div className="pay-row add"><span>Other Earnings</span><span>+ {inr2(payLive.otherEarnings)}</span></div>
              )}
              <div className="pay-row"><span>Gross Salary</span><span>{inr2(payLive.gross)}</span></div>
              <div className="pay-row"><span>Previous Advance</span><span>{inr2(payLive.previous)}</span></div>
              <div className="pay-row minus"><span>Adjusted This Month</span><span>− {inr2(payLive.deduction)}</span></div>
              <div className="pay-row"><span>Remaining Advance</span><span>{inr2(payLive.remainingAdvance)}</span></div>
              <div className="pay-row minus"><span>Other Deductions</span><span>− {inr2(payLive.deductions)}</span></div>
              <div className="pay-row total"><span>{payLive.net > 0 ? 'Net Payable' : 'Net Recoverable'}</span><span>{inr2(payLive.net > 0 ? payLive.net : payLive.netRecoverable)}</span></div>
              <div className="pay-row"><span>Already paid</span><span>{inr2(payLive.paid)}</span></div>
              <div className="pay-row total"><span>Balance payable</span><span>{inr2(payLive.remaining)}</span></div>
              {payLive.adjustmentStatus ? (
                <p className="small muted" style={{ marginTop: 10 }}>
                  Status: {payLive.adjustmentStatus}. Advances given are not extra gross. Excess advance never makes net negative.
                </p>
              ) : (
                <p className="small muted" style={{ marginTop: 10 }}>
                  Advances given are not extra gross. Excess advance never makes net negative.
                </p>
              )}
            </div>
          </div>
        )}
      </Modal>

      <Modal open={finalizeConfirm} onClose={() => setFinalizeConfirm(false)} size="sm"
        title={`Finalize ${monthLabel(singleMonth || month)}?`}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setFinalizeConfirm(false)}>Cancel</button>
          <button className="btn btn-primary" disabled={busy === 'finalize'} onClick={finalizeMonth}>
            {busy === 'finalize' ? <Spinner size={15} /> : 'Finalize / Lock Month'}
          </button>
        </>}>
        <p className="confirm-text">
          Finalizing locks attendance and payroll for {monthLabel(singleMonth || month)}.
          Unmarked days are not paid. You can reopen the month later if corrections are needed.
        </p>
      </Modal>

      <Modal open={reopenConfirm} onClose={() => setReopenConfirm(false)} size="sm"
        title={`Reopen ${monthLabel(singleMonth || month)}?`}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setReopenConfirm(false)}>Cancel</button>
          <button className="btn btn-primary" disabled={busy === 'reopen'} onClick={reopenMonth}>
            {busy === 'reopen' ? <Spinner size={15} /> : 'Reopen Month'}
          </button>
        </>}>
        <p className="confirm-text">
          Reopening returns the month to draft and reverses salary advance recoveries recorded at finalization.
          Recorded salary payments stay intact.
        </p>
      </Modal>

      <Modal open={bulkOpen} onClose={closeBulk} size="lg"
        title={`Bulk Pay Selected · ${monthLabel(singleMonth || month)}`}
        subtitle={`${selectedLines.length} labourer${selectedLines.length === 1 ? '' : 's'} · full balance payable per row`}
        footer={<>
          <button className="btn btn-ghost" disabled={busy === 'bulk'} onClick={closeBulk}>Cancel</button>
          {bulkConfirm ? (
            <button className="btn btn-primary" disabled={busy === 'bulk' || !runMode} onClick={bulkPay}>
              {busy === 'bulk' ? <Spinner size={15} /> : `Confirm ${inr2(selectedTotal)} payout`}
            </button>
          ) : (
            <button className="btn btn-primary" disabled={busy === 'bulk' || !runMode || !selectedLines.length}
              onClick={() => {
                if (!bulkForm.payment_date) { toast.error('Payment date is required'); return }
                if (['Bank Transfer', 'UPI'].includes(bulkMethod) && !(bulkForm.reference_number || '').trim()) {
                  toast.error('Transaction / reference number is required for digital payments'); return
                }
                setBulkErrors([])
                setBulkConfirm(true)
              }}>
              <Banknote size={15} /> Review payout
            </button>
          )}
        </>}>
        <div className="bulk-pay-summary">
          <div><span>Selected labourers</span><strong>{selectedLines.length}</strong></div>
          <div><span>Total payout</span><strong>{inr2(selectedTotal)}</strong></div>
          <div><span>Payment mode</span><strong>{bulkMethod}</strong></div>
        </div>
        {bulkErrors.length > 0 && (
          <div className="alert alert-danger" style={{ marginBottom: 14 }}>
            <AlertTriangle size={15} />
            <div>
              <strong>{bulkErrors.length} payment(s) could not be recorded.</strong>
              <ul style={{ margin: '6px 0 0 16px' }}>
                {bulkErrors.slice(0, 8).map((err) => <li key={err}>{err}</li>)}
              </ul>
              {bulkErrors.length > 8 && <span className="small">and {bulkErrors.length - 8} more…</span>}
            </div>
          </div>
        )}
        {bulkConfirm && (
          <div className="alert alert-info" style={{ marginBottom: 14 }}>
            <AlertTriangle size={15} />
            <div>
              Confirm full salary payout of <strong>{inr2(selectedTotal)}</strong> to {selectedLines.length} labourer{selectedLines.length === 1 ? '' : 's'} by {bulkMethod} on {fmtDate(bulkForm.payment_date)}.
              Submit stays disabled while saving and each row carries an idempotency key to prevent duplicate payments.
            </div>
          </div>
        )}
        <div className="form-grid">
          <Field label="Payment date" required>
            <input type="date" className="input" value={bulkForm.payment_date} disabled={busy === 'bulk'}
              onChange={(e) => { setBulkForm({ ...bulkForm, payment_date: e.target.value }); setBulkConfirm(false) }} />
          </Field>
          <Field label="Payment mode" required>
            <select className="select" value={bulkForm.method} disabled={busy === 'bulk'}
              onChange={(e) => { setBulkForm({ ...bulkForm, method: e.target.value }); setBulkConfirm(false) }}>
              <option value="Cash">Cash</option>
              <option value="UPI">UPI</option>
              <option value="Bank">Bank</option>
            </select>
          </Field>
          <Field label="Transaction / reference number" hint="Required for Bank and UPI">
            <input className="input" value={bulkForm.reference_number} disabled={busy === 'bulk'}
              onChange={(e) => { setBulkForm({ ...bulkForm, reference_number: e.target.value }); setBulkConfirm(false) }} />
          </Field>
          <Field label="Reference / note" className="span-2" hint="Optional shared note recorded on every payment">
            <input className="input" value={bulkForm.notes} disabled={busy === 'bulk'}
              onChange={(e) => { setBulkForm({ ...bulkForm, notes: e.target.value }); setBulkConfirm(false) }} />
          </Field>
        </div>
        <div className="bulk-pay-list" style={{ marginTop: 14 }}>
          <table className="data compact">
            <thead>
              <tr>
                <th>ID</th>
                <th>Labourer</th>
                <th>Type</th>
                <th className="num">Net Payable</th>
                <th className="num">Already Paid</th>
                <th className="num">Balance Payable</th>
              </tr>
            </thead>
            <tbody>
              {selectedLines.map((line) => (
                <tr key={line.id}>
                  <td className="mono">{line.labour_code}</td>
                  <td>{line.labourer_name}</td>
                  <td>{line.salary_type === 'other' ? 'Qty × rate' : salaryTypeLabel(line.salary_type)}</td>
                  <td className="num">{inr2(line.net_payable)}</td>
                  <td className="num">{inr2(line.paid_amount)}</td>
                  <td className="num"><strong>{inr2(lineRemaining(line))}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted" style={{ marginTop: 10 }}>
          Each selected row is paid its full remaining balance. No payment can exceed Balance Payable; to record a partial amount or an advance, use the row&apos;s individual Pay Salary dialog.
        </p>
      </Modal>

      <Modal open={!!otLine} onClose={() => setOtLine(null)} title={otLine ? `Overtime · ${otLine.labourer_name}` : ''} size="lg"
        footer={<button className="btn btn-ghost" onClick={() => setOtLine(null)}>Close</button>}>
        {otLine && (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Status</th>
                  <th className="num">Hours</th>
                  <th className="num">OT hours</th>
                  <th className="num">Rate</th>
                  <th className="num">OT pay</th>
                  <th>Approval</th>
                </tr>
              </thead>
              <tbody>
                {(otLine.overtime_details || []).map((d) => (
                  <tr key={d.work_date}>
                    <td>{fmtDate(d.work_date)}</td>
                    <td>{d.status}</td>
                    <td className="num">{d.hours_worked || 0}</td>
                    <td className="num">{d.overtime_hours || 0}</td>
                    <td className="num">{inr(d.overtime_rate || 50)}</td>
                    <td className="num">{inr(d.overtime_amount)}</td>
                    <td>
                      <Badge tone={d.overtime_approved ? 'success' : (d.hours_incomplete ? 'warn' : 'neutral')}>
                        {d.overtime_approved ? 'Approved' : (d.hours_incomplete ? 'Hours missing' : 'Not approved')}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(otLine.overtime_details || []).length === 0 && (
              <Empty icon={CalendarRange} title="No overtime this month" message="Enter hours above 8 on Daily Attendance and approve overtime to include it in payroll." />
            )}
          </div>
        )}
      </Modal>
    </>
  )
}
