import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronUp, RotateCcw, Save } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'

const SUPERVISOR_FIELDS = [
  { key: 'supervisor_name', label: 'Supervisor Name', required: true, placeholder: 'e.g. Papan Sarkar' },
  { key: 'scc_no', label: 'S.C.C. No.', required: true, placeholder: 'e.g. SCC02/2023/01184', numeric: true },
  { key: 'address', label: 'Address', required: true, placeholder: 'e.g. Dhaltitha, 24 Parganas (N)', multiline: true },
  { key: 'licence_valid', label: 'Licence Valid Up To', required: false, placeholder: 'DD.MM.YYYY (e.g. 28.07.2035)' },
]

const OVERRIDE_FIELDS = [
  { key: 'recipient_designation', label: 'Recipient designation' },
  { key: 'recipient_division', label: 'Division' },
  { key: 'recipient_location', label: 'Division location / city' },
  { key: 'memo_no', label: 'Memo No.' },
  { key: 'memo_date', label: 'Memo Date' },
  { key: 'po_no', label: 'P.O. No.' },
  { key: 'po_date', label: 'P.O. Date' },
  { key: 'engaged_against', label: 'Engaged Against / Contractor' },
]

const CONTENT_KEYS = ['salutation', 'declaration_body', 'closing_line']
const DEFAULT_SALUTATION = 'Dear Sir,'
const DEFAULT_CLOSING = 'This is for your kind information and taking necessary action, please.'
const DEFAULT_ENGAGED = 'I. S. Enterprise'
const DASH = '\u2013'

function autoContent(values) {
  const pick = (key) => {
    const value = String(values[key] ?? '').trim()
    if (value) return value
    if (key === 'engaged_against') return DEFAULT_ENGAGED
    return DASH
  }
  const body = `I, ${pick('supervisor_name')}, engaged against ${pick('engaged_against')} (holding supervisor licence S.C.C. No. ${pick('scc_no')} Valid Up To ${pick('licence_valid')}), hereby declare that the work as per the above-mentioned P.O. No. ${pick('po_no')} under ${pick('recipient_division')} has been executed under my direct supervision in accordance with W.B.S.E.D.C.L. norms and completed as per I.E. rules.`
  return {
    salutation: DEFAULT_SALUTATION,
    declaration_body: body,
    closing_line: DEFAULT_CLOSING,
  }
}

export default function DeclarationEditorModal({ orderId, orderNumber, onClose, onSaved, resumePreview }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [values, setValues] = useState({})
  const [editedContent, setEditedContent] = useState({})
  const [showOverrides, setShowOverrides] = useState(false)
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    setValues({ ...(res.effective || {}) })
    const overrides = res.overrides || {}
    const nextEdited = {}
    CONTENT_KEYS.forEach((key) => {
      if (Object.prototype.hasOwnProperty.call(overrides, key)) nextEdited[key] = true
    })
    setEditedContent(nextEdited)
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/declaration`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load Declaration editor.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  const setField = (key, value) => setValues((prev) => ({ ...prev, [key]: value }))

  const computedContent = autoContent(values)

  const setContentField = (key, value) => {
    setEditedContent((prev) => ({ ...prev, [key]: true }))
    setValues((prev) => ({ ...prev, [key]: value }))
  }

  const contentValue = (key) => (
    editedContent[key] ? (values[key] ?? '') : computedContent[key]
  )

  const payloadBody = () => {
    const out = {}
    SUPERVISOR_FIELDS.forEach(({ key }) => { out[key] = values[key] ?? '' })
    OVERRIDE_FIELDS.forEach(({ key }) => { out[key] = values[key] ?? '' })
    CONTENT_KEYS.forEach((key) => { out[key] = contentValue(key) })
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
      const res = await api.put(`/orders/${orderId}/declaration`, payloadBody())
      finish(res, 'Declaration changes saved')
    } catch (e) {
      toast.error(e.message || 'Unable to save Declaration changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/declaration`)
      finish(res, 'Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset Declaration')
    } finally {
      setSaving(false)
    }
  }

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current ? 'Saved values are used for Preview and Download.' : 'Enter supervisor details; save to apply.'}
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
      title="Edit Declaration"
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading Declaration details…</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Supervisor details</h4>
              <span className="smb-ed-count">Required for the declaration</span>
            </div>
            <div className="smb-ed-grid-2">
              {SUPERVISOR_FIELDS.map(({ key, label, required, placeholder, multiline, numeric }) => (
                <label key={key} className={`field ${multiline ? 'decl-ed-span' : ''}`.trim()}>
                  <span className="field-label">{label}{required ? <em>*</em> : null}</span>
                  {multiline ? (
                    <textarea
                      className="textarea smb-ed-office"
                      rows={2}
                      value={values[key] ?? ''}
                      placeholder={placeholder}
                      onChange={(e) => setField(key, e.target.value)}
                    />
                  ) : (
                    <input
                      className={`input ${numeric ? 'decl-ed-numeric' : ''}`.trim()}
                      value={values[key] ?? ''}
                      placeholder={placeholder}
                      onChange={(e) => setField(key, e.target.value)}
                    />
                  )}
                </label>
              ))}
            </div>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Declaration Content</h4>
              <span className="smb-ed-count">Editable wording for preview &amp; PDF</span>
            </div>
            <div className="smb-ed-grid-2">
              <label className="field decl-ed-span">
                <span className="field-label">Salutation</span>
                <input
                  className="input"
                  value={contentValue('salutation')}
                  placeholder={DEFAULT_SALUTATION}
                  onChange={(e) => setContentField('salutation', e.target.value)}
                />
              </label>
              <label className="field decl-ed-span">
                <span className="field-label">Declaration Body</span>
                <textarea
                  className="textarea smb-ed-office"
                  rows={5}
                  value={contentValue('declaration_body')}
                  placeholder="Declaration paragraph"
                  onChange={(e) => setContentField('declaration_body', e.target.value)}
                />
                <span className="field-hint">Leave untouched to auto-update from the fields above, or edit freely for custom wording.</span>
              </label>
              <label className="field decl-ed-span">
                <span className="field-label">Closing Line</span>
                <input
                  className="input"
                  value={contentValue('closing_line')}
                  placeholder={DEFAULT_CLOSING}
                  onChange={(e) => setContentField('closing_line', e.target.value)}
                />
              </label>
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
                <strong>Recipient &amp; Reference Overrides</strong>
                <small>Auto-fetched from the order: {auto.recipient_division || 'division'}, {auto.memo_no || 'memo'}, {auto.po_no || 'PO'}</small>
              </span>
              {showOverrides ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            </button>
            {showOverrides ? (
              <div className="smb-ed-grid-2 decl-ed-overrides">
                {OVERRIDE_FIELDS.map(({ key, label }) => (
                  <label key={key} className="field">
                    <span className="field-label">{label}</span>
                    <input
                      className="input"
                      value={values[key] ?? ''}
                      placeholder={auto[key] || 'Override value'}
                      onChange={(e) => setField(key, e.target.value)}
                    />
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
