import { useCallback, useEffect, useRef, useState } from 'react'
import { Plus, RotateCcw, Save, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'

function newId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

function inr(value) {
  if (value === null || value === undefined || value === '') return '\u2013'
  const num = Number(value)
  if (Number.isNaN(num)) return '\u2013'
  return num.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export default function AbstractEditorModal({ orderId, orderNumber, onClose, onSaved, resumePreview }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [caption, setCaption] = useState('')
  const [signatures, setSignatures] = useState([])
  const [confirmSig, setConfirmSig] = useState('')
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    setCaption(res.caption || '')
    setSignatures((res.signatures || []).map((s, idx) => ({
      id: String(s.id || `sig-${idx}`),
      caption: s.caption || '',
      designation: s.designation || '',
      office: s.office || '',
      custom: !!s.custom,
      base: String(s.id) === 'right',
    })))
    setConfirmSig('')
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/abstract`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load Abstract editor.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  const setSig = (id, key, value) => setSignatures((prev) => prev.map((s) => (s.id === id ? { ...s, [key]: value } : s)))

  const addSignature = () => {
    setSignatures((prev) => [...prev, {
      id: newId('sig'), caption: caption || '', designation: '', office: '', custom: true, base: false,
    }])
  }

  const removeSignature = (id) => {
    setSignatures((prev) => prev.filter((s) => s.id !== id))
    setConfirmSig('')
  }

  const payloadBody = () => ({
    caption: caption ?? '',
    signatures: signatures.map((s) => ({
      id: s.id,
      caption: s.caption ?? '',
      designation: s.designation ?? '',
      office: s.office ?? '',
    })),
  })

  const finish = (res, message) => {
    hydrate(res)
    savedRef.current = true
    toast.success(message)
    if (resumePreview && onSaved) onSaved()
  }

  const save = async () => {
    setSaving(true)
    try {
      const res = await api.put(`/orders/${orderId}/abstract`, payloadBody())
      finish(res, 'Abstract changes saved')
    } catch (e) {
      toast.error(e.message || 'Unable to save Abstract changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/abstract`)
      finish(res, 'Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset Abstract')
    } finally {
      setSaving(false)
    }
  }

  const totals = data?.totals || {}

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current ? 'Saved signature layout is used for Preview and Download.' : 'Edit the signature block(s); save to apply.'}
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

  return (
    <Modal
      open
      onClose={onClose}
      title="Edit Abstract"
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading Abstract content…</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Bill values (read-only)</h4>
              <span className="smb-ed-count">Auto-calculated from the order</span>
            </div>
            <div className="abstract-ed-totals">
              <div><span>Grand Total</span><strong>{inr(totals.work_total)}</strong></div>
              <div>
                <span>Add: CGST @ {totals.cgst_percent != null ? `${Number(totals.cgst_percent)}%` : '9%'}</span>
                <strong>{inr(totals.cgst_amount)}</strong>
              </div>
              <div>
                <span>Add: SGST @ {totals.sgst_percent != null ? `${Number(totals.sgst_percent)}%` : '9%'}</span>
                <strong>{inr(totals.sgst_amount)}</strong>
              </div>
              <div className="total"><span>Total Bill Value</span><strong>{inr(totals.bill_total)}</strong></div>
            </div>
            {totals.amount_in_words ? (
              <div className="abstract-ed-words">
                <span>Amount in words</span>
                <p>{totals.amount_in_words}</p>
              </div>
            ) : null}
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Signatory caption</h4>
            </div>
            <label className="field">
              <span className="field-label">Caption</span>
              <input
                className="input"
                value={caption}
                placeholder="e.g. (Signature of the bill certifying authority)"
                onChange={(e) => setCaption(e.target.value)}
              />
              {data?.auto_caption && data.auto_caption !== caption ? (
                <span className="field-hint">Order default: {data.auto_caption}</span>
              ) : null}
            </label>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Signature blocks</h4>
              <span className="smb-ed-count">{signatures.length} block{signatures.length === 1 ? '' : 's'}</span>
            </div>
            {signatures.length === 0 ? (
              <p className="small muted" style={{ marginBottom: 10 }}>
                No signature blocks. The PDF falls back to the default certifying authority signature.
              </p>
            ) : null}
            <div className="smb-ed-sigs">
              {signatures.map((sig, idx) => (
                <div key={sig.id} className="smb-ed-sig">
                  <div className="smb-ed-sig-head">
                    <strong>Block {idx + 1}{sig.base ? ' · default' : ''}{sig.custom ? ' · custom' : ''}</strong>
                    {confirmSig === sig.id ? (
                      <div className="smb-ed-sig-confirm">
                        <button type="button" className="btn btn-sm smb-ed-danger" onClick={() => removeSignature(sig.id)}>
                          Confirm remove
                        </button>
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConfirmSig('')}>
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        className="icon-btn smb-ed-del"
                        title={signatures.length === 1 ? 'At least one signature block is recommended' : 'Delete signature block'}
                        onClick={() => setConfirmSig(sig.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                  <label className="field">
                    <span className="field-label">Caption</span>
                    <input
                      className="input"
                      value={sig.caption}
                      placeholder={caption || '(Signature of the bill certifying authority)'}
                      onChange={(e) => setSig(sig.id, 'caption', e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">Designation</span>
                    <input
                      className="input"
                      value={sig.designation}
                      placeholder="e.g. A.E. & S.M."
                      onChange={(e) => setSig(sig.id, 'designation', e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">Office / Organization line</span>
                    <input
                      className="input"
                      value={sig.office}
                      placeholder="e.g. BASIRHAT CUSTOMER CARE CENTER WBSEDCL"
                      onChange={(e) => setSig(sig.id, 'office', e.target.value)}
                    />
                  </label>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={addSignature}>
              <Plus size={14} /> Add signatory block
            </button>
          </section>
        </div>
      )}
    </Modal>
  )
}
