from calendar import monthrange
from datetime import date, datetime, timedelta

from models import Assignment, LabourAttendance, Labourer, SalarySettlement, db, assignment_labourers, category_label

PRESENT = "Present"
ABSENT = "Absent"
UNMARKED = "Not Marked"
STATUSES = (PRESENT, ABSENT)
STANDARD_DAY_HOURS = 8.0
DEFAULT_OT_HOURLY = 50.0
MAX_DAY_HOURS = 24.0


def parse_status(value, allow_clear=False):
    text = (value or "").strip()
    if allow_clear and text in ("", UNMARKED, "unmarked", "clear", "Clear"):
        return None
    if text in ("present", "Present", PRESENT):
        return PRESENT
    if text in ("absent", "Absent", ABSENT):
        return ABSENT
    raise ValueError("Attendance must be Present, Absent, or Not Marked")


def money(value):
    return round(float(value or 0), 2)


def parse_hours(value, field="Hours"):
    if value in (None, ""):
        return 0.0
    try:
        hours = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a valid number") from exc
    if hours < 0:
        raise ValueError(f"{field} cannot be negative")
    if hours > MAX_DAY_HOURS:
        raise ValueError(f"{field} cannot exceed {int(MAX_DAY_HOURS)}")
    return money(hours)


def parse_minutes(value, field="Break minutes"):
    if value in (None, ""):
        return 0
    try:
        minutes = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a whole number") from exc
    if minutes < 0:
        raise ValueError(f"{field} cannot be negative")
    if minutes > 24 * 60:
        raise ValueError(f"{field} cannot exceed one day")
    return minutes


def parse_clock(value, field="Time"):
    text = (value or "").strip()
    if not text:
        return ""
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.strftime("%H:%M")
        except ValueError:
            continue
    raise ValueError(f"{field} must be HH:MM")


def parse_bool(value, default=False):
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on", "approved"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def hours_from_times(start_time, end_time, break_minutes=0):
    start = parse_clock(start_time, "Start time")
    end = parse_clock(end_time, "End time")
    if not start or not end:
        return 0.0, start, end
    start_dt = datetime.strptime(start, "%H:%M")
    end_dt = datetime.strptime(end, "%H:%M")
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
    minutes = (end_dt - start_dt).total_seconds() / 60.0 - parse_minutes(break_minutes)
    if minutes < 0:
        raise ValueError("Break cannot exceed the worked interval")
    return money(min(MAX_DAY_HOURS, minutes / 60.0)), start, end


def overtime_hourly_rate(labourer=None, stored_rate=None):
    configured = money(stored_rate)
    if configured <= 0 and labourer is not None:
        configured = money(getattr(labourer, "overtime_rate", 0))
    if configured <= 0:
        return DEFAULT_OT_HOURLY
    if configured > 200:
        return money(configured / STANDARD_DAY_HOURS)
    return configured


def computed_overtime_hours(hours_worked, status):
    if status != PRESENT:
        return 0.0
    return money(max(0.0, money(hours_worked) - STANDARD_DAY_HOURS))


def normalize_hours_fields(status, data=None, existing=None, labourer=None):
    data = data or {}
    existing = existing
    start_time = parse_clock(data.get("start_time") if "start_time" in data else (existing.start_time if existing else ""), "Start time")
    end_time = parse_clock(data.get("end_time") if "end_time" in data else (existing.end_time if existing else ""), "End time")
    break_minutes = parse_minutes(data.get("break_minutes") if "break_minutes" in data else (existing.break_minutes if existing else 0))
    timed_hours = 0.0
    if start_time and end_time:
        timed_hours, start_time, end_time = hours_from_times(start_time, end_time, break_minutes)
    if "hours_worked" in data:
        hours_worked = parse_hours(data.get("hours_worked"), "Hours worked")
    elif timed_hours:
        hours_worked = timed_hours
    elif existing:
        hours_worked = money(existing.hours_worked)
    else:
        hours_worked = 0.0
    if timed_hours and "hours_worked" not in data:
        hours_worked = timed_hours
    overtime_hours = computed_overtime_hours(hours_worked, status)
    approved = parse_bool(
        data.get("overtime_approved") if "overtime_approved" in data else (existing.overtime_approved if existing else False)
    )
    if status != PRESENT:
        hours_worked = 0.0
        overtime_hours = 0.0
        approved = False
        start_time = ""
        end_time = ""
        break_minutes = 0
    if overtime_hours <= 0:
        approved = False
    rate = overtime_hourly_rate(labourer, data.get("overtime_rate") if "overtime_rate" in data else (existing.overtime_rate if existing else 0))
    payable_ot = overtime_hours if approved else 0.0
    return {
        "hours_worked": hours_worked,
        "overtime_hours": overtime_hours,
        "overtime_approved": approved,
        "overtime_rate": rate,
        "start_time": start_time,
        "end_time": end_time,
        "break_minutes": break_minutes,
        "approved_overtime_hours": payable_ot,
        "overtime_amount": money(payable_ot * rate),
    }


