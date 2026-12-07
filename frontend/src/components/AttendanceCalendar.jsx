import { useEffect, useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Badge, Loading, Spinner, Modal, Field } from './ui'
import { currentMonth, fmtDate, inr } from '../utils'

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const STANDARD_HOURS = 8
const DEFAULT_OT_RATE = 50

function otHours(status, hours) {
  if (status !== 'Present') return 0
  return Math.max(0, Math.round(((Number(hours) || 0) - STANDARD_HOURS) * 100) / 100)
}

function nextStatus(status) {
  if (status === 'Present') return 'Absent'
  if (status === 'Absent') return 'Not Marked'
  return 'Present'
}

export default function AttendanceCalendar({ labourerId, labourer, onChanged }) {
  const toast = useToast()
  const [month, setMonth] = useState(currentMonth())
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busyDay, setBusyDay] = useState('')
  const [editor, setEditor] = useState(null)

  const load = (m = month) => {
    setLoading(true)
    api.get(`/labourers/${labourerId}/attendance?month=${m}`)
      .then(setData)
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load(month) }, [labourerId, month]) // eslint-disable-line react-hooks/exhaustive-deps

  const shiftMonth = (delta) => {
    const [y, m] = month.split('-').map(Number)
    const d = new Date(y, m - 1 + delta, 1)
    setMonth(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`)
  }

  const saveDay = async (day, payload) => {
    setBusyDay(day.date)
    try {
      const result = await api.put(`/labourers/${labourerId}/attendance`, {
        work_date: day.date,
        ...payload,
      })
      setData(result)
      onChanged?.(result)
      setEditor(null)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusyDay('')
    }
  }

  const mark = async (day, status) => {
    const next = status || nextStatus(day.status)
    const hours = next === 'Present' ? (day.hours_worked || 8) : 0
    await saveDay(day, {
      status: next,
      hours_worked: hours,
      overtime_approved: next === 'Present' ? Boolean(day.overtime_approved) : false,
    })
  }

  const openEditor = (day, event) => {
    event?.preventDefault()
    event?.stopPropagation()
    setEditor({
      ...day,
      hours_worked: day.status === 'Present' ? (day.hours_worked || 8) : 8,
      overtime_approved: Boolean(day.overtime_approved),
    })
  }

  const saveEditor = async () => {
    if (!editor) return
    const hours = editor.status === 'Present' ? Number(editor.hours_worked || 0) : 0
    const overtime = otHours(editor.status, hours)
    await saveDay(editor, {
      status: editor.status,
      hours_worked: hours,
      overtime_approved: Boolean(editor.overtime_approved) && overtime > 0,
    })
  }

  const blanks = useMemo(() => {
    if (!data?.days?.length) return 0
    const first = new Date(`${data.days[0].date}T00:00:00`)
    return first.getDay()
  }, [data])

  const name = data?.labourer_name || labourer?.full_name || 'Labourer'
  const editorOt = editor ? otHours(editor.status, editor.hours_worked) : 0

  return (
    <div className="att-calendar">
      <div className="att-cal-head">
        <div>
          <strong>{name}</strong>
          <small className="muted">{data?.labour_code || labourer?.labour_code} · click a day to cycle Present / Absent / Not Marked. Right-click or use Hours to enter overtime.</small>
        </div>
        <div className="att-cal-nav">
          <button className="icon-btn" onClick={() => shiftMonth(-1)} aria-label="Previous month"><ChevronLeft size={16} /></button>
          <span className="att-cal-month">{fmtDate(`${month}-01`).slice(3)}</span>
          <button className="icon-btn" onClick={() => shiftMonth(1)} aria-label="Next month"><ChevronRight size={16} /></button>
        </div>
      </div>
      {data && (
        <div className="att-cal-stats">
          <Badge tone="success">{data.present_days || 0} Present</Badge>
          <Badge tone="danger">{data.absent_days || 0} Absent</Badge>
          <Badge tone="neutral">{data.unmarked_days || 0} Not Marked</Badge>
          <Badge tone="info">{data.approved_overtime_hours || 0}h approved OT</Badge>

        </div>
      )}
      {loading && !data ? <Loading label="Loading attendance..." /> : (
        <div className="att-grid">
          {WEEKDAYS.map((d) => <div key={d} className="att-dow">{d}</div>)}
          {Array.from({ length: blanks }).map((_, i) => <div key={`b${i}`} className="att-cell empty" />)}
          {(data?.days || []).map((day) => (
            <button
              key={day.date}
              type="button"
              className={`att-cell att-${(day.status || 'Not Marked').toLowerCase().replace(' ', '-')} ${day.is_today ? 'today' : ''} ${day.is_future ? 'future' : ''}`}
              disabled={!!busyDay}
              title={`${fmtDate(day.date)} · ${day.status}${day.hours_worked ? ` · ${day.hours_worked}h` : ''}${day.overtime_hours ? ` · OT ${day.overtime_hours}h${day.overtime_approved ? ' approved' : ' pending'}` : ''}`}
              onClick={() => mark(day)}
              onContextMenu={(e) => openEditor(day, e)}
            >
              <span className="att-num">{day.day}</span>
              <span className="att-status">
                {busyDay === day.date ? <Spinner size={10} /> : (
                  day.status === 'Not Marked' ? '—' : (
                    day.overtime_hours > 0
                      ? `${day.status.slice(0, 1)} ${day.overtime_hours}h${day.overtime_approved ? '*' : ''}`
                      : day.status.slice(0, 1)
                  )
                )}
              </span>
            </button>
          ))}
        </div>
      )}
      <div className="att-legend">
        <span><i className="att-dot present" /> Present</span>
        <span><i className="att-dot absent" /> Absent</span>
        <span><i className="att-dot unmarked" /> Not Marked</span>
        <span className="muted">Right-click a day to enter hours. OT above 8 hours is paid only when approved.</span>
      </div>

      <Modal open={!!editor} onClose={() => setEditor(null)} title={editor ? `Hours · ${fmtDate(editor.date)}` : ''}
        footer={<>
          <button className="btn btn-ghost" onClick={() => setEditor(null)}>Cancel</button>
          <button className="btn btn-primary" onClick={saveEditor} disabled={!!busyDay}>{busyDay ? <Spinner size={15} /> : 'Save hours'}</button>
        </>}>
        {editor && (
          <div className="form-grid">
            <Field label="Attendance">
              <select className="select" value={editor.status} onChange={(e) => setEditor({ ...editor, status: e.target.value })}>
                <option>Present</option>
                <option>Absent</option>
                <option>Not Marked</option>
              </select>
            </Field>
            <Field label="Hours worked" hint="Standard day is 8 hours">
              <input type="number" min="0" max="24" step="0.25" className="input" disabled={editor.status !== 'Present'}
                value={editor.status === 'Present' ? editor.hours_worked : ''}
                onChange={(e) => setEditor({ ...editor, hours_worked: e.target.value })} />
            </Field>
            <Field label="Overtime hours">
              <input className="input" readOnly value={editorOt || 0} />
            </Field>
            <Field label="OT pay">
              <input className="input" readOnly value={inr(editorOt * DEFAULT_OT_RATE)} />
            </Field>
            <label className="checkbox-row span-2">
              <input type="checkbox" checked={Boolean(editor.overtime_approved) && editorOt > 0} disabled={editorOt <= 0}
                onChange={(e) => setEditor({ ...editor, overtime_approved: e.target.checked })} />
              Approve overtime for payroll
            </label>
          </div>
        )}
      </Modal>
    </div>
  )
}
