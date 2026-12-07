from calendar import monthrange
from datetime import date

from models import (
    Assignment, LabourAdvance, WageHistory, assignment_labourers, db,
    SalaryAssignmentItem, SalarySettlementLine,
)
import attendance as attendance_mod


SALARY_TYPES = ("daily", "monthly", "other")
LEAVE_POLICIES = ("fixed", "pro_rata")
SETTLEMENT_STATUSES = ("draft", "reviewed", "finalized")
LINE_STATUSES = ("draft", "reviewed", "finalized", "partial", "paid")
ADVANCE_METHODS = ("Cash", "Bank Transfer", "UPI", "Other")
PAYMENT_METHODS = ("Cash", "Bank Transfer", "UPI", "Other")
PAYMENT_STATUSES = ("Unpaid", "Partially Paid", "Paid")
ADVANCE_STATUSES = ("open", "partial", "recovered", "reversed")
RECOVERY_POLICIES = ("none", "cap_net", "full")
RECOVERY_POLICY_DEFAULT = "none"
STANDARD_DAY_HOURS = 8.0
DEFAULT_OT_HOURLY = 50.0


def money(value):
    return round(float(value or 0), 2)


def parse_month(value):
    if not value:
        raise ValueError("Month is required")
    text = str(value)[:7]
    try:
        year, month = [int(part) for part in text.split("-")]
        if month < 1 or month > 12:
            raise ValueError
        return year, month, text
    except ValueError as exc:
        raise ValueError("Invalid month. Use YYYY-MM.") from exc


def month_bounds(year, month):
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])
    return start, end


def iter_month_spans(start, end):
    if not start or not end:
        raise ValueError("From date and to date are required")
    if end < start:
        raise ValueError("To date cannot be earlier than from date")
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        month_start, month_end = month_bounds(year, month)
        overlap_start = max(start, month_start)
        overlap_end = min(end, month_end)
        full = overlap_start == month_start and overlap_end == month_end
        yield year, month, f"{year:04d}-{month:02d}", overlap_start, overlap_end, full
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1


def calendar_days(year, month):
    return monthrange(year, month)[1]


def actor_name():
    from flask import g
    user = getattr(g, "user", None)
    return user.username if user else "admin"


def salary_type_label(value):
    text = (value or "daily").strip().lower()
    return {"monthly": "Monthly Salary", "other": "Other"}.get(text, "Daily Wage")


def other_line_amount(quantity=0, rate=0, stored=None):
    stored_amount = money(stored)
    if stored_amount > 0:
        return stored_amount
    return money(max(0.0, float(quantity or 0)) * max(0.0, float(rate or 0)))


def other_work_items(labourer_id, start=None, end=None, include_prior_unpaid=True, exclude_settlement_id=None):
    stmt = (
        db.select(
            Assignment,
            assignment_labourers.c.quantity,
            assignment_labourers.c.unit,
            assignment_labourers.c.rate_per_unit,
            assignment_labourers.c.line_amount,
            assignment_labourers.c.paid_amount,
            assignment_labourers.c.remarks,
        )
        .join(assignment_labourers, assignment_labourers.c.assignment_id == Assignment.id)
        .where(assignment_labourers.c.labourer_id == labourer_id)
        .where(Assignment.status != "Cancelled")
        .order_by(Assignment.work_date.asc(), Assignment.id.asc())
    )
    credit = {}
    if exclude_settlement_id:
        credited = db.session.execute(
            db.select(SalaryAssignmentItem.assignment_id, SalaryAssignmentItem.paid_amount)
            .join(SalarySettlementLine, SalarySettlementLine.id == SalaryAssignmentItem.settlement_line_id)
            .where(SalaryAssignmentItem.labourer_id == labourer_id)
            .where(SalarySettlementLine.settlement_id == exclude_settlement_id)
        ).all()
        for aid, paid_in_settlement in credited:
            if not aid:
                continue
            credit[int(aid)] = money((credit.get(int(aid)) or 0) + paid_in_settlement)
    items = []
    for assignment, quantity, unit, rate, line_amount, paid_amount, remarks in db.session.execute(stmt):
        work_date = assignment.work_date
        amount = other_line_amount(quantity, rate, line_amount)
        paid = money(max(0.0, money(paid_amount) - money(credit.get(assignment.id))))
        remaining = money(max(0.0, amount - paid))
        in_period = bool(work_date and start and end and start <= work_date <= end)
        prior_unpaid = bool(include_prior_unpaid and remaining > 0 and work_date and start and work_date < start)
        if start or end:
            if not in_period and not prior_unpaid:
                continue
        if paid <= 0:
            status = "Unpaid"
        elif remaining <= 0:
            status = "Paid"
        else:
            status = "Partially Paid"
        items.append({
            "assignment_id": assignment.id,
            "assignment_code": assignment.assignment_code,
            "work_date": work_date.isoformat() if work_date else None,
            "order_id": assignment.order_id,
            "order_number": assignment.order.order_number if assignment.order else "",
            "project_description": assignment.project_description or "",
            "site_location": assignment.site_location or "",
            "division_name": assignment.division.name if assignment.division else "",
            "site_label": "",
            "status": assignment.status,
            "quantity": money(quantity),
            "unit": (unit or "").strip(),
            "rate_per_unit": money(rate),
            "amount": amount,
            "paid_amount": paid,
            "remaining": remaining,
            "payment_status": status,
            "remarks": remarks or "",
            "in_period": in_period,
            "prior_unpaid": prior_unpaid,
        })
    return items


