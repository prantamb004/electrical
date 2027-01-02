import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronUp, RotateCcw, Save } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'
import DateInput from './DateInput'

const RECIPIENT_FIELDS = [
  { key: 'recipient_designation', label: 'Recipient designation' },
  { key: 'recipient_division', label: 'Division' },
  { key: 'recipient_location', label: 'Division location / city' },
  { key: 'through_line', label: 'Through line' },
]

const REFERENCE_FIELDS = [
  { key: 'memo_no', label: 'Memo No.' },
  { key: 'memo_date', label: 'Memo Date', date: true },
  { key: 'po_no', label: 'P.O. No.' },
  { key: 'po_date', label: 'P.O. Date', date: true },
]

const SCHEDULE_FIELDS = [
  { key: 'commencement_date', label: 'Commencement Date', date: true },
  { key: 'completion_date', label: 'Completion Date', date: true },
]

const SIGNATORY_FIELDS = [
  { key: 'signatory_name', label: 'Signatory name' },
]

const PAGE_MODES = [
  { value: 'both', label: 'Both Pages' },
  { value: 'page1', label: 'Page 1 only' },
  { value: 'page2', label: 'Page 2 only' },
]

const DOC_CONFIG = {
  guarantee: {
    slug: 'guarantee',
    title: 'Edit Guarantee Certificate',
    orderFields: [...RECIPIENT_FIELDS, ...REFERENCE_FIELDS, ...SIGNATORY_FIELDS],
    content: [
      { key: 'subject', label: 'Subject', multiline: true, rows: 2 },
      { key: 'salutation', label: 'Salutation' },
      { key: 'guarantee_period', label: 'Guarantee period', hint: 'e.g. twelve (12) months' },
      { key: 'body_1', label: 'Body paragraph 1', multiline: true, rows: 4 },
      { key: 'body_2', label: 'Body paragraph 2', multiline: true, rows: 4 },
      { key: 'body_3', label: 'Body paragraph 3', multiline: true, rows: 2 },
      { key: 'closing_line', label: 'Closing line' },
      { key: 'sign_off', label: 'Sign-off' },
    ],
  },
  labour: {
    slug: 'labour-declaration',
    title: 'Edit Labour Declaration',
    orderFields: [...RECIPIENT_FIELDS, ...REFERENCE_FIELDS, ...SIGNATORY_FIELDS],
    content: [
      { key: 'subject', label: 'Subject', multiline: true, rows: 2 },
      { key: 'salutation', label: 'Salutation' },
      { key: 'max_labourers', label: 'Maximum labourers', number: true },
      { key: 'declaration_body', label: 'Declaration body', multiline: true, rows: 5 },
      { key: 'submission_line', label: 'Submission line', multiline: true, rows: 2 },
      { key: 'closing_line', label: 'Closing line' },
      { key: 'sign_off', label: 'Sign-off' },
    ],
  },
  completion: {
    slug: 'completion-report',
    title: 'Edit Completion Report',
    orderFields: [
      ...RECIPIENT_FIELDS, ...REFERENCE_FIELDS, ...SCHEDULE_FIELDS,
      { key: 'work_name', label: 'Work name' },
      ...SIGNATORY_FIELDS,
    ],
    content: [
      { key: 'subject', label: 'Subject', multiline: true, rows: 2 },
      { key: 'salutation', label: 'Salutation' },
      { key: 'body_1', label: 'Body paragraph 1', multiline: true, rows: 4 },
      { key: 'body_2', label: 'Body paragraph 2', multiline: true, rows: 3 },
      { key: 'closing_line', label: 'Closing line' },
      { key: 'sign_off', label: 'Sign-off' },
    ],
  },
  handover: {
    slug: 'handover-letter',
    title: 'Edit Handover Letter',
    orderFields: [
      ...RECIPIENT_FIELDS, ...REFERENCE_FIELDS, ...SCHEDULE_FIELDS,
      { key: 'work_name', label: 'Work name' },
      { key: 'p1_designation', label: 'Page 1 recipient designation' },
      { key: 'p1_division', label: 'Page 1 division' },
      { key: 'p1_location', label: 'Page 1 location / city' },
      ...SIGNATORY_FIELDS,
    ],
    content: [
      { key: 'page_mode', label: 'Pages to include', pageMode: true },
      { key: 'p1_subject', label: 'Page 1 subject', multiline: true, rows: 2 },
      { key: 'p1_salutation', label: 'Page 1 salutation' },
      { key: 'p1_body_1', label: 'Page 1 body paragraph 1', multiline: true, rows: 4 },
      { key: 'p1_body_2', label: 'Page 1 body paragraph 2', multiline: true, rows: 3 },
      { key: 'p1_closing_line', label: 'Page 1 closing line' },
      { key: 'p1_sign_off', label: 'Page 1 sign-off' },
      { key: 'p2_subject', label: 'Page 2 subject', multiline: true, rows: 2 },
      { key: 'p2_salutation', label: 'Page 2 salutation' },
      { key: 'p2_body_1', label: 'Page 2 body paragraph 1', multiline: true, rows: 3 },
      { key: 'p2_body_2', label: 'Page 2 body paragraph 2', multiline: true, rows: 4 },
      { key: 'p2_body_3', label: 'Page 2 body paragraph 3', multiline: true, rows: 2 },
      { key: 'p2_closing_line', label: 'Page 2 closing line' },
      { key: 'p2_sign_off', label: 'Page 2 sign-off' },
    ],
  },
}

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten',
  'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen']
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']