def hours_payload(row=None, status=None, labourer=None):
    status = status or (row.status if row else UNMARKED)
    hours = money(row.hours_worked) if row else 0.0
    ot_hours = computed_overtime_hours(hours, status) if row else 0.0
    approved = bool(row and row.overtime_approved and ot_hours > 0)
    rate = overtime_hourly_rate(labourer or (row.labourer if row else None), row.overtime_rate if row else 0)
    payable = ot_hours if approved else 0.0
    return {
        "hours_worked": hours if status == PRESENT else 0.0,
        "overtime_hours": ot_hours,
        "overtime_approved": approved,
        "overtime_rate": rate,
        "start_time": (row.start_time or "") if row else "",
        "end_time": (row.end_time or "") if row else "",
        "break_minutes": (row.break_minutes or 0) if row else 0,
        "approved_overtime_hours": payable,
        "overtime_amount": money(payable * rate),
        "hours_incomplete": bool(status == PRESENT and hours <= 0),
        "overtime_pending": bool(ot_hours > 0 and not approved),
    }


def month_bounds(year, month):
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])
    return start, end


def daterange(start, end):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def actor_name():
    from flask import g
    user = getattr(g, "user", None)
    return user.username if user else "admin"


def finalized_months():
    rows = SalarySettlement.query.filter_by(status="finalized").all()
    return {row.month for row in rows if row.month}


def month_key(work_date):
    return work_date.strftime("%Y-%m")


def is_finalized_date(work_date, locked=None):
    locked = locked if locked is not None else finalized_months()
    return month_key(work_date) in locked


def records_for(labourer_id, start, end):
    return {
        row.work_date: row
        for row in LabourAttendance.query.filter(
            LabourAttendance.labourer_id == labourer_id,
            LabourAttendance.work_date >= start,
            LabourAttendance.work_date <= end,
        ).all()
    }


def summarize(records, start, end, today=None):
    today = today or date.today()
    present = 0
    absent = 0
    unmarked = 0
    future = 0
    hours_worked = 0.0
    overtime_hours = 0.0
    approved_overtime_hours = 0.0
    hours_incomplete = 0
    overtime_pending = 0
    for day in daterange(start, end):
        row = records.get(day)
        if row and row.status == PRESENT:
            present += 1
            payload = hours_payload(row, PRESENT, row.labourer if row else None)
            hours_worked = money(hours_worked + payload["hours_worked"])
            overtime_hours = money(overtime_hours + payload["overtime_hours"])
            approved_overtime_hours = money(approved_overtime_hours + payload["approved_overtime_hours"])
            if payload["hours_incomplete"]:
                hours_incomplete += 1
            if payload["overtime_pending"]:
                overtime_pending += 1
        elif row and row.status == ABSENT:
            absent += 1
        elif day > today:
            future += 1
        else:
            unmarked += 1
    return {
        "present_days": present,
        "absent_days": absent,
        "unmarked_days": unmarked,
        "future_days": future,
        "payable_days": present,
        "calendar_days": (end - start).days + 1,
        "hours_worked": hours_worked,
        "overtime_hours": overtime_hours,
        "approved_overtime_hours": approved_overtime_hours,
        "hours_incomplete": hours_incomplete,
        "overtime_pending": overtime_pending,
    }


def attendance_map(labourer_ids, start, end):
    if not labourer_ids:
        return {}
    rows = LabourAttendance.query.filter(
        LabourAttendance.labourer_id.in_(list(labourer_ids)),
        LabourAttendance.work_date >= start,
        LabourAttendance.work_date <= end,
    ).all()
    result = {}
    for row in rows:
        result.setdefault(row.labourer_id, {})[row.work_date] = row
    return result