def quantity_totals(items):
    totals = {}
    for item in items or []:
        unit = (item.get("unit") or "unit").strip() or "unit"
        totals[unit] = money((totals.get(unit) or 0) + (item.get("quantity") or 0))
    return [{"unit": unit, "quantity": qty} for unit, qty in totals.items()]


def quantity_totals_label(items):
    rows = items or []
    if rows and "assignment_id" in (rows[0] or {}):
        rows = quantity_totals(rows)
    parts = []
    for row in rows:
        qty = row.get("quantity")
        unit = (row.get("unit") or "").strip()
        if qty in (None, ""):
            continue
        parts.append(f"{qty} {unit}".strip())
    return ", ".join(parts)


def selected_other_items(items, assignment_ids=None):
    unpaid = [row for row in (items or []) if money(row.get("remaining")) > 0]
    if assignment_ids is None:
        return unpaid
    wanted = {int(x) for x in assignment_ids if str(x).strip()}
    return [row for row in unpaid if int(row.get("assignment_id") or 0) in wanted]


def current_rates(labourer):
    return {
        "salary_type": labourer.salary_type or "daily",
        "daily_wage": money(labourer.daily_wage),
        "monthly_salary": money(labourer.monthly_salary),
        "leave_policy": labourer.leave_policy or "fixed",
        "overtime_rate": money(labourer.overtime_rate),
    }


def rates_equal(left, right):
    return (
        (left.get("salary_type") or "daily") == (right.get("salary_type") or "daily")
        and money(left.get("daily_wage")) == money(right.get("daily_wage"))
        and money(left.get("monthly_salary")) == money(right.get("monthly_salary"))
        and (left.get("leave_policy") or "fixed") == (right.get("leave_policy") or "fixed")
        and money(left.get("overtime_rate")) == money(right.get("overtime_rate"))
    )


def record_wage_history(labourer, effective_from=None, notes="", created_by="admin"):
    rates = current_rates(labourer)
    latest = (
        WageHistory.query
        .filter_by(labourer_id=labourer.id)
        .order_by(WageHistory.effective_from.desc(), WageHistory.id.desc())
        .first()
    )
    if latest and rates_equal(latest.to_dict(), rates):
        return latest
    row = WageHistory(
        labourer_id=labourer.id,
        salary_type=rates["salary_type"],
        daily_wage=rates["daily_wage"],
        monthly_salary=rates["monthly_salary"],
        leave_policy=rates["leave_policy"],
        overtime_rate=rates["overtime_rate"],
        effective_from=effective_from or labourer.joining_date or date.today(),
        notes=notes or "",
        created_by=created_by,
    )
    db.session.add(row)
    return row


def rates_on(labourer, as_of):
    history = [
        row for row in labourer.wage_history
        if row.effective_from and row.effective_from <= as_of
    ]
    history.sort(key=lambda row: (row.effective_from, row.id))
    if history:
        latest = history[-1]
        return {
            "salary_type": latest.salary_type or "daily",
            "daily_wage": money(latest.daily_wage),
            "monthly_salary": money(latest.monthly_salary),
            "leave_policy": latest.leave_policy or "fixed",
            "overtime_rate": money(latest.overtime_rate),
        }
    return current_rates(labourer)


def payable_days_for(labourer, start, end):
    payable, attendance_days, totals = attendance_mod.payable_days_for(labourer, start, end)
    assignments = []
    for assignment in labourer.assignments:
        if not assignment.work_date or assignment.work_date < start or assignment.work_date > end:
            continue
        if assignment.status == "Cancelled":
            continue
        assignments.append({
            "id": assignment.id,
            "assignment_code": assignment.assignment_code,
            "work_date": assignment.work_date.isoformat(),
            "project_description": assignment.project_description or "",
            "site_location": assignment.site_location or "",
            "status": assignment.status,
            "present": attendance_mod.present_on(labourer.id, assignment.work_date),
        })
    assignments.sort(key=lambda row: row["work_date"] or "")
    return payable, assignments, totals, attendance_days


def recovery_policy_value(value=None):
    if value in (None, ""):
        from flask import has_app_context
        if has_app_context():
            from models import Setting
            row = Setting.query.filter_by(key="advance_recovery_policy").first()
            value = row.value if row else RECOVERY_POLICY_DEFAULT
        else:
            value = RECOVERY_POLICY_DEFAULT
    policy = str(value or RECOVERY_POLICY_DEFAULT).strip().lower()
    return policy if policy in RECOVERY_POLICIES else RECOVERY_POLICY_DEFAULT


def available_for_recovery(gross, other_deductions=0):
    return money(max(0.0, money(gross) - money(other_deductions)))


def default_advance_deduction(outstanding, gross, other_deductions, policy=None):
    outstanding = money(outstanding)
    available = available_for_recovery(gross, other_deductions)
    policy = recovery_policy_value(policy)
    if policy == "none" or outstanding <= 0:
        return 0.0
    if policy == "full":
        return outstanding
    return money(min(outstanding, available))


def suggested_pay_deduction(outstanding, gross, other_deductions=0):
    outstanding = money(outstanding)
    if outstanding <= 0:
        return 0.0
    return money(min(outstanding, available_for_recovery(gross, other_deductions)))


