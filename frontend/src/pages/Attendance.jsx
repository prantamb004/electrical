import { useEffect, useMemo, useRef, useState } from 'react'
import { CalendarCheck, CheckCircle2, UserX, CircleDashed, Save, Users, Pencil } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, SearchBox, Empty, Spinner, Modal, Field } from '../components/ui'
import PersonAvatar from '../components/PersonAvatar'
import { fmtDate, todayISO, salaryTypeLabel, inr } from '../utils'
import DateInput from '../components/DateInput'

const CATEGORIES = ['Skilled', 'Unskilled', 'Supervisor', 'Other']
const STANDARD_HOURS = 8
const DEFAULT_OT_RATE = 50

function otHours(status, hours) {
  if (status !== 'Present') return 0
  const value = Number(hours) || 0
  return Math.max(0, Math.round((value - STANDARD_HOURS) * 100) / 100)
}

function draftFromItem(item) {
  const status = item.status || 'Not Marked'
  const hours = status === 'Present' ? (item.hours_worked || '') : ''
  const overtime = otHours(status, hours)
  return {
    status,
    hours_worked: hours,
    overtime_approved: Boolean(item.overtime_approved) && overtime > 0,
    overtime_rate: item.overtime_rate || DEFAULT_OT_RATE,
  }
}

function entryFromDraft(id, row) {
  const status = row?.status || 'Not Marked'
  const hours = status === 'Present' ? Number(row.hours_worked || 0) : 0
  const overtime = otHours(status, hours)
  return {
    labourer_id: id,
    status,
    hours_worked: hours,
    overtime_approved: Boolean(row?.overtime_approved) && overtime > 0,
  }
}