function numberWords(value) {
  const number = Number.parseInt(String(value ?? '').trim(), 10)
  if (!Number.isFinite(number) || number <= 0) return 'Zero'
  if (number < 20) return ONES[number]
  if (number < 100) {
    const tens = Math.floor(number / 10)
    const ones = number % 10
    return TENS[tens] + (ones ? ` ${ONES[ones]}` : '')
  }
  return String(number)
}

function countWords(value) {
  const number = Number.parseInt(String(value ?? '').trim(), 10)
  if (!Number.isFinite(number) || number <= 0) return 'Zero (00)'
  if (number > 99) return String(number)
  return `${numberWords(number)} (${String(number).padStart(2, '0')})`
}

function autoGrow(el) {
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${el.scrollHeight + 4}px`
}

function GrowTextarea({ value, onChange, rows = 3, placeholder }) {
  const ref = useRef(null)
  useEffect(() => { autoGrow(ref.current) }, [value])
  return (
    <textarea
      ref={ref}
      className="textarea smb-ed-office"
      rows={rows}
      value={value ?? ''}
      placeholder={placeholder}
      onChange={(e) => { autoGrow(e.target); onChange(e.target.value) }}
    />
  )
}

export default function LetterEditorModal({ doc, orderId, orderNumber, onClose, onSaved, resumePreview }) {
  const config = DOC_CONFIG[doc]
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [values, setValues] = useState({})
  const [showOverrides, setShowOverrides] = useState(false)
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    setValues({ ...(res.effective || {}) })
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/${config.slug}`)
      hydrate(res)
    } catch (e) {
      setError(e.message || `Unable to load ${config.title.replace('Edit ', '')} editor.`)
    } finally {
      setLoading(false)
    }
  }, [orderId, config.slug, config.title])

  useEffect(() => { load() }, [load])

  const setField = (key, value) => setValues((prev) => ({ ...prev, [key]: value }))

  const payloadBody = () => {
    const out = {}
    config.orderFields.forEach(({ key }) => { out[key] = values[key] ?? '' })
    config.content.forEach(({ key }) => { out[key] = values[key] ?? '' })
    return out
  }

  const finish = (res, message) => {
    hydrate(res)
    savedRef.current = true
    toast.success(message)
    if (resumePreview && onSaved) onSaved()
  }

  const save = async () => {
    setSaving(true)
    try {
      const res = await api.put(`/orders/${orderId}/${config.slug}`, payloadBody())
      finish(res, `${config.title.replace('Edit ', '')} changes saved`)
    } catch (e) {
      toast.error(e.message || 'Unable to save changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/${config.slug}`)
      finish(res, 'Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset document')
    } finally {
      setSaving(false)
    }
  }

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current ? 'Saved values are used for Preview and Download.' : 'Review details; save to apply.'}
      </span>
      <button type="button" className="btn btn-ghost" onClick={onClose}>Close</button>
      <button type="button" className="btn btn-ghost" onClick={resetAll} disabled={saving || loading}>
        {saving ? <Spinner size={15} /> : <RotateCcw size={15} />} Reset to order defaults
      </button>
      <button type="button" className="btn btn-primary" onClick={save} disabled={saving || loading}>
        {saving ? <Spinner size={15} /> : <Save size={15} />} Save changes
      </button>
    </>
  )

  const auto = data?.auto || {}

  return (
    <Modal
      open
      onClose={onClose}
      title={config.title}
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading document details…</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Document content</h4>
              <span className="smb-ed-count">Editable wording for preview &amp; PDF</span>
            </div>
            <div className="smb-ed-grid-2">
              {config.content.map(({ key, label, multiline, rows, hint, number, pageMode }) => {
                const span = multiline || pageMode || key === 'declaration_body' ? 'decl-ed-span' : ''
                const extraHint = number && key === 'max_labourers'
                  ? `In words: ${countWords(values[key])}`
                  : hint
                return (
                  <label key={key} className={`field ${span}`.trim()}>
                    <span className="field-label">{label}</span>
                    {pageMode ? (
                      <div className="letter-page-mode" role="group" aria-label={label}>
                        {PAGE_MODES.map((mode) => (
                          <button
                            key={mode.value}
                            type="button"
                            className={`btn ${String(values[key] ?? 'both') === mode.value ? 'btn-primary' : 'btn-ghost'}`}
                            onClick={() => setField(key, mode.value)}
                          >
                            {mode.label}
                          </button>
                        ))}
                      </div>
                    ) : multiline ? (
                      <GrowTextarea
                        value={values[key] ?? ''}
                        rows={rows || 3}
                        placeholder={label}
                        onChange={(value) => setField(key, value)}
                      />
                    ) : (
                      <input
                        className={`input ${number ? 'decl-ed-numeric' : ''}`.trim()}
                        type={number ? 'number' : 'text'}
                        min={number ? 0 : undefined}
                        value={values[key] ?? ''}
                        placeholder={label}
                        onChange={(e) => setField(key, e.target.value)}
                      />
                    )}
                    {extraHint ? <span className="field-hint">{extraHint}</span> : null}
                  </label>
                )
              })}
            </div>
          </section>

          <section className="smb-ed-section">
            <button
              type="button"
              className="decl-ed-toggle"
              onClick={() => setShowOverrides((v) => !v)}
              aria-expanded={showOverrides}
            >
              <span>
                <strong>Recipient &amp; Reference Details</strong>
                <small>Auto-fetched from the order: {auto.recipient_division || 'division'}, {auto.memo_no || 'memo'}, {auto.po_no || 'PO'}</small>
              </span>
              {showOverrides ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            </button>
            {showOverrides ? (
              <div className="smb-ed-grid-2 decl-ed-overrides">
                {config.orderFields.map(({ key, label, date }) => (
                  <label key={key} className="field">
                    <span className="field-label">{label}</span>
                    {date ? (
                      <DateInput
                        value={values[key] ?? ''}
                        onChange={(value) => setField(key, value)}
                      />
                    ) : (
                      <input
                        className="input"
                        value={values[key] ?? ''}
                        placeholder={auto[key] || 'Override value'}
                        onChange={(e) => setField(key, e.target.value)}
                      />
                    )}
                    <span className="field-hint">Order value: {auto[key] || '\u2013'}</span>
                  </label>
                ))}
              </div>
            ) : null}
          </section>
        </div>
      )}
    </Modal>
  )
}