def advance_adjustment_status(previous, deducted, remaining):
    previous = money(previous)
    deducted = money(deducted)
    remaining = money(remaining)
    if previous <= 0 and deducted <= 0 and remaining <= 0:
        return ""
    if remaining <= 0:
        return "Fully Adjusted"
    if deducted > 0:
        return "Partially Adjusted"
    return "Pending"


def outstanding_advances(labourer_id, exclude_settlement_id=None):
    rows = LabourAdvance.query.filter_by(labourer_id=labourer_id).order_by(
        LabourAdvance.advance_date, LabourAdvance.id
    ).all()
    result = []
    total = 0.0
    for row in rows:
        if row.status == "reversed" or row.reversed_at:
            continue
        recovered = 0.0
        for recovery in row.recoveries:
            if getattr(recovery, "reversed_at", None):
                continue
            if exclude_settlement_id and recovery.line and recovery.line.settlement_id == exclude_settlement_id:
                continue
            recovered += recovery.amount or 0
        outstanding = money(max(0.0, (row.amount or 0) - recovered))
        if outstanding <= 0:
            continue
        total += outstanding
        result.append({
            "id": row.id,
            "advance_code": row.advance_code or f"ADV-{row.id:04d}",
            "advance_date": row.advance_date.isoformat() if row.advance_date else None,
            "amount": money(row.amount),
            "outstanding": outstanding,
            "payment_method": row.payment_method or "Cash",
            "notes": row.notes or "",
        })
    return money(total), result


def advances_in_period(labourer_id, start, end):
    rows = LabourAdvance.query.filter(
        LabourAdvance.labourer_id == labourer_id,
        LabourAdvance.advance_date >= start,
        LabourAdvance.advance_date <= end,
    ).order_by(LabourAdvance.advance_date, LabourAdvance.id).all()
    items = []
    total = 0.0
    for row in rows:
        if row.status == "reversed" or row.reversed_at:
            continue
        amount = money(row.amount)
        total += amount
        items.append({
            "id": row.id,
            "advance_code": row.advance_code or f"ADV-{row.id:04d}",
            "advance_date": row.advance_date.isoformat() if row.advance_date else None,
            "amount": amount,
            "payment_method": row.payment_method or "Cash",
            "reference_number": row.reference_number or "",
            "notes": row.notes or "",
        })
    return money(total), items


def recoveries_in_period(labourer_id, month_key, exclude_settlement_id=None):
    from models import AdvanceRecovery, SalarySettlementLine
    rows = (
        AdvanceRecovery.query
        .join(SalarySettlementLine, AdvanceRecovery.settlement_line_id == SalarySettlementLine.id)
        .filter(
            SalarySettlementLine.labourer_id == labourer_id,
            AdvanceRecovery.reversed_at.is_(None),
        )
        .all()
    )
    items = []
    total = 0.0
    for row in rows:
        line = row.line
        settlement = line.settlement if line else None
        if not settlement or settlement.month != month_key:
            continue
        if exclude_settlement_id and settlement.id == exclude_settlement_id:
            continue
        amount = money(row.amount)
        total += amount
        items.append({
            "id": row.id,
            "advance_id": row.advance_id,
            "advance_code": row.advance.advance_code if row.advance else "",
            "amount": amount,
            "settlement_month": settlement.month,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })
    return money(total), items


def opening_advance_balance(labourer_id, start, exclude_settlement_id=None):
    rows = LabourAdvance.query.filter_by(labourer_id=labourer_id).order_by(
        LabourAdvance.advance_date, LabourAdvance.id
    ).all()
    opening = 0.0
    for row in rows:
        if row.status == "reversed" or row.reversed_at:
            continue
        given = money(row.amount) if row.advance_date and row.advance_date < start else 0.0
        recovered = 0.0
        for recovery in row.recoveries:
            if getattr(recovery, "reversed_at", None):
                continue
            line = recovery.line
            if exclude_settlement_id and line and line.settlement_id == exclude_settlement_id:
                continue
            settlement = line.settlement if line else None
            if settlement and settlement.month:
                try:
                    year, month, _ = parse_month(settlement.month)
                    month_start, _ = month_bounds(year, month)
                    if month_start >= start:
                        continue
                except ValueError:
                    continue
            recovered += recovery.amount or 0
        opening += given - recovered
    return money(max(0.0, opening))


def overtime_hourly_rate(rates):
    configured = money(rates.get("overtime_rate"))
    if configured <= 0:
        return DEFAULT_OT_HOURLY
    if configured > 200:
        return money(configured / STANDARD_DAY_HOURS)
    return configured


def normalize_overtime(overtime_days=0, overtime_hours=0):
    hours = max(0.0, float(overtime_hours or 0))
    days = max(0.0, float(overtime_days or 0))
    if hours <= 0 and days > 0:
        hours = days * STANDARD_DAY_HOURS
    elif days <= 0 and hours > 0:
        days = hours / STANDARD_DAY_HOURS
    return money(days), money(hours)