export default function Attendance() {
  const toast = useToast()
  const [date, setDate] = useState(todayISO())
  const [sheet, setSheet] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [salaryType, setSalaryType] = useState('')
  const [activeOnly, setActiveOnly] = useState(true)
  const [draft, setDraft] = useState({})
  const [savingIds, setSavingIds] = useState([])
  const [selectingPresent, setSelectingPresent] = useState(false)
  const [selected, setSelected] = useState(() => new Set())
  const [absentPrompt, setAbsentPrompt] = useState(null)
  const [editing, setEditing] = useState(null)
  const savingRef = useRef(new Set())
  const hourTimers = useRef({})
  const selectAllRef = useRef(null)

  const load = (workDate = date) => {
    setLoading(true)
    const qs = new URLSearchParams({ date: workDate })
    if (activeOnly) qs.set('active', 'true')
    api.get(`/attendance?${qs}`)
      .then((row) => {
        setSheet(row)
        const next = {}
        ;(row.items || []).forEach((item) => { next[item.labourer_id] = draftFromItem(item) })
        setDraft(next)
      })
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load(date) }, [date, activeOnly]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => Object.values(hourTimers.current).forEach(clearTimeout), [])
  useEffect(() => {
    setSelectingPresent(false)
    setSelected(new Set())
    setAbsentPrompt(null)
    setEditing(null)
  }, [date])

  const items = sheet?.items || []
  const filtered = useMemo(() => items.filter((l) => {
    if (category && (l.category || '').trim().toLowerCase() !== category.toLowerCase()) return false
    if (salaryType && l.salary_type !== salaryType) return false
    if (search) {
      const t = search.toLowerCase()
      if (!`${l.full_name} ${l.labour_code} ${l.category}`.toLowerCase().includes(t)) return false
    }
    return true
  }), [items, category, salaryType, search])

  const applySheet = (row, preserveIds = []) => {
    setSheet(row)
    const skip = new Set(preserveIds)
    setDraft((prev) => {
      const next = { ...prev }
      ;(row.items || []).forEach((item) => {
        if (!skip.has(item.labourer_id)) next[item.labourer_id] = draftFromItem(item)
      })
      return next
    })
  }

  const persist = async (entries, message, { bulk = false } = {}) => {
    if (locked) {
      toast.error('This month is finalized and locked. Reopen the payroll month to edit attendance.')
      return false
    }
    if (!entries.length) return false
    const ids = entries.map((e) => e.labourer_id)
    ids.forEach((id) => savingRef.current.add(id))
    setSavingIds([...savingRef.current])
    if (bulk) setBusy(true)
    try {
      const row = await api.post('/attendance', { work_date: date, entries, active: activeOnly })
      ids.forEach((id) => savingRef.current.delete(id))
      applySheet(row, [...savingRef.current])
      setSavingIds([...savingRef.current])
      if (message) toast.success(message)
      return true
    } catch (e) {
      ids.forEach((id) => savingRef.current.delete(id))
      setSavingIds([...savingRef.current])
      toast.error(e.message)
      load(date)
      return false
    } finally {
      if (bulk) setBusy(false)
    }
  }

  const locked = Boolean(sheet?.locked)

  const setStatus = (id, status) => {
    if (locked || busy || savingIds.includes(id)) return
    const current = draft[id] || { hours_worked: '', overtime_approved: false }
    const hours = status === 'Present' ? (current.hours_worked || 8) : ''
    const next = {
      status,
      hours_worked: hours,
      overtime_approved: status === 'Present' ? Boolean(current.overtime_approved) && otHours(status, hours) > 0 : false,
      overtime_rate: current.overtime_rate || DEFAULT_OT_RATE,
    }
    setDraft((prev) => ({ ...prev, [id]: next }))
    persist([entryFromDraft(id, next)], `${status} saved`)
  }

  const saveHours = (id, hours, approved) => {
    const current = draft[id] || { status: 'Present', overtime_rate: DEFAULT_OT_RATE }
    const status = current.status || 'Present'
    const overtime = otHours(status, hours)
    const next = {
      ...current,
      status,
      hours_worked: hours,
      overtime_approved: Boolean(approved) && overtime > 0,
    }
    setDraft((prev) => ({ ...prev, [id]: next }))
    persist([entryFromDraft(id, next)])
  }

  const changeHours = (id, value) => {
    const current = draft[id] || { status: 'Present', overtime_approved: false, overtime_rate: DEFAULT_OT_RATE }
    const overtime = otHours(current.status, value)
    setDraft((prev) => ({
      ...prev,
      [id]: {
        ...current,
        hours_worked: value,
        overtime_approved: Boolean(current.overtime_approved) && overtime > 0,
      },
    }))
    clearTimeout(hourTimers.current[id])
    hourTimers.current[id] = setTimeout(() => saveHours(id, value, current.overtime_approved), 450)
  }

  const toggleApprove = (id, checked) => {
    const current = draft[id] || { status: 'Present', hours_worked: 8 }
    saveHours(id, current.hours_worked, checked)
  }

  const openEdit = (labourer) => {
    if (busy || savingIds.includes(labourer.labourer_id) || selectingPresent) return
    const row = draft[labourer.labourer_id] || draftFromItem(labourer)
    setEditing({
      labourer_id: labourer.labourer_id,
      full_name: labourer.full_name,
      labour_code: labourer.labour_code,
      status: row.status || 'Not Marked',
      hours_worked: row.status === 'Present' ? (row.hours_worked || 8) : 8,
      overtime_approved: Boolean(row.overtime_approved),
      overtime_rate: row.overtime_rate || DEFAULT_OT_RATE,
    })
  }

  const saveEdit = async () => {
    if (!editing) return
    const status = editing.status || 'Not Marked'
    const hours = status === 'Present' ? (editing.hours_worked || 8) : ''
    const overtime = otHours(status, hours)
    const next = {
      status,
      hours_worked: hours,
      overtime_approved: Boolean(editing.overtime_approved) && overtime > 0,
      overtime_rate: editing.overtime_rate || DEFAULT_OT_RATE,
    }
    setDraft((prev) => ({ ...prev, [editing.labourer_id]: next }))
    const ok = await persist([entryFromDraft(editing.labourer_id, next)], `${editing.full_name} updated`)
    if (ok) setEditing(null)
  }

  const visibleIds = useMemo(() => filtered.map((l) => l.labourer_id), [filtered])
  const selectedVisibleIds = useMemo(
    () => visibleIds.filter((id) => selected.has(id)),
    [visibleIds, selected],
  )
  const allVisibleSelected = visibleIds.length > 0 && selectedVisibleIds.length === visibleIds.length
  const someVisibleSelected = selectedVisibleIds.length > 0 && selectedVisibleIds.length < visibleIds.length

  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = someVisibleSelected
  }, [someVisibleSelected, selectingPresent])

  const startSelectPresent = () => {
    if (busy || savingIds.length) return
    setSelectingPresent(true)
    setSelected(new Set())
    setAbsentPrompt(null)
  }

  const cancelSelectPresent = () => {
    setSelectingPresent(false)
    setSelected(new Set())
    setAbsentPrompt(null)
  }

  const toggleSelected = (id) => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const toggleSelectAllVisible = () => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (allVisibleSelected) visibleIds.forEach((id) => next.delete(id))
      else visibleIds.forEach((id) => next.add(id))
      return next
    })
  }

  const presentEntryFor = (id) => {
    const current = draft[id] || {}
    const hours = current.hours_worked || 8
    const overtime = otHours('Present', hours)
    return {
      labourer_id: id,
      status: 'Present',
      hours_worked: hours,
      overtime_approved: Boolean(current.overtime_approved) && overtime > 0,
    }
  }

  const applyPresentSelection = async (ids) => {
    if (!ids.length) return
    const nextDraft = { ...draft }
    const entries = ids.map((id) => {
      const entry = presentEntryFor(id)
      nextDraft[id] = {
        status: 'Present',
        hours_worked: entry.hours_worked,
        overtime_approved: entry.overtime_approved,
        overtime_rate: (draft[id] || {}).overtime_rate || DEFAULT_OT_RATE,
      }
      return entry
    })
    setDraft(nextDraft)
    const ok = await persist(
      entries,
      `Present saved for ${ids.length} labourer${ids.length === 1 ? '' : 's'}`,
      { bulk: true },
    )
    if (ok) cancelSelectPresent()
  }

  const confirmMarkPresent = () => {
    if (busy || savingIds.length || !selectedVisibleIds.length) return
    const absentIds = selectedVisibleIds.filter((id) => (draft[id]?.status || 'Not Marked') === 'Absent')
    if (absentIds.length) {
      setAbsentPrompt({
        ids: selectedVisibleIds,
        count: absentIds.length,
      })
      return
    }
    applyPresentSelection(selectedVisibleIds)
  }

  const markFiltered = (status) => {
    if (locked || busy || savingIds.length || selectingPresent) return
    const nextDraft = { ...draft }
    filtered.forEach((l) => {
      const current = nextDraft[l.labourer_id] || {}
      const hours = status === 'Present' ? (current.hours_worked || 8) : ''
      const overtime = otHours(status, hours)
      nextDraft[l.labourer_id] = {
        status,
        hours_worked: hours,
        overtime_approved: Boolean(current.overtime_approved) && overtime > 0,
        overtime_rate: current.overtime_rate || DEFAULT_OT_RATE,
      }
    })
    setDraft(nextDraft)
    persist(
      filtered.map((l) => entryFromDraft(l.labourer_id, nextDraft[l.labourer_id])),
      `${status} saved for ${filtered.length} labourer${filtered.length === 1 ? '' : 's'}`,
      { bulk: true },
    )
  }

  const save = () => persist(
    filtered.map((l) => entryFromDraft(l.labourer_id, draft[l.labourer_id])),
    `Attendance saved for ${fmtDate(date)}`,
    { bulk: true },
  )

  const counts = useMemo(() => {
    const values = filtered.map((l) => draft[l.labourer_id]?.status || 'Not Marked')
    const ot = filtered.reduce((sum, l) => {
      const row = draft[l.labourer_id]
      const overtime = otHours(row?.status, row?.hours_worked)
      return sum + (row?.overtime_approved ? overtime : 0)
    }, 0)
    return {
      present: values.filter((s) => s === 'Present').length,
      absent: values.filter((s) => s === 'Absent').length,
      unmarked: values.filter((s) => s === 'Not Marked').length,
      overtime: Math.round(ot * 100) / 100,
    }
  }, [filtered, draft])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Daily Attendance</h1>
          <p>Present days record hours. Overtime is hours above 8 and is paid at Rs 50 / hour only after approval.</p>
        </div>
        <div className="page-actions">
          <label className="filter-date">
            <span>Work date</span>
            <DateInput className="input" value={date} onChange={(_v) => setDate(_v)} />
          </label>
          <button className="btn btn-primary" onClick={save} disabled={locked || busy || savingIds.length}>
            {busy ? <Spinner size={15} /> : <Save size={15} />} Save attendance
          </button>
        </div>
      </div>

      {locked && (
        <div className="alert alert-warn" role="status" style={{ marginBottom: 16 }}>
          This month is finalized and locked. Reopen the payroll month in Payroll to edit attendance.
        </div>
      )}

      <div className="stats-grid">
        <div className="stat-card stat-success">
          <div className="stat-top"><span className="stat-label">Present</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{counts.present}</div>
          <div className="stat-foot"><span className="stat-sub">{fmtDate(date)}</span></div>
        </div>
        <div className="stat-card stat-danger">
          <div className="stat-top"><span className="stat-label">Absent</span><span className="stat-icon"><UserX size={17} /></span></div>
          <div className="stat-value">{counts.absent}</div>
          <div className="stat-foot"><span className="stat-sub">Not payable</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Not Marked</span><span className="stat-icon"><CircleDashed size={17} /></span></div>
          <div className="stat-value">{counts.unmarked}</div>
          <div className="stat-foot"><span className="stat-sub">Neither present nor absent</span></div>
        </div>
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Approved OT</span><span className="stat-icon"><Users size={17} /></span></div>
          <div className="stat-value">{counts.overtime}h</div>
          <div className="stat-foot"><span className="stat-sub">{`${inr(counts.overtime * DEFAULT_OT_RATE)} at Rs 50 / hour`}</span></div>
        </div>
      </div>

      <Card className={selectingPresent ? 'att-selecting' : ''}>
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search labourer, ID, category..." />
          <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select className="select" value={salaryType} onChange={(e) => setSalaryType(e.target.value)}>
            <option value="">All salary types</option>
            <option value="daily">Daily Wage</option>
            <option value="monthly">Monthly Salary</option>
            <option value="other">Other</option>
          </select>
          <label className="checkbox-row">
            <input type="checkbox" checked={activeOnly} onChange={(e) => setActiveOnly(e.target.checked)} />
            Active only
          </label>
          {selectingPresent ? (
            <div className="att-select-actions">
              <span className="att-select-count">
                {selectedVisibleIds.length
                  ? `${selectedVisibleIds.length} labourer${selectedVisibleIds.length === 1 ? '' : 's'} selected`
                  : 'Select labourers to mark Present'}
              </span>
              <button
                className="btn btn-primary btn-sm"
                onClick={confirmMarkPresent}
                disabled={busy || savingIds.length || !selectedVisibleIds.length}
              >
                {busy ? <Spinner size={15} /> : 'Confirm Mark Present'}
              </button>
              <button className="btn btn-ghost btn-sm" onClick={cancelSelectPresent} disabled={busy}>Cancel</button>
            </div>
          ) : (
            <>
              <button className="btn btn-ghost btn-sm" onClick={startSelectPresent} disabled={locked || busy || savingIds.length}>Mark Present</button>
              <button className="btn btn-ghost btn-sm" onClick={() => markFiltered('Absent')} disabled={locked || busy || savingIds.length}>Mark absent</button>
              <button className="btn btn-ghost btn-sm" onClick={() => markFiltered('Not Marked')} disabled={locked || busy || savingIds.length}>Clear</button>
            </>
          )}
        </div>
        {loading ? <Loading label="Loading attendance..." /> : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  {selectingPresent && (
                    <th className="att-select-col">
                      <label className="att-select-box">
                        <input
                          ref={selectAllRef}
                          type="checkbox"
                          checked={allVisibleSelected}
                          disabled={!visibleIds.length}
                          onChange={toggleSelectAllVisible}
                          aria-label="Select All"
                        />
                        <span>Select All</span>
                      </label>
                    </th>
                  )}
                  <th>Labourer</th>
                  <th>Category</th>
                  <th>Salary type</th>
                  <th>Attendance</th>
                  <th className="num">Hours</th>
                  <th className="num">OT</th>
                  <th>Approve OT</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((l) => {
                  const row = draft[l.labourer_id] || draftFromItem(l)
                  const status = row.status || 'Not Marked'
                  const present = status === 'Present'
                  const overtime = otHours(status, row.hours_worked)
                  const disabled = locked || busy || savingIds.includes(l.labourer_id) || selectingPresent
                  const checked = selected.has(l.labourer_id)
                  return (
                    <tr key={l.labourer_id} className={selectingPresent && checked ? 'att-row-selected' : ''}>
                      {selectingPresent && (
                        <td className="att-select-col">
                          <label className="att-select-box">
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={disabled}
                              onChange={() => toggleSelected(l.labourer_id)}
                              aria-label={`Select ${l.full_name}`}
                            />
                          </label>
                        </td>
                      )}
                      <td>
                        <div className="avatar-row">
                          <PersonAvatar name={l.full_name} photoUrl={l.photo_url} />
                          <div className="cell-main">
                            <strong>{l.full_name}</strong>
                            <small className="mono">{l.labour_code}</small>
                          </div>
                        </div>
                      </td>
                      <td><Badge tone="primary">{l.category}</Badge></td>
                      <td><Badge tone={l.salary_type === 'monthly' ? 'info' : l.salary_type === 'other' ? 'violet' : 'neutral'}>{salaryTypeLabel(l.salary_type)}</Badge></td>
                      <td>
                        <div className="att-toggle">
                          <button type="button" className={`att-chip ${status === 'Present' ? 'on-present' : ''}`}
                            disabled={disabled} onClick={() => setStatus(l.labourer_id, 'Present')}>Present</button>
                          <button type="button" className={`att-chip ${status === 'Absent' ? 'on-absent' : ''}`}
                            disabled={disabled} onClick={() => setStatus(l.labourer_id, 'Absent')}>Absent</button>
                          <button type="button" className={`att-chip ${status === 'Not Marked' ? 'on-unmarked' : ''}`}
                            disabled={disabled} onClick={() => setStatus(l.labourer_id, 'Not Marked')}>Not Marked</button>
                        </div>
                      </td>
                      <td className="num">
                        <input
                          type="number"
                          min="0"
                          max="24"
                          step="0.25"
                          className="input input-sm num att-hours"
                          value={present ? row.hours_worked : ''}
                          placeholder={present ? '8' : '—'}
                          disabled={disabled || !present}
                          onChange={(e) => changeHours(l.labourer_id, e.target.value)}
                          onBlur={(e) => saveHours(l.labourer_id, e.target.value, row.overtime_approved)}
                        />
                      </td>
                      <td className="num">
                        {present && overtime > 0 ? (
                          <span className={row.overtime_approved ? 'ot-approved' : 'ot-pending'}>{overtime}h</span>
                        ) : '—'}
                      </td>
                      <td>
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            checked={Boolean(row.overtime_approved) && overtime > 0}
                            disabled={disabled || !present || overtime <= 0}
                            onChange={(e) => toggleApprove(l.labourer_id, e.target.checked)}
                          />
                          {overtime > 0 ? (row.overtime_approved ? 'Approved' : 'Pending') : 'No OT'}
                        </label>
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="cell-actions">
                          <button
                            type="button"
                            className="icon-btn"
                            title="Edit"
                            disabled={disabled}
                            onClick={() => openEdit(l)}
                          >
                            <Pencil size={15} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {filtered.length === 0 && (
              <Empty icon={CalendarCheck} title="No labourers to mark"
                message="Adjust filters or add labourers first." />
            )}
          </div>
        )}
      </Card>
      <Modal
        open={!!absentPrompt}
        onClose={() => setAbsentPrompt(null)}
        title="Change Absent to Present?"
        size="sm"
        footer={(
          <>
            <button className="btn btn-ghost" onClick={() => setAbsentPrompt(null)} disabled={busy}>Cancel</button>
            <button
              className="btn btn-primary"
              onClick={() => {
                const ids = absentPrompt?.ids || []
                setAbsentPrompt(null)
                applyPresentSelection(ids)
              }}
              disabled={busy}
            >
              {busy ? <Spinner size={15} /> : 'Confirm Mark Present'}
            </button>
          </>
        )}
      >
        <p className="confirm-text">
          {absentPrompt?.count === 1
            ? '1 selected labourer is currently Absent. Marking Present will change that existing attendance for this work date only.'
            : `${absentPrompt?.count || 0} selected labourers are currently Absent. Marking Present will change those existing attendance records for this work date only.`}
        </p>
      </Modal>
      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        title={editing ? `Edit ${editing.full_name}` : ''}
        subtitle={editing ? `${editing.labour_code} · ${fmtDate(date)}` : ''}
        footer={(
          <>
            <button className="btn btn-ghost" onClick={() => setEditing(null)} disabled={busy}>Cancel</button>
            <button className="btn btn-primary" onClick={saveEdit} disabled={busy || savingIds.includes(editing?.labourer_id)}>
              {busy || savingIds.includes(editing?.labourer_id) ? <Spinner size={15} /> : 'Save'}
            </button>
          </>
        )}
      >
        {editing && (
          <div className="form-grid">
            <Field label="Attendance">
              <select
                className="select"
                value={editing.status}
                onChange={(e) => {
                  const status = e.target.value
                  const hours = status === 'Present' ? (editing.hours_worked || 8) : ''
                  setEditing({
                    ...editing,
                    status,
                    hours_worked: hours,
                    overtime_approved: status === 'Present' ? Boolean(editing.overtime_approved) && otHours(status, hours) > 0 : false,
                  })
                }}
              >
                <option>Present</option>
                <option>Absent</option>
                <option>Not Marked</option>
              </select>
            </Field>
            <Field label="Hours worked" hint="Standard day is 8 hours">
              <input
                type="number"
                min="0"
                max="24"
                step="0.25"
                className="input"
                disabled={editing.status !== 'Present'}
                value={editing.status === 'Present' ? editing.hours_worked : ''}
                onChange={(e) => {
                  const hours = e.target.value
                  const overtime = otHours(editing.status, hours)
                  setEditing({
                    ...editing,
                    hours_worked: hours,
                    overtime_approved: Boolean(editing.overtime_approved) && overtime > 0,
                  })
                }}
              />
            </Field>
            <Field label="Overtime hours">
              <input className="input" readOnly value={otHours(editing.status, editing.hours_worked) || 0} />
            </Field>
            <Field label="OT pay">
              <input className="input" readOnly value={inr(otHours(editing.status, editing.hours_worked) * DEFAULT_OT_RATE)} />
            </Field>
            <label className="checkbox-row span-2">
              <input
                type="checkbox"
                checked={Boolean(editing.overtime_approved) && otHours(editing.status, editing.hours_worked) > 0}
                disabled={otHours(editing.status, editing.hours_worked) <= 0}
                onChange={(e) => setEditing({ ...editing, overtime_approved: e.target.checked })}
              />
              Approve overtime for payroll
            </label>
          </div>
        )}
      </Modal>
    </>
  )
}
