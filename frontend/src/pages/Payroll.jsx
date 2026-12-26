import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Wallet, IndianRupee, CalendarRange, CheckCircle2, RefreshCw,
  FileSpreadsheet, FileText, Pencil, Banknote, FilterX, Search, AlertTriangle, Printer,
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

export default function Payroll() {
  const [params, setParams] = useSearchParams()
  const toast = useToast()
  const initialMonth = params.get('month') || currentMonth()
  const initialBounds = monthBounds(initialMonth)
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
    from_date: params.get('from_date') || initialBounds.from_date,
    to_date: params.get('to_date') || initialBounds.to_date,
  })
  const [filters, setFilters] = useState(draft)
  const payKey = useRef('')

  const filterParams = (extra = {}) => {
    const next = { month, ...extra }
    if (extra.from_date) next.from_date = extra.from_date
    if (extra.to_date) next.to_date = extra.to_date
    if (extra.labourer_id) next.labourer_id = extra.labourer_id
    if (extra.salary_type) next.salary_type = extra.salary_type
    if (extra.payment_status) next.payment_status = extra.payment_status
    if (extra.search) next.search = extra.search
    return next
  }

  const loadSeq = useRef(0)

  const load = async (m = month, range = filters) => {
    const bounds = monthBounds(m)
    const fromDate = range.from_date || bounds.from_date
    const toDate = range.to_date || bounds.to_date
    const seq = loadSeq.current + 1
    loadSeq.current = seq
    setLoading(true)
    setLoadError('')
    try {
      const row = await api.post('/payroll/settlements', { month: m })
      const qs = new URLSearchParams({ from_date: fromDate, to_date: toDate, month: m })
      const data = await api.get(`/payroll/preview?${qs}`)
      if (loadSeq.current !== seq) return
      setSettlement(row)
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

  useEffect(() => { load(month, filters) }, [month, filters.from_date, filters.to_date]) // eslint-disable-line react-hooks/exhaustive-deps

  const changeMonth = (value) => {
    const bounds = monthBounds(value)
    const nextFilters = { ...filters, ...bounds }
    setMonth(value)
    setDraft((prev) => ({ ...prev, ...bounds }))
    setFilters(nextFilters)
    setParams(filterParams({ ...nextFilters, month: value }))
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
    setDraft(next)
    setFilters(next)
    setParams(filterParams({ ...next, month }))
  }

  const resetFilters = () => {
    const bounds = monthBounds(month)
    const blank = { labourer_id: '', salary_type: '', payment_status: '', search: '', ...bounds }
    setDraft(blank)
    setFilters(blank)
    setParams({ month, from_date: bounds.from_date, to_date: bounds.to_date })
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

  const totals = useMemo(() => {
    const sum = (key) => lines.reduce((s, l) => s + (Number(l[key]) || 0), 0)
    const remaining = lines.reduce((s, l) => s + Math.max(0, (l.net_payable || 0) - (l.paid_amount || 0)), 0)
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

  const status = settlement?.status || preview?.status || 'open'
  const canEdit = !!settlement
  const labourers = preview?.labourers || []
  const warnings = preview?.warnings || []
  const payLive = useMemo(() => livePay(payLine, form), [payLine, form])
  const editLive = useMemo(() => livePay(editLine, form), [editLine, form])
  useEffect(() => {
    if (!payLine || amountTouched) return
    setPayForm((prev) => ({ ...prev, amount: payLive.remaining }))
  }, [payLine, payLive.remaining, amountTouched])

  const saveLine = async () => {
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
      load(month, filters)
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
      load(month, filters)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const download = async (format) => {
    setBusy(format)
    try {
      if (format === 'excel') {
        await downloadPayrollExport({
          from_date: filters.from_date,
          to_date: filters.to_date,
          month,
          labourer_id: filters.labourer_id,
          salary_type: filters.salary_type,
          payment_status: filters.payment_status,
          search: filters.search,
        })
      } else {
        if (!settlement?.id) { toast.error('Prepare payroll first'); return }
        await downloadPayrollStatement(settlement.id, format)
      }
      toast.success(`${format === 'excel' ? 'Excel' : 'PDF'} downloaded`)
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }

  const paymentStatusOf = (line) => {
    const net = money(line.net_payable)
    const paid = money(line.paid_amount)
    const previous = money(line.previous_advance ?? line.advance_outstanding)
    const deducted = money(line.advance_deduction ?? line.adjusted_this_month)
    const remainingAdvance = money(line.remaining_advance ?? Math.max(0, previous - deducted))
    if (net <= 0) return line.adjustment_status || adjustmentStatusOf(previous, deducted, remainingAdvance) || 'Paid'
    return line.payment_status || (paid > 0
      ? (paid + 0.009 >= net ? 'Paid' : 'Partially Paid')
      : 'Unpaid')
  }

  const lineCanPay = (line) => money(Math.max(0, (line.net_payable || 0) - (line.paid_amount || 0))) > 0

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
    if (!canEdit || !payLine?.id) return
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
      load(month, filters)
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
          <button className="btn btn-ghost" onClick={() => load(month, filters)}><RefreshCw size={15} /> Refresh</button>
          <button className="btn btn-ghost" disabled={busy === 'excel'} onClick={() => download('excel')}>
            <FileSpreadsheet size={15} /> Export to Excel
          </button>
          <button className="btn btn-ghost" disabled={!settlement || busy === 'pdf'} onClick={() => download('pdf')}>
            <FileText size={15} /> PDF
          </button>
        </div>
      </div>

      <Card>
        <div className="toolbar">
          <label className="filter-date">
            <span>Payroll month</span>
            <input type="month" className="input" value={month} onChange={(e) => changeMonth(e.target.value)} />
          </label>
          <label className="filter-date">
            <span>From date</span>
            <input type="date" className="input" value={draft.from_date}
              onChange={(e) => setDraft({ ...draft, from_date: e.target.value })} />
          </label>
          <label className="filter-date">
            <span>To date</span>
            <input type="date" className="input" value={draft.to_date}
              onChange={(e) => setDraft({ ...draft, to_date: e.target.value })} />
          </label>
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
        <p className="field-hint" style={{ padding: '0 16px 10px' }}>Salary period is inclusive of From and To dates. Pay and finalize still use the selected payroll month.</p>
      </Card>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Total Gross Earnings</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totals.gross_amount)}</div>
          <div className="stat-foot"><span className="stat-sub">{totals.labourer_count} labourer{totals.labourer_count === 1 ? '' : 's'}</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Total Overtime Pay</span><span className="stat-icon"><CalendarRange size={17} /></span></div>
          <div className="stat-value">{inr(totals.overtime_amount)}</div>
          <div className="stat-foot"><span className="stat-sub">Approved overtime only</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Total Advances Given</span><span className="stat-icon"><Wallet size={17} /></span></div>
          <div className="stat-value">{inr(totals.period_advance_total)}</div>
          <div className="stat-foot"><span className="stat-sub">This month, not a salary expense</span></div>
        </div>
        <div className="stat-card stat-warn">
          <div className="stat-top"><span className="stat-label">Total Advance Deducted</span><span className="stat-icon"><Wallet size={17} /></span></div>
          <div className="stat-value">{inr(totals.advance_deduction)}</div>
          <div className="stat-foot"><span className="stat-sub">Recovered from salary</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Total Other Additions</span></div>
          <div className="stat-value">{inr(totals.other_additions)}</div>
          <div className="stat-foot"><span className="stat-sub">Authorized extras to gross</span></div>
        </div>
        <div className="stat-card stat-danger">
          <div className="stat-top"><span className="stat-label">Total Other Deductions</span></div>
          <div className="stat-value">{inr(totals.other_deductions)}</div>
          <div className="stat-foot"><span className="stat-sub">Authorized deductions from net</span></div>
        </div>
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Total Net Payable</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{inr(totals.net_payable)}</div>
          <div className="stat-foot"><span className="stat-sub">After recoveries and deductions</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Total Amount Paid</span><span className="stat-icon"><Banknote size={17} /></span></div>
          <div className="stat-value">{inr(totals.paid_amount)}</div>
          <div className="stat-foot"><span className="stat-sub">Recorded salary payments</span></div>
        </div>
        <div className="stat-card stat-warn">
          <div className="stat-top"><span className="stat-label">Outstanding Payable</span></div>
          <div className="stat-value">{inr(totals.remaining)}</div>
          <div className="stat-foot"><span className="stat-sub">Balance still unpaid</span></div>
        </div>
      </div>

      {(warnings.length > 0 || totals.unmarked_days > 0) && (
        <div className="alert alert-warn" style={{ marginBottom: 16 }}>
          <AlertTriangle size={15} /> {warnings.join(' ') || `${totals.unmarked_days} day(s) are still Not Marked.`}
        </div>
      )}

      <Card>
        <div className="card-head">
          <h3>Labour-Wise Salary · {periodText}</h3>
          <div className="page-actions">
            <Badge tone={statusTone(status)}>{status}</Badge>
            <button className="btn btn-ghost btn-sm" onClick={() => load(month, filters)} disabled={loading}>
              {loading ? <Spinner size={14} /> : <RefreshCw size={14} />} Recalculate
            </button>
          </div>
        </div>
        {loading ? <Loading label="Loading payroll..." /> : loadError ? (
          <Empty icon={AlertTriangle} title="Could not load payroll" message={loadError}
            action={(
              <button className="btn btn-primary" onClick={() => load(month, filters)}>
                <RefreshCw size={15} /> Retry
              </button>
            )} />
        ) : (
          <>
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
                  const remaining = Math.max(0, (line.net_payable || 0) - (line.paid_amount || 0))
                  const payStatus = paymentStatusOf(line)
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
                          {line.id && (
                            <button className="icon-btn" title="Adjust" onClick={() => {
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
                            }}><Pencil size={15} /></button>
                          )}
                          <button className="btn btn-primary btn-sm" title={lineCanPay(line) ? 'Pay Salary' : 'Open breakdown. Pay is disabled because net payable is Rs 0.'}
                            disabled={!line.id}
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
          </>
        )}
      </Card>

      <Modal open={!!detail} onClose={() => setDetail(null)}
        title={detail ? `Salary Slip · ${detail.labourer_name}` : 'Salary Slip'}
        subtitle={detail ? `${monthLabel(month)} · ${salaryTypeLabel(detail.salary_type)}` : ''}
        size="lg" className="salary-slip-modal"
        footer={<>
          <button className="btn btn-ghost" onClick={() => setDetail(null)}>Close</button>
          <button className="btn btn-primary" onClick={printSalarySlip}>
            <Printer size={15} /> Print Salary Slip
          </button>
          {detail?.id && (
            <button className="btn btn-ghost" onClick={() => { setDetail(null); openPaySalary(detail) }}>
              <Banknote size={15} /> {lineCanPay(detail) ? 'Pay Salary' : 'View / Adjust'}
            </button>
          )}
        </>}>
        {detail && <SalarySlip line={detail} month={month} settlement={settlement} />}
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
          <button className="btn btn-ghost" disabled={busy === 'line' || payLive.previous <= 0} onClick={adjustAdvance}>
            {busy === 'line' ? <Spinner size={15} /> : 'Adjust Advance'}
          </button>
          {confirm === 'pay' ? (
            <button className="btn btn-primary" onClick={pay} disabled={busy === 'pay' || !payLive.canPay}>
              {busy === 'pay' ? <Spinner size={15} /> : `Confirm ${inr2(payForm.amount)}`}
            </button>
          ) : (
            <button className="btn btn-primary" disabled={!payLive.canPay || !!busy} onClick={async () => {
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
