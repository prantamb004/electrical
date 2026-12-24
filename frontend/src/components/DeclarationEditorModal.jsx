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

export default function DeclarationEditorModal({ orderId, orderNumber, onClose, onSaved, resumePreview }) {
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

  const payloadBody = () => {
    const out = {}
    SUPERVISOR_FIELDS.forEach(({ key }) => { out[key] = values[key] ?? '' })
    OVERRIDE_FIELDS.forEach(({ key }) => { out[key] = values[key] ?? '' })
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
