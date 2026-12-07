import { Zap } from 'lucide-react'
import { inr2, fmtDate, salaryTypeLabel } from '../utils'
import { useSettings } from '../settings'

const money = (v) => Math.round((Number(v) || 0) * 100) / 100

const qty = (v) => {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (Number.isNaN(n)) return String(v)
  return String(Math.round(n * 100) / 100)
}

const text = (v) => {
  if (v === null || v === undefined) return '—'
  const s = String(v).trim()
  return s ? s : '—'
}

const daysInMonth = (value) => {
  if (!value) return 0
  const [year, mo] = String(value).split('-').map(Number)
  if (!year || !mo) return 0
  return new Date(year, mo, 0).getDate()
}

const monthLabel = (value) => {
  if (!value) return '—'
  const [year, mo] = String(value).split('-')
  const d = new Date(Number(year), Number(mo) - 1, 1)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleString('en-IN', { month: 'long', year: 'numeric' })
}

const slipNumber = (line, month) => {
  if (line?.id) return `SS-${String(month || '').replace('-', '')}-${String(line.id).padStart(4, '0')}`
  if (line?.labour_code && month) return `SS-${String(month).replace('-', '')}-${line.labour_code}`
  return '—'
}

const leavePolicyLabel = (policy) => {
  if (policy === 'pro_rata') return 'Pro-rata of monthly salary'
  if (policy === 'fixed') return 'Fixed monthly salary'
  return '—'
}