def compute_gross(rates, payable_days, year, month, overtime_days=0, adjustment_amount=0, overtime_hours=0, period_start=None, period_end=None):
    warnings = []
    salary_type = rates.get("salary_type") or "daily"
    overtime_days, overtime_hours = normalize_overtime(overtime_days, overtime_hours)
    adjustment_amount = money(max(0.0, float(adjustment_amount or 0)))
    hourly = overtime_hourly_rate(rates)
    overtime_amount = money(overtime_hours * hourly)
    working_days = payable_days
    base_earnings = 0.0

    if salary_type == "monthly":
        monthly = money(rates.get("monthly_salary"))
        policy = rates.get("leave_policy") or "fixed"
        days_in_month = calendar_days(year, month)
        month_start, month_end = month_bounds(year, month)
        span_start = period_start or month_start
        span_end = period_end or month_end
        overlap_days = max(0, (span_end - span_start).days + 1)
        if monthly <= 0:
            warnings.append("Monthly salary is missing. Set the agreed monthly salary before finalizing.")
        if policy == "pro_rata" and days_in_month:
            base_earnings = money(monthly * (payable_days / days_in_month))
        elif days_in_month and overlap_days < days_in_month:
            base_earnings = money(monthly * (overlap_days / days_in_month))
        else:
            base_earnings = monthly
            if payable_days <= 0:
                warnings.append("No payable days recorded this month. Fixed monthly salary is still applied.")
    elif salary_type == "other":
        overtime_amount = 0.0
        overtime_hours = 0.0
        overtime_days = 0.0
        assignment_earnings = money(rates.get("assignment_earnings") or 0)
        if assignment_earnings <= 0 and money(adjustment_amount) == 0:
            warnings.append("No unpaid assignment earnings found for this period.")
            base_earnings = 0.0
        else:
            base_earnings = assignment_earnings
    else:
        daily = money(rates.get("daily_wage"))
        if daily <= 0:
            warnings.append("Daily wage is missing. Set the applicable daily wage before finalizing.")
        if payable_days <= 0 and money(adjustment_amount) == 0:
            warnings.append("No payable-day records found. Daily wage is not calculated without attendance or an authorized adjustment.")
            base_earnings = 0.0
            overtime_amount = 0.0
            overtime_hours = 0.0
            overtime_days = 0.0
        else:
            base_earnings = money(daily * payable_days)
            if payable_days <= 0:
                warnings.append("Daily wage uses the authorized adjustment because no payable days were recorded.")

    gross = money(base_earnings + overtime_amount + adjustment_amount)
    if adjustment_amount and "Authorized other additions applied to gross pay." not in warnings:
        warnings.append("Authorized other additions applied to gross pay.")
    return {
        "salary_type": salary_type,
        "daily_wage": money(rates.get("daily_wage")),
        "monthly_salary": money(rates.get("monthly_salary")),
        "leave_policy": rates.get("leave_policy") or "fixed",
        "overtime_rate": hourly,
        "configured_overtime_rate": money(rates.get("overtime_rate")),
        "payable_days": payable_days,
        "working_days": working_days,
        "overtime_days": overtime_days,
        "overtime_hours": overtime_hours,
        "overtime_amount": overtime_amount,
        "adjustment_amount": adjustment_amount,
        "other_additions": adjustment_amount,
        "base_earnings": base_earnings,
        "gross_amount": gross,
        "warnings": warnings,
    }


def compute_net(gross, advance_outstanding, requested_deduction, other_deductions=0, policy=None):
    outstanding = money(advance_outstanding)
    gross_amount = money(gross)
    other = money(max(0.0, float(other_deductions or 0)))
    if other > gross_amount:
        other = gross_amount
    available = available_for_recovery(gross_amount, other)
    if requested_deduction in (None, ""):
        requested = default_advance_deduction(outstanding, gross_amount, other, policy)
    else:
        requested = money(requested_deduction)
    deduction = money(min(max(0.0, requested), outstanding, available))
    remainder = money(max(0.0, outstanding - deduction))
    net = money(max(0.0, gross_amount - deduction - other))
    recoverable = remainder
    warnings = []
    if money(other_deductions) > gross_amount:
        warnings.append("Other deductions were capped so net salary is not negative.")
    if requested > outstanding:
        warnings.append("Advance deduction capped at outstanding advance.")
    if requested > available and outstanding:
        warnings.append("Salary payable is insufficient for the intended advance recovery. Deduction was reduced so net salary is not negative.")
    if remainder > 0 and net <= 0:
        warnings.append("Advance exceeds this month's salary. Net payable is Rs 0 and the remaining advance is carried forward.")
    return {
        "advance_outstanding": outstanding,
        "previous_advance": outstanding,
        "advance_deduction": deduction,
        "adjusted_this_month": deduction,
        "advance_remainder": remainder,
        "remaining_advance": remainder,
        "other_deductions": other,
        "net_payable": net,
        "net_recoverable": recoverable,
        "warnings": warnings,
    }