def present_on(labourer_id, work_date, cache=None):
    if cache is not None:
        row = (cache.get(labourer_id) or {}).get(work_date)
        return bool(row and row.status == PRESENT)
    row = LabourAttendance.query.filter_by(labourer_id=labourer_id, work_date=work_date).first()
    return bool(row and row.status == PRESENT)


def payable_days_for(labourer, start, end):
    records = records_for(labourer.id, start, end)
    totals = summarize(records, start, end)
    days = []
    for day in daterange(start, end):
        row = records.get(day)
        if not row:
            continue
        days.append({
            "id": row.id,
            "work_date": day.isoformat(),
            "status": row.status,
            "notes": row.notes or "",
            **hours_payload(row, row.status, labourer),
        })
    return totals["payable_days"], days, totals


def assignment_day_counts(work_date, labourer_ids):
    if not work_date or not labourer_ids:
        return {}
    rows = db.session.execute(
        db.select(
            assignment_labourers.c.labourer_id,
            db.func.count(assignment_labourers.c.assignment_id),
        )
        .join(Assignment, Assignment.id == assignment_labourers.c.assignment_id)
        .where(
            assignment_labourers.c.labourer_id.in_(list(labourer_ids)),
            Assignment.work_date == work_date,
            Assignment.status != "Cancelled",
        )
        .group_by(assignment_labourers.c.labourer_id)
    ).all()
    return {int(row[0]): max(int(row[1] or 1), 1) for row in rows}


def actual_days_for(labourer_id, work_date, cache=None, share_counts=None):
    if not work_date or not present_on(labourer_id, work_date, cache):
        return 0.0
    count = 1
    if share_counts is not None:
        count = max(int(share_counts.get(labourer_id) or 1), 1)
    return round(1.0 / count, 4)


def apply_hours(row, hours):
    row.hours_worked = hours.get("hours_worked") or 0
    row.overtime_hours = hours.get("overtime_hours") or 0
    row.overtime_approved = bool(hours.get("overtime_approved"))
    row.overtime_rate = hours.get("overtime_rate") or DEFAULT_OT_HOURLY
    row.start_time = hours.get("start_time") or ""
    row.end_time = hours.get("end_time") or ""
    row.break_minutes = hours.get("break_minutes") or 0


def hours_changed(existing, hours):
    return (
        money(existing.hours_worked) != money(hours.get("hours_worked"))
        or money(existing.overtime_hours) != money(hours.get("overtime_hours"))
        or bool(existing.overtime_approved) != bool(hours.get("overtime_approved"))
        or money(existing.overtime_rate) != money(hours.get("overtime_rate"))
        or (existing.start_time or "") != (hours.get("start_time") or "")
        or (existing.end_time or "") != (hours.get("end_time") or "")
        or int(existing.break_minutes or 0) != int(hours.get("break_minutes") or 0)
    )


def set_status(labourer, work_date, status, notes="", actor=None, locked=None, hours_data=None):
    actor = actor or actor_name()
    if is_finalized_date(work_date, locked):
        raise PermissionError("This month is finalized and locked. Reopen the payroll month to edit attendance.")
    existing = LabourAttendance.query.filter_by(labourer_id=labourer.id, work_date=work_date).first()
    hours = normalize_hours_fields(status or UNMARKED, hours_data or {}, existing, labourer)
    if status is None:
        if existing:
            db.session.delete(existing)
        return None, "cleared" if existing else "unchanged"
    if existing:
        changed = (
            existing.status != status
            or (existing.notes or "") != (notes or "")
            or hours_changed(existing, hours)
        )
        existing.status = status
        existing.notes = notes or ""
        apply_hours(existing, hours)
        existing.updated_by = actor
        return existing, "updated" if changed else "unchanged"
    row = LabourAttendance(
        labourer_id=labourer.id,
        work_date=work_date,
        status=status,
        notes=notes or "",
        created_by=actor,
        updated_by=actor,
    )
    apply_hours(row, hours)
    db.session.add(row)
    return row, "created"