export default function SalarySlip({ line, month, settlement }) {
  const { settings, companyName } = useSettings() || {}
  if (!line) return null

  const calendarDays = daysInMonth(month)
  const other = line.salary_type === 'other'
  const daily = line.salary_type !== 'monthly' && !other
  const present = other ? 0 : (line.present_days ?? line.payable_days ?? 0)
  const absent = other ? 0 : (line.absent_days ?? 0)
  const unmarked = other ? 0 : (line.unmarked_days ?? 0)
  const payableDays = other ? 0 : (line.payable_days ?? present)
  const otHours = other ? 0 : money(line.overtime_hours)
  const otAmount = other ? 0 : money(line.overtime_amount)
  const additions = money(line.other_additions ?? line.adjustment_amount)
  const additionNotes = line.other_addition_notes || line.adjustment_reason || ''
  const base = money(line.base_earnings)
  const gross = money(line.gross_amount ?? (base + otAmount + additions))
  const given = money(line.period_advance_total)
  const deducted = money(line.advance_deduction ?? line.adjusted_this_month)
  const previous = money(line.previous_advance ?? line.advance_outstanding ?? line.opening_advance)
  const closing = money(line.remaining_advance ?? line.closing_advance ?? Math.max(0, previous - deducted))
  const otherDed = money(line.other_deductions)
  const otherDedNotes = line.other_deduction_notes || ''
  const totalDeductions = money(deducted + otherDed)
  const net = money(line.net_payable ?? Math.max(0, gross - totalDeductions))
  const paid = money(line.paid_amount)
  const remaining = money(Math.max(0, net - paid))
  const adjustmentStatus = line.adjustment_status || (previous <= 0 && deducted <= 0 && closing <= 0 ? '' : (closing <= 0 ? 'Fully Adjusted' : (deducted > 0 ? 'Partially Adjusted' : 'Pending')))
  const payStatus = net <= 0
    ? (adjustmentStatus || 'Paid')
    : (line.payment_status || (paid + 0.009 >= net ? 'Paid' : (paid > 0 ? 'Partially Paid' : 'Unpaid')))
  const advances = line.period_advances || []
  const recoveries = (line.recoveries || line.period_recoveries || []).filter((r) => !r.reversed_at)
  const payments = line.payments || []
  const otDays = other ? [] : (line.overtime_details || []).filter((d) => d.overtime_approved && (d.overtime_hours || 0) > 0)
  const workItems = line.selected_assignments || line.assignment_items || line.eligible_assignments || []
  const company = settings || {}
  const contact = [company.company_phone, company.company_email].filter(Boolean).join(' · ')
  const preparedBy = settlement?.finalized_by || settlement?.reviewed_by || settlement?.created_by || ''

  let basis = '—'
  if (other) {
    const qtyText = (line.quantity_totals || []).map((q) => `${qty(q.quantity)} ${q.unit}`).join(', ')
    basis = qtyText ? `Assignment quantity × rate (${qtyText})` : 'Assignment quantity × rate'
  } else if (daily) {
    basis = `Daily wage ${inr2(line.daily_wage)} × ${qty(payableDays)} payable day${Number(payableDays) === 1 ? '' : 's'}`
  } else if ((line.leave_policy || 'fixed') === 'pro_rata' && calendarDays) {
    basis = `Monthly salary ${inr2(line.monthly_salary)} × ${qty(payableDays)} / ${calendarDays} calendar days`
  } else {
    basis = `Fixed monthly salary ${inr2(line.monthly_salary)}`
  }

  return (
    <article className="salary-slip" id="salary-slip-print">
      <header className="slip-head">
        <div className="slip-brand">
          <div className="brand-mark slip-logo"><Zap size={20} /></div>
          <div>
            <strong>{text(companyName || company.company_name)}</strong>
            {company.company_address ? <p>{company.company_address}</p> : null}
            {contact ? <p>{contact}</p> : null}
            {company.gst_number ? <p>GST {company.gst_number}</p> : null}
          </div>
        </div>
        <div className="slip-title">
          <h2>SALARY SLIP</h2>
          <p>{monthLabel(month)}</p>
          <p className="mono">Slip no. {slipNumber(line, month)}</p>
        </div>
      </header>

      <section className="slip-section">
        <h3>Labourer details</h3>
        <div className="slip-meta">
          <div><span>Labourer name</span><strong>{text(line.labourer_name)}</strong></div>
          <div><span>Labour ID</span><strong className="mono">{text(line.labour_code)}</strong></div>
          <div><span>Category</span><strong>{text(line.category)}</strong></div>
          <div><span>Salary type</span><strong>{salaryTypeLabel(line.salary_type)}</strong></div>
          <div><span>Salary period</span><strong>{monthLabel(month)}</strong></div>
          <div>
            <span>{other ? 'Pay basis' : daily ? 'Daily wage rate' : 'Monthly salary'}</span>
            <strong>{other ? 'Quantity × rate' : daily ? inr2(line.daily_wage) : inr2(line.monthly_salary)}</strong>
          </div>
        </div>
      </section>

      <section className="slip-section">
        <h3>{other ? 'Assignment work' : 'Attendance summary'}</h3>
        {other ? (
          workItems.length === 0 ? (
            <p className="slip-note">No unpaid assignment earnings in this period.</p>
          ) : (
            <table className="slip-table slip-table-sm">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Assignment</th>
                  <th className="num">Qty</th>
                  <th>Unit</th>
                  <th className="num">Rate</th>
                  <th className="num">Amount</th>
                  <th className="num">Remaining</th>
                </tr>
              </thead>
              <tbody>
                {workItems.map((row) => (
                  <tr key={row.id || row.assignment_id}>
                    <td>{fmtDate(row.work_date)}</td>
                    <td>{text(row.assignment_code || row.order_number || row.project_description)}</td>
                    <td className="num">{qty(row.quantity)}</td>
                    <td>{text(row.unit)}</td>
                    <td className="num">{inr2(row.rate_per_unit)}</td>
                    <td className="num">{inr2(row.amount || row.line_amount)}</td>
                    <td className="num">{inr2(row.remaining)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        ) : (
          <table className="slip-table">
            <tbody>
              <tr><td>Total days in month</td><td className="num">{calendarDays || '—'}</td></tr>
              <tr><td>Present days</td><td className="num">{qty(present)}</td></tr>
              <tr><td>Absent days</td><td className="num">{qty(absent)}</td></tr>
              <tr>
                <td>
                  Not marked days
                  <small>Neither Present nor Absent. Not counted as payable attendance.</small>
                </td>
                <td className="num">{qty(unmarked)}</td>
              </tr>
              <tr><td>Payable days used for salary</td><td className="num">{qty(payableDays)}</td></tr>
              <tr><td>Approved overtime hours</td><td className="num">{qty(otHours)}</td></tr>
              <tr><td>Approved overtime amount</td><td className="num">{inr2(otAmount)}</td></tr>
            </tbody>
          </table>
        )}
        <p className="slip-note">Base earnings: {basis} = {inr2(base)}{!daily && !other && line.leave_policy ? ` (${leavePolicyLabel(line.leave_policy)})` : ''}.</p>
        {!other && otDays.length > 0 && (
          <table className="slip-table slip-table-sm">
            <thead>
              <tr>
                <th>Overtime date</th>
                <th className="num">Hours worked</th>
                <th className="num">OT hours</th>
                <th className="num">OT pay</th>
              </tr>
            </thead>
            <tbody>
              {otDays.map((d) => (
                <tr key={d.work_date}>
                  <td>{fmtDate(d.work_date)}</td>
                  <td className="num">{qty(d.hours_worked)}</td>
                  <td className="num">{qty(d.overtime_hours)}</td>
                  <td className="num">{inr2(d.overtime_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="slip-section">
        <h3>Earnings</h3>
        <table className="slip-table">
          <thead>
            <tr><th>Description</th><th className="num">Amount (₹)</th></tr>
          </thead>
          <tbody>
            <tr>
              <td>
                {other ? 'Assignment earnings' : daily ? 'Daily wage earnings' : 'Base salary'}
                <small>{basis}</small>
              </td>
              <td className="num">{inr2(base)}</td>
            </tr>
            {!other && (
            <tr>
              <td>
                Approved overtime pay
                <small>{qty(otHours)} hour{otHours === 1 ? '' : 's'}{line.overtime_rate ? ` at ${inr2(line.overtime_rate)} / hour` : ''}</small>
              </td>
              <td className="num">{inr2(otAmount)}</td>
            </tr>
            )}
            <tr>
              <td>
                Other additions
                {additionNotes ? <small>{additionNotes}</small> : <small>Authorized extras added to gross. Not an advance.</small>}
              </td>
              <td className="num">{inr2(additions)}</td>
            </tr>
            <tr className="slip-total">
              <td>Gross earnings</td>
              <td className="num">{inr2(gross)}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section className="slip-section">
        <h3>Advances &amp; deductions</h3>
        <table className="slip-table">
          <tbody>
            <tr><td>Previous Advance</td><td className="num">{inr2(previous)}</td></tr>
            <tr>
              <td>
                Advances given during the month
                <small>Money paid to the labourer. Not a salary expense and not extra gross.</small>
              </td>
              <td className="num">{inr2(given)}</td>
            </tr>
            <tr>
              <td>
                Adjusted This Month
                <small>Only recorded recoveries are deducted from salary. Deduction cannot make net negative.</small>
              </td>
              <td className="num">{inr2(deducted)}</td>
            </tr>
            <tr><td>Remaining Advance</td><td className="num">{inr2(closing)}</td></tr>
            <tr>
              <td>
                Other deductions
                {otherDedNotes ? <small>{otherDedNotes}</small> : null}
              </td>
              <td className="num">{inr2(otherDed)}</td>
            </tr>
            <tr className="slip-total">
              <td>Total deductions</td>
              <td className="num">{inr2(totalDeductions)}</td>
            </tr>
          </tbody>
        </table>
        {advances.length > 0 && (
          <table className="slip-table slip-table-sm">
            <thead>
              <tr>
                <th>Advance ref.</th>
                <th>Date</th>
                <th>Method</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {advances.map((a) => (
                <tr key={a.id || a.advance_code}>
                  <td className="mono">{text(a.advance_code)}</td>
                  <td>{fmtDate(a.advance_date)}</td>
                  <td>{text(a.payment_method)}</td>
                  <td className="num">{inr2(a.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {recoveries.length > 0 && (
          <table className="slip-table slip-table-sm">
            <thead>
              <tr>
                <th>Recovery against</th>
                <th>Payroll month</th>
                <th className="num">Amount recovered</th>
              </tr>
            </thead>
            <tbody>
              {recoveries.map((r) => (
                <tr key={r.id || `${r.advance_code}-${r.amount}`}>
                  <td className="mono">{text(r.advance_code)}</td>
                  <td>{text(r.settlement_month || month)}</td>
                  <td className="num">{inr2(r.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="slip-note">Remaining advance = Previous {inr2(previous)} − Adjusted {inr2(deducted)} = {inr2(closing)}{adjustmentStatus ? ` (${adjustmentStatus})` : ''}.</p>
      </section>

      <section className="slip-section slip-net">
        <h3>Net salary payable</h3>
        <table className="slip-table">
          <tbody>
            <tr><td>Gross earnings</td><td className="num">{inr2(gross)}</td></tr>
            <tr><td>Total deductions</td><td className="num">− {inr2(totalDeductions)}</td></tr>
            <tr className="slip-net-row">
              <td>{net > 0 ? 'Net Payable' : 'Net Recoverable'}</td>
              <td className="num">{inr2(net > 0 ? net : closing)}</td>
            </tr>
            <tr><td>Amount already paid</td><td className="num">{inr2(paid)}</td></tr>
            <tr className="slip-balance-row">
              <td>Remaining balance payable</td>
              <td className="num">{inr2(remaining)}</td>
            </tr>
            <tr>
              <td>Payment status</td>
              <td className="num">{payStatus}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section className="slip-section">
        <h3>Payment details</h3>
        {payments.length === 0 ? (
          <p className="slip-note">No salary payment has been recorded for this labourer in {monthLabel(month)}.</p>
        ) : (
          <table className="slip-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Method</th>
                <th>Reference</th>
                <th>Notes</th>
                <th className="num">Amount (₹)</th>
              </tr>
            </thead>
            <tbody>
              {payments.map((p) => (
                <tr key={p.id}>
                  <td>{fmtDate(p.payment_date)}</td>
                  <td>{text(p.method)}</td>
                  <td className="wrap">{text(p.reference_number)}</td>
                  <td className="wrap">{text(p.notes)}</td>
                  <td className="num">{inr2(p.amount)}</td>
                </tr>
              ))}
              <tr className="slip-total">
                <td colSpan={4}>Total amount paid</td>
                <td className="num">{inr2(paid)}</td>
              </tr>
            </tbody>
          </table>
        )}
      </section>

      {(line.notes || (line.warnings || []).length > 0) && (
        <section className="slip-section">
          <h3>Notes</h3>
          {line.notes ? <p className="slip-note wrap">{line.notes}</p> : null}
          {(line.warnings || []).map((w) => <p key={w} className="slip-note wrap">{w}</p>)}
        </section>
      )}

      <footer className="slip-signs">
        <div>
          <span>Prepared by / authorized signature</span>
          <em>{preparedBy || ' '}</em>
        </div>
        <div>
          <span>Labourer&apos;s signature</span>
          <em> </em>
        </div>
      </footer>
    </article>
  )
}