def preview_labourer(labourer, year, month, overrides=None, exclude_settlement_id=None, period_start=None, period_end=None, include_prior_unpaid=True):
    overrides = overrides or {}
    month_start, month_end = month_bounds(year, month)
    start = period_start or month_start
    end = period_end or month_end
    as_of = end
    rates = rates_on(labourer, as_of)
    if overrides.get("salary_type"):
        rates["salary_type"] = overrides["salary_type"]
    if "daily_wage" in overrides and overrides["daily_wage"] not in (None, ""):
        rates["daily_wage"] = money(overrides["daily_wage"])
    if "monthly_salary" in overrides and overrides["monthly_salary"] not in (None, ""):
        rates["monthly_salary"] = money(overrides["monthly_salary"])
    if overrides.get("leave_policy"):
        rates["leave_policy"] = overrides["leave_policy"]
    if "overtime_rate" in overrides and overrides["overtime_rate"] not in (None, ""):
        rates["overtime_rate"] = money(overrides["overtime_rate"])

    work_items = []
    eligible_items = []
    selected_items = []
    assignments = []
    attendance_totals = {}
    attendance_days = []
    ot_info = {}
    payable_days = 0
    overtime_hours = 0
    overtime_days = 0
    if rates["salary_type"] == "other":
        work_items = other_work_items(
            labourer.id, start, end, include_prior_unpaid=include_prior_unpaid, exclude_settlement_id=exclude_settlement_id
        )
        eligible_items = [row for row in work_items if money(row.get("remaining")) > 0]
        selected_ids = overrides.get("assignment_ids")
        selected_items = selected_other_items(eligible_items, selected_ids)
        rates["assignment_earnings"] = money(sum((row.get("remaining") or 0) for row in selected_items))
    else:
        payable_days, assignments, attendance_totals, attendance_days = payable_days_for(labourer, start, end)
        if "payable_days" in overrides and overrides["payable_days"] not in (None, ""):
            payable_days = float(overrides["payable_days"])
        ot_info = attendance_mod.overtime_details_for(labourer, start, end)
        overtime_hours = ot_info.get("approved_overtime_hours") or 0
        if "overtime_hours" in overrides and overrides["overtime_hours"] not in (None, ""):
            overtime_hours = float(overrides["overtime_hours"] or 0)
        overtime_days = float(overrides.get("overtime_days") or 0)
        if overtime_days <= 0 and overtime_hours:
            overtime_days = overtime_hours / STANDARD_DAY_HOURS
    if "other_additions" in overrides and overrides.get("other_additions") not in (None, ""):
        adjustment_amount = money(max(0.0, float(overrides.get("other_additions") or 0)))
    else:
        adjustment_amount = money(max(0.0, float(overrides.get("adjustment_amount") or 0)))
    other_deductions = money(max(0.0, float(overrides.get("other_deductions") or 0)))
    gross_info = compute_gross(
        rates, payable_days, year, month,
        overtime_days=overtime_days, adjustment_amount=adjustment_amount, overtime_hours=overtime_hours,
        period_start=start, period_end=end,
    )
    outstanding, advances = outstanding_advances(labourer.id, exclude_settlement_id)
    period_total, period_advances = advances_in_period(labourer.id, start, end)
    month_key = f"{year:04d}-{month:02d}"
    recovered_total, recovered_items = recoveries_in_period(labourer.id, month_key, exclude_settlement_id)
    opening = opening_advance_balance(labourer.id, start, exclude_settlement_id)
    requested = overrides.get("advance_deduction")
    policy = overrides.get("recovery_policy")
    net_info = compute_net(gross_info["gross_amount"], outstanding, requested, other_deductions, policy)
    deduction = net_info["advance_deduction"]
    recovery_for_close = recovered_total if not exclude_settlement_id else deduction
    closing = money(max(0.0, opening + period_total - recovery_for_close))
    previous_advance = outstanding
    remaining_advance = net_info["remaining_advance"]
    adjustment_status = advance_adjustment_status(previous_advance, deduction, remaining_advance)
    warnings = list(dict.fromkeys(gross_info["warnings"] + net_info["warnings"]))
    if rates["salary_type"] != "other":
        if attendance_totals.get("unmarked_days"):
            warnings.append(
                f"{attendance_totals['unmarked_days']} day(s) are Not Marked. Unmarked days are not treated as Present or Absent."
            )
        if attendance_totals.get("hours_incomplete"):
            warnings.append(
                f"{attendance_totals['hours_incomplete']} Present day(s) have no working hours recorded."
            )
        if ot_info.get("overtime_pending"):
            warnings.append(
                f"{ot_info['overtime_pending']} day(s) have overtime that is not approved and will not be paid."
            )
        if rates["salary_type"] == "daily" and payable_days <= 0 and not adjustment_amount:
            warnings = list(dict.fromkeys(warnings))
        if gross_info["overtime_hours"] > 0 and money(rates.get("overtime_rate")) <= 0:
            warnings.append("Overtime uses the default rate of Rs 50 per hour.")
    return {
        "labourer_id": labourer.id,
        "labourer_name": labourer.full_name,
        "labour_code": labourer.labour_code,
        "category": labourer.category,
        "photo_url": f"/api/labourers/{labourer.id}/photo" if labourer.photo else "",
        "active": bool(labourer.active),
        **gross_info,
        **{k: v for k, v in net_info.items() if k != "warnings"},
        "other_deduction_notes": overrides.get("other_deduction_notes") or "",
        "adjustment_reason": overrides.get("other_addition_notes") or overrides.get("adjustment_reason") or "",
        "other_addition_notes": overrides.get("other_addition_notes") or overrides.get("adjustment_reason") or "",
        "other_additions": gross_info.get("other_additions") or gross_info.get("adjustment_amount") or 0,
        "notes": overrides.get("notes") or "",
        "advances": advances,
        "period_advances": period_advances,
        "period_advance_total": period_total,
        "opening_advance": opening,
        "closing_advance": closing,
        "previous_advance": previous_advance,
        "adjusted_this_month": deduction,
        "remaining_advance": remaining_advance,
        "net_recoverable": remaining_advance,
        "adjustment_status": adjustment_status,
        "suggested_advance_deduction": suggested_pay_deduction(
            previous_advance, gross_info["gross_amount"], other_deductions
        ),
        "period_recoveries": recovered_items,
        "period_recovered_total": recovered_total,
        "recovery_policy": recovery_policy_value(policy),
        "assignments": assignments,
        "work_items": work_items,
        "eligible_assignments": eligible_items,
        "selected_assignments": selected_items,
        "assignment_earnings": money(sum((row.get("remaining") or 0) for row in selected_items)),
        "quantity_totals": quantity_totals(selected_items),
        "attendance_days": [] if rates["salary_type"] == "other" else attendance_days,
        "overtime_details": [] if rates["salary_type"] == "other" else (ot_info.get("days") or []),
        "hours_worked": 0 if rates["salary_type"] == "other" else attendance_totals.get("hours_worked", 0),
        "pending_overtime_hours": 0 if rates["salary_type"] == "other" else (ot_info.get("pending_overtime_hours") or 0),
        "hours_incomplete": 0 if rates["salary_type"] == "other" else attendance_totals.get("hours_incomplete", 0),
        "overtime_pending": 0 if rates["salary_type"] == "other" else (ot_info.get("overtime_pending") or 0),
        "present_days": 0 if rates["salary_type"] == "other" else attendance_totals.get("present_days", payable_days),
        "absent_days": 0 if rates["salary_type"] == "other" else attendance_totals.get("absent_days", 0),
        "unmarked_days": 0 if rates["salary_type"] == "other" else attendance_totals.get("unmarked_days", 0),
        "paid_amount": money(overrides.get("paid_amount") or 0),
        "remaining": money(max(0.0, net_info["net_payable"] - money(overrides.get("paid_amount") or 0))),
        "payment_status": display_payment_status(money(overrides.get("paid_amount") or 0), net_info["net_payable"]),
        "warnings": warnings,
    }


