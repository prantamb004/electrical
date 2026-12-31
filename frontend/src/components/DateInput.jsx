import { useEffect, useMemo, useRef, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { formatDateDDMMYYYY, maskDateInput, parseDDMMYYYYToISO, todayISO } from '../utils'

const WEEKDAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

const pad2 = (n) => String(n).padStart(2, '0')
const toIso = (y, m, d) => `${y}-${pad2(m)}-${pad2(d)}`
const parseIso = (iso) => {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || '').trim())
  if (!match) return null
  return { y: Number(match[1]), m: Number(match[2]), d: Number(match[3]) }
}

function monthMatrix(year, month) {
  const first = new Date(year, month - 1, 1)
  const offset = (first.getDay() + 6) % 7
  const start = new Date(year, month - 1, 1 - offset)
  const cells = []
  for (let i = 0; i < 42; i += 1) {
    const dt = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    cells.push({
      iso: toIso(dt.getFullYear(), dt.getMonth() + 1, dt.getDate()),
      day: dt.getDate(),
      inMonth: dt.getMonth() + 1 === month && dt.getFullYear() === year,
    })
  }
  return cells
}

export default function DateInput({
  value,
  onChange,
  className = 'input',
  placeholder = 'DD-MM-YYYY',
  disabled = false,
  readOnly = false,
  style,
  title,
  invalid = false,
  clearable = true,
  onBlur,
  onFocus,
  'aria-label': ariaLabel,
  ...rest
}) {
  const isoValue = useMemo(() => {
    if (!value) return ''
    if (/^\d{4}-\d{2}-\d{2}/.test(String(value))) return String(value).slice(0, 10)
    const parsed = parseDDMMYYYYToISO(value)
    return parsed || ''
  }, [value])

  const [text, setText] = useState(() => formatDateDDMMYYYY(isoValue))
  const [editing, setEditing] = useState(false)
  const [open, setOpen] = useState(false)
  const [view, setView] = useState(() => {
    const base = parseIso(isoValue) || parseIso(todayISO())
    return { y: base.y, m: base.m }
  })
  const wrapRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    if (!editing) setText(formatDateDDMMYYYY(isoValue))
  }, [isoValue, editing])

  useEffect(() => {
    if (!open) return undefined
    const base = parseIso(isoValue) || parseIso(todayISO())
    setView({ y: base.y, m: base.m })
    const onDocDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDocDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDocDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, isoValue])

  const validationError = text.trim() !== '' && !parseDDMMYYYYToISO(text)

  const commitText = (raw) => {
    const next = maskDateInput(raw)
    setText(next)
    if (!next) {
      if (onChange) onChange('')
      return
    }
    const parsed = parseDDMMYYYYToISO(next)
    if (parsed) {
      if (onChange) onChange(parsed)
      setView({ y: Number(parsed.slice(0, 4)), m: Number(parsed.slice(5, 7)) })
    }
  }

  const handleBlur = (e) => {
    setEditing(false)
    if (text.trim() && !parseDDMMYYYYToISO(text)) {
      setText(formatDateDDMMYYYY(isoValue))
    } else if (text.trim() !== formatDateDDMMYYYY(isoValue)) {
      const parsed = parseDDMMYYYYToISO(text)
      if (parsed && onChange) onChange(parsed)
      setText(formatDateDDMMYYYY(parsed || isoValue))
    }
    if (onBlur) onBlur(e)
  }

  const pick = (iso) => {
    setText(formatDateDDMMYYYY(iso))
    if (onChange) onChange(iso)
    setOpen(false)
  }

  const shiftMonth = (delta) => {
    setView((prev) => {
      const dt = new Date(prev.y, prev.m - 1 + delta, 1)
      return { y: dt.getFullYear(), m: dt.getMonth() + 1 }
    })
  }

  const cells = useMemo(() => monthMatrix(view.y, view.m), [view.y, view.m])
  const today = todayISO()
  const isInvalid = invalid || validationError

  return (
    <span className="date-input-wrap" ref={wrapRef} style={style}>
      <input
        ref={inputRef}
        type="text"
        inputMode="numeric"
        className={`${className} date-input-field${isInvalid ? ' invalid' : ''}`}
        value={text}
        placeholder={placeholder}
        disabled={disabled}
        readOnly={readOnly}
        title={title}
        aria-label={ariaLabel}
        onMouseDown={(e) => {
          if (disabled || readOnly) return
          if (e.target === inputRef.current) {
            setOpen(true)
          }
        }}
        onFocus={(e) => {
          if (readOnly || disabled) return
          setEditing(true)
          if (onFocus) onFocus(e)
        }}
        onBlur={handleBlur}
        onChange={(e) => commitText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') setOpen(false)
          if (e.key === 'Enter') {
            setOpen(false)
            inputRef.current?.blur()
          }
        }}
        {...rest}
      />
      {!readOnly && !disabled && (
        <button
          type="button"
          className="date-input-btn"
          tabIndex={-1}
          aria-label="Open calendar"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => setOpen((prev) => !prev)}
        >
          <CalendarDays size={15} />
        </button>
      )}
      {clearable && !disabled && !readOnly && isoValue && (
        <button
          type="button"
          className="date-input-clear"
          tabIndex={-1}
          aria-label="Clear date"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            setText('')
            if (onChange) onChange('')
          }}
        >
          ×
        </button>
      )}
      {open && !disabled && !readOnly && (
        <div className="date-input-pop" role="dialog" aria-label="Choose date">
          <div className="date-input-pop-head">
            <button type="button" className="date-input-nav" aria-label="Previous month" onClick={() => shiftMonth(-1)}>
              <ChevronLeft size={16} />
            </button>
            <strong>{MONTHS[view.m - 1]} {view.y}</strong>
            <button type="button" className="date-input-nav" aria-label="Next month" onClick={() => shiftMonth(1)}>
              <ChevronRight size={16} />
            </button>
          </div>
          <div className="date-input-grid date-input-weekdays">
            {WEEKDAYS.map((w) => <span key={w}>{w}</span>)}
          </div>
          <div className="date-input-grid">
            {cells.map((c) => (
              <button
                type="button"
                key={c.iso}
                className={`date-input-day${c.iso === isoValue ? ' selected' : ''}${c.iso === today ? ' today' : ''}${c.inMonth ? '' : ' muted'}`}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(c.iso)}
              >
                {c.day}
              </button>
            ))}
          </div>
          <div className="date-input-pop-foot">
            <button type="button" className="date-input-today" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(today)}>
              Today
            </button>
            <span>DD-MM-YYYY</span>
          </div>
        </div>
      )}
    </span>
  )
}