def calendar_payload(labourer, year, month):
    start, end = month_bounds(year, month)
    records = records_for(labourer.id, start, end)
    today = date.today()
    locked = is_finalized_date(start)
    days = []
    for day in daterange(start, end):
        row = records.get(day)
        status = row.status if row else UNMARKED
        days.append({
            "date": day.isoformat(),
            "day": day.day,
            "weekday": day.strftime("%a"),
            "status": status,
            "notes": row.notes if row else "",
            "locked": locked,
            "is_today": day == today,
            "is_future": day > today,
            "updated_by": row.updated_by if row else "",
            **hours_payload(row, status, labourer),
        })
    totals = summarize(records, start, end, today)
    return {
        "labourer_id": labourer.id,
        "labourer_name": labourer.full_name,
        "labour_code": labourer.labour_code,
        "salary_type": labourer.salary_type or "daily",
        "category": category_label(labourer.category) if labourer else "",
        "photo_url": f"/api/labourers/{labourer.id}/photo" if labourer.photo else "",
        "month": f"{year:04d}-{month:02d}",
        "days": days,
        **totals,
        "finalized": locked,
    }


def daily_sheet(work_date, labourers=None):
    labourers = labourers if labourers is not None else Labourer.query.order_by(Labourer.full_name).all()
    records = {
        row.labourer_id: row
        for row in LabourAttendance.query.filter_by(work_date=work_date).all()
    }
    locked = is_finalized_date(work_date)
    items = []
    present = absent = unmarked = 0
    for labourer in labourers:
        row = records.get(labourer.id)
        status = row.status if row else UNMARKED
        if status == PRESENT:
            present += 1
        elif status == ABSENT:
            absent += 1
        else:
            unmarked += 1
        items.append({
            "labourer_id": labourer.id,
            "labour_code": labourer.labour_code,
            "full_name": labourer.full_name,
            "category": category_label(labourer.category),
            "salary_type": labourer.salary_type or "daily",
            "daily_wage": labourer.daily_wage or 0,
            "monthly_salary": labourer.monthly_salary or 0,
            "photo_url": f"/api/labourers/{labourer.id}/photo" if labourer.photo else "",
            "active": bool(labourer.active),
            "status": status,
            "notes": row.notes if row else "",
            "locked": locked,
            **hours_payload(row, status, labourer),
        })
    return {
        "work_date": work_date.isoformat(),
        "locked": locked,
        "present": present,
        "absent": absent,
        "unmarked": unmarked,
        "labourer_count": len(items),
        "items": items,
    }


def range_summary(labourer, start, end):
    records = records_for(labourer.id, start, end)
    totals = summarize(records, start, end)
    return {
        "labourer_id": labourer.id,
        "from_date": start.isoformat(),
        "to_date": end.isoformat(),
        **totals,
    }


def month_summaries(labourer_ids, year, month, today=None):
    today = today or date.today()
    start, end = month_bounds(year, month)
    cache = attendance_map(labourer_ids, start, end)
    return {
        lid: summarize(cache.get(lid) or {}, start, end, today)
        for lid in labourer_ids
    }


def overtime_details_for(labourer, start, end):
    records = records_for(labourer.id, start, end)
    rate = overtime_hourly_rate(labourer)
    days = []
    approved_hours = 0.0
    pending_hours = 0.0
    incomplete = 0
    pending_days = 0
    for day in daterange(start, end):
        row = records.get(day)
        if not row:
            continue
        payload = hours_payload(row, row.status, labourer)
        if payload["overtime_hours"] <= 0 and not payload["hours_incomplete"]:
            continue
        item = {
            "id": row.id,
            "work_date": day.isoformat(),
            "status": row.status,
            "hours_worked": payload["hours_worked"],
            "overtime_hours": payload["overtime_hours"],
            "overtime_approved": payload["overtime_approved"],
            "overtime_rate": payload["overtime_rate"] or rate,
            "approved_overtime_hours": payload["approved_overtime_hours"],
            "overtime_amount": payload["overtime_amount"],
            "hours_incomplete": payload["hours_incomplete"],
            "overtime_pending": payload["overtime_pending"],
            "notes": row.notes or "",
        }
        days.append(item)
        approved_hours = money(approved_hours + payload["approved_overtime_hours"])
        if payload["overtime_pending"]:
            pending_hours = money(pending_hours + payload["overtime_hours"])
            pending_days += 1
        if payload["hours_incomplete"]:
            incomplete += 1
    return {
        "labourer_id": labourer.id,
        "labourer_name": labourer.full_name,
        "labour_code": labourer.labour_code,
        "overtime_rate": rate,
        "approved_overtime_hours": approved_hours,
        "pending_overtime_hours": pending_hours,
        "hours_incomplete": incomplete,
        "overtime_pending": pending_days,
        "days": days,
    }