def apply_advance_recoveries(line, labourer_id, deduction, created_by="admin"):
    from models import AdvanceRecovery
    remaining = money(deduction)
    if remaining <= 0:
        return 0.0
    outstanding, advances = outstanding_advances(labourer_id, exclude_settlement_id=line.settlement_id)
    remaining = min(remaining, outstanding)
    applied = 0.0
    for item in advances:
        if remaining <= 0:
            break
        take = money(min(remaining, item["outstanding"]))
        if take <= 0:
            continue
        db.session.add(AdvanceRecovery(
            advance_id=item["id"],
            settlement_line_id=line.id,
            amount=take,
            created_by=created_by,
        ))
        remaining = money(remaining - take)
        applied = money(applied + take)
        leftover = money(item["outstanding"] - take)
        advance = db.session.get(LabourAdvance, item["id"])
        if advance and advance.status != "reversed":
            advance.status = "recovered" if leftover <= 0 else "partial"
    db.session.flush()
    return applied


def refresh_advance_status(labourer_id):
    rows = LabourAdvance.query.filter_by(labourer_id=labourer_id).all()
    for row in rows:
        if row.status == "reversed" or row.reversed_at:
            row.status = "reversed"
            continue
        outstanding = row.outstanding_amount()
        if outstanding <= 0:
            row.status = "recovered"
        elif outstanding < money(row.amount):
            row.status = "partial"
        else:
            row.status = "open"


def advance_summary(rows):
    given = money(sum((row.amount or 0) for row in rows if not (row.status == "reversed" or row.reversed_at)))
    recovered = money(sum(row.recovered_amount() for row in rows if not (row.status == "reversed" or row.reversed_at)))
    outstanding = money(sum(row.outstanding_amount() for row in rows))
    return {
        "total_given": given,
        "total_recovered": recovered,
        "total_outstanding": outstanding,
        "count": len(rows),
    }


def display_payment_status(paid, net):
    paid = money(paid)
    net = money(net)
    if net <= 0:
        return "Paid"
    if paid <= 0:
        return "Unpaid"
    if paid + 0.009 >= net:
        return "Paid"
    return "Partially Paid"


def enrich_line_display(item):
    item = dict(item or {})
    overtime_amount = money(item.get("overtime_amount"))
    adjustment = money(item.get("other_additions") if item.get("other_additions") not in (None, "") else item.get("adjustment_amount"))
    gross = money(item.get("gross_amount"))
    base = money(item.get("base_earnings"))
    if base <= 0:
        base = money(max(0.0, gross - overtime_amount - adjustment))
    item["base_earnings"] = base
    item["adjustment_amount"] = adjustment
    item["other_additions"] = adjustment
    item["other_addition_notes"] = item.get("other_addition_notes") or item.get("adjustment_reason") or ""
    hours = money(item.get("overtime_hours"))
    days = money(item.get("overtime_days"))
    if hours <= 0 and days > 0:
        hours = money(days * STANDARD_DAY_HOURS)
    item["overtime_hours"] = hours
    opening = money(item.get("opening_advance"))
    given = money(item.get("period_advance_total"))
    deducted = money(item.get("advance_deduction"))
    previous = money(item.get("previous_advance") if item.get("previous_advance") not in (None, "") else item.get("advance_outstanding"))
    remaining_advance = money(item.get("remaining_advance") if item.get("remaining_advance") not in (None, "") else max(0.0, previous - deducted))
    item["opening_advance"] = opening
    item["period_advance_total"] = given
    item["closing_advance"] = money(item.get("closing_advance") if item.get("closing_advance") not in (None, "") else max(0.0, opening + given - deducted))
    item["previous_advance"] = previous
    item["adjusted_this_month"] = deducted
    item["remaining_advance"] = remaining_advance
    item["net_recoverable"] = remaining_advance
    item["adjustment_status"] = item.get("adjustment_status") or advance_adjustment_status(previous, deducted, remaining_advance)
    item["suggested_advance_deduction"] = money(
        item.get("suggested_advance_deduction") if item.get("suggested_advance_deduction") not in (None, "")
        else suggested_pay_deduction(previous, item.get("gross_amount"), item.get("other_deductions"))
    )
    paid = money(item.get("paid_amount"))
    net = money(item.get("net_payable"))
    item["paid_amount"] = paid
    item["net_payable"] = net
    item["remaining"] = money(max(0.0, net - paid))
    item["can_pay"] = item["remaining"] > 0
    if net <= 0:
        item["payment_status"] = item["adjustment_status"] or "Paid"
    else:
        item["payment_status"] = display_payment_status(paid, net)
    return item


def line_payment_status(line):
    paid = money(line.paid_amount)
    net = money(line.net_payable)
    if paid <= 0:
        return line.status if line.status in ("draft", "reviewed", "finalized") else "finalized"
    if paid + 0.009 >= net:
        return "paid"
    return "partial"


def parse_payment_method(value, fallback="Cash"):
    method = (value or fallback or "Cash").strip()
    aliases = {"Bank": "Bank Transfer", "Cheque": "Other", "Check": "Other"}
    method = aliases.get(method, method)
    if method not in PAYMENT_METHODS:
        raise ValueError("Payment method must be Cash, Bank Transfer, UPI or Other")
    return method


def month_summary_totals(lines):
    return {
        "labourer_count": len(lines),
        "gross_amount": money(sum((x.get("gross_amount") or 0) for x in lines)),
        "base_earnings": money(sum((x.get("base_earnings") or 0) for x in lines)),
        "overtime_amount": money(sum((x.get("overtime_amount") or 0) for x in lines)),
        "overtime_hours": money(sum((x.get("overtime_hours") or 0) for x in lines)),
        "period_advance_total": money(sum((x.get("period_advance_total") or 0) for x in lines)),
        "advance_deduction": money(sum((x.get("advance_deduction") or 0) for x in lines)),
        "other_deductions": money(sum((x.get("other_deductions") or 0) for x in lines)),
        "other_additions": money(sum((x.get("other_additions") or x.get("adjustment_amount") or 0) for x in lines)),
        "adjustment_amount": money(sum((x.get("adjustment_amount") or x.get("other_additions") or 0) for x in lines)),
        "net_payable": money(sum((x.get("net_payable") or 0) for x in lines)),
        "paid_amount": money(sum((x.get("paid_amount") or 0) for x in lines)),
        "remaining": money(sum(max(0.0, (x.get("net_payable") or 0) - (x.get("paid_amount") or 0)) for x in lines)),
        "opening_advance": money(sum((x.get("opening_advance") or 0) for x in lines)),
        "closing_advance": money(sum((x.get("closing_advance") or 0) for x in lines)),
        "previous_advance": money(sum((x.get("previous_advance") or x.get("advance_outstanding") or 0) for x in lines)),
        "adjusted_this_month": money(sum((x.get("adjusted_this_month") or x.get("advance_deduction") or 0) for x in lines)),
        "remaining_advance": money(sum((x.get("remaining_advance") or x.get("closing_advance") or 0) for x in lines)),
        "net_recoverable": money(sum((x.get("net_recoverable") or x.get("remaining_advance") or 0) for x in lines)),
        "unmarked_days": int(sum((x.get("unmarked_days") or 0) for x in lines)),
        "hours_incomplete": int(sum((x.get("hours_incomplete") or 0) for x in lines)),
        "overtime_pending": int(sum((x.get("overtime_pending") or 0) for x in lines)),
        "overtime_unapproved": int(sum((x.get("overtime_pending") or 0) for x in lines)),
        "missing_salary": sum(1 for x in lines if (
            (x.get("salary_type") == "monthly" and money(x.get("monthly_salary")) <= 0)
            or (x.get("salary_type") == "daily" and money(x.get("daily_wage")) <= 0)
            or (x.get("salary_type") == "other" and money(x.get("assignment_earnings") or x.get("base_earnings") or 0) <= 0 and money(x.get("other_additions") or x.get("adjustment_amount") or 0) <= 0)
        )),
    }


def _sum_chunks(chunks, key):
    return money(sum((row.get(key) or 0) for row in chunks))


def merge_period_lines(chunks, start, end):
    if not chunks:
        return None
    if len(chunks) == 1:
        return enrich_line_display(chunks[0])
    first = chunks[0]
    last = chunks[-1]
    work_items = []
    selected_items = []
    eligible_items = []
    assignments = []
    attendance_days = []
    overtime_details = []
    payments = []
    recoveries = []
    period_advances = []
    warnings = []
    for row in chunks:
        work_items.extend(row.get("work_items") or [])
        selected_items.extend(row.get("selected_assignments") or [])
        eligible_items.extend(row.get("eligible_assignments") or [])
        assignments.extend(row.get("assignments") or [])
        attendance_days.extend(row.get("attendance_days") or [])
        overtime_details.extend(row.get("overtime_details") or [])
        payments.extend(row.get("payments") or [])
        recoveries.extend(row.get("recoveries") or row.get("period_recoveries") or [])
        period_advances.extend(row.get("period_advances") or [])
        warnings.extend(row.get("warnings") or [])
    net = _sum_chunks(chunks, "net_payable")
    paid = _sum_chunks(chunks, "paid_amount")
    previous = money(first.get("previous_advance") or first.get("advance_outstanding") or 0)
    deducted = _sum_chunks(chunks, "advance_deduction")
    remaining_advance = money(last.get("remaining_advance") or last.get("closing_advance") or max(0.0, previous - deducted))
    merged = {
        **first,
        "id": None,
        "settlement_id": None,
        "from_date": start.isoformat(),
        "to_date": end.isoformat(),
        "present_days": _sum_chunks(chunks, "present_days"),
        "absent_days": _sum_chunks(chunks, "absent_days"),
        "unmarked_days": int(sum((row.get("unmarked_days") or 0) for row in chunks)),
        "payable_days": _sum_chunks(chunks, "payable_days"),
        "working_days": _sum_chunks(chunks, "working_days"),
        "hours_worked": _sum_chunks(chunks, "hours_worked"),
        "hours_incomplete": int(sum((row.get("hours_incomplete") or 0) for row in chunks)),
        "overtime_pending": int(sum((row.get("overtime_pending") or 0) for row in chunks)),
        "overtime_days": _sum_chunks(chunks, "overtime_days"),
        "overtime_hours": _sum_chunks(chunks, "overtime_hours"),
        "overtime_amount": _sum_chunks(chunks, "overtime_amount"),
        "base_earnings": _sum_chunks(chunks, "base_earnings"),
        "adjustment_amount": _sum_chunks(chunks, "other_additions") or _sum_chunks(chunks, "adjustment_amount"),
        "other_additions": _sum_chunks(chunks, "other_additions") or _sum_chunks(chunks, "adjustment_amount"),
        "gross_amount": _sum_chunks(chunks, "gross_amount"),
        "period_advance_total": _sum_chunks(chunks, "period_advance_total"),
        "advance_deduction": deducted,
        "adjusted_this_month": deducted,
        "other_deductions": _sum_chunks(chunks, "other_deductions"),
        "net_payable": net,
        "paid_amount": paid,
        "remaining": money(max(0.0, net - paid)),
        "opening_advance": money(first.get("opening_advance") or 0),
        "closing_advance": money(last.get("closing_advance") or remaining_advance),
        "previous_advance": previous,
        "advance_outstanding": previous,
        "remaining_advance": remaining_advance,
        "net_recoverable": remaining_advance,
        "assignment_earnings": _sum_chunks(chunks, "assignment_earnings"),
        "work_items": work_items,
        "selected_assignments": selected_items,
        "eligible_assignments": eligible_items,
        "quantity_totals": quantity_totals(selected_items),
        "assignments": assignments,
        "attendance_days": attendance_days,
        "overtime_details": overtime_details,
        "payments": payments,
        "recoveries": recoveries,
        "period_advances": period_advances,
        "period_recoveries": recoveries,
        "warnings": list(dict.fromkeys(warnings)),
        "salary_type": last.get("salary_type") or first.get("salary_type") or "daily",
        "daily_wage": last.get("daily_wage") or first.get("daily_wage") or 0,
        "monthly_salary": last.get("monthly_salary") or first.get("monthly_salary") or 0,
    }
    return enrich_line_display(merged)


def preview_labourer_range(labourer, start, end, month_context=None):
    month_context = month_context or {}
    chunks = []
    first = True
    for year, month, month_key, overlap_start, overlap_end, full in iter_month_spans(start, end):
        ctx = month_context.get(month_key) or {}
        overrides = dict(ctx.get("overrides") or {})
        if not full:
            for key in (
                "adjustment_amount", "other_additions", "other_deductions",
                "advance_deduction", "paid_amount", "assignment_ids",
            ):
                overrides.pop(key, None)
        item = preview_labourer(
            labourer, year, month, overrides,
            exclude_settlement_id=ctx.get("settlement_id"),
            period_start=overlap_start,
            period_end=overlap_end,
            include_prior_unpaid=first,
        )
        stored = ctx.get("stored") or {}
        single_month = full and start == overlap_start and end == overlap_end
        if single_month and stored:
            item["id"] = stored.get("id")
            item["settlement_id"] = stored.get("settlement_id")
            item["paid_amount"] = money(stored.get("paid_amount"))
            item["remaining"] = money(max(0.0, (item.get("net_payable") or 0) - (stored.get("paid_amount") or 0)))
            item["payment_status"] = display_payment_status(stored.get("paid_amount"), item.get("net_payable"))
            item["payments"] = stored.get("payments") or []
            item["recoveries"] = stored.get("recoveries") or []
            item["status"] = stored.get("status")
        elif stored and full:
            item["paid_amount"] = money((item.get("paid_amount") or 0) + (stored.get("paid_amount") or 0))
            item["payments"] = list(item.get("payments") or []) + list(stored.get("payments") or [])
            item["recoveries"] = list(item.get("recoveries") or []) + list(stored.get("recoveries") or [])
            item["remaining"] = money(max(0.0, (item.get("net_payable") or 0) - (item.get("paid_amount") or 0)))
            item["payment_status"] = display_payment_status(item.get("paid_amount"), item.get("net_payable"))
        chunks.append(item)
        first = False
    return merge_period_lines(chunks, start, end)
