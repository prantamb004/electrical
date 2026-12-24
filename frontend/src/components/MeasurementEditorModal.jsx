import { useCallback, useEffect, useRef, useState } from 'react'
import { RotateCcw, Save } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'

const BLOCK_LABELS = {
  left: 'Left \u00b7 Agency accepting Measurement',
  right: 'Right \u00b7 Engineer undertaking Measurement',
  middle: 'Middle \u00b7 S.A.E. / Divisional Manager (optional)',
}

const BLOCK_HINTS = {
  left: 'Auto-fetched agency / contractor name. Enter any override to change it in the PDF.',
  right: 'Office / CCC / supply is auto-filled from the order and can be overridden.',
  middle: 'Shown only when the middle signature box toggle is enabled.',
}

function BlockEditor({ id, block, auto, onChange }) {
  const set = (key, value) => onChange(id, key, value)
  return (
    <section className="smb-ed-section">
      <div className="smb-ed-head">
        <h4>{BLOCK_LABELS[id] || id}</h4>
        <span className="smb-ed-count">Order default: {BLOCK_HINTS[id]}</span>
      </div>
      <div className="smb-ed-grid-2">
        <label className="field">
          <span className="field-label">Caption</span>
          <input
            className="input"
            value={block.caption ?? ''}
            placeholder={auto?.caption || ''}
            onChange={(e) => set('caption', e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">Organization</span>
          <input
            className="input"
            value={block.org ?? ''}
            placeholder={auto?.org || ''}
            onChange={(e) => set('org', e.target.value)}
          />
        </label>
        {id === 'left' ? (
          <label className="field">
            <span className="field-label">Signatory name (optional)</span>
            <input
              className="input"
              value={block.name ?? ''}
              placeholder="Blank by default"
              onChange={(e) => set('name', e.target.value)}
            />
          </label>
        ) : (
          <>
            <label className="field">
              <span className="field-label">Designation</span>
              <input
                className="input"
                value={block.designation ?? ''}
                placeholder={auto?.designation || ''}
                onChange={(e) => set('designation', e.target.value)}
              />
            </label>
            <label className="field">
              <span className="field-label">{id === 'middle' ? 'Office line' : 'Office / CCC / Supply'}</span>
              <input
                className="input"
                value={block.office ?? ''}
                placeholder={auto?.office || ''}
                onChange={(e) => set('office', e.target.value)}
              />
            </label>
            <label className="field">
              <span className="field-label">Signatory name (optional)</span>
              <input
                className="input"
                value={block.name ?? ''}
                placeholder="Blank by default"
                onChange={(e) => set('name', e.target.value)}
              />
            </label>
          </>
        )}
        <label className="field dom-ed-check">
          <input
            type="checkbox"
            checked={Boolean(block.date_line)}
            onChange={(e) => set('date_line', e.target.checked)}
          />
          <span>Show date line (Date: ________)</span>
        </label>
      </div>
    </section>
  )
}

export default function MeasurementEditorModal({ orderId, orderNumber, onClose, onSaved, resumePreview }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [showMiddle, setShowMiddle] = useState(false)
  const [signatures, setSignatures] = useState({ left: {}, right: {}, middle: {} })
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    const eff = res.effective || {}
    setShowMiddle(Boolean(eff.show_middle))
    const sigs = eff.signatures || {}
    setSignatures({
      left: { ...(sigs.left || {}) },
      right: { ...(sigs.right || {}) },
      middle: { ...(sigs.middle || {}) },
    })
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/measurement`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load Details of Measurement editor.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  const setSig = (id, key, value) => {
    setSignatures((prev) => ({ ...prev, [id]: { ...(prev[id] || {}), [key]: value } }))
  }

  const payloadBody = () => ({
    show_middle: showMiddle,
    signatures: {
      left: { ...signatures.left },
      right: { ...signatures.right },
      middle: { ...signatures.middle },
    },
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
      const res = await api.put(`/orders/${orderId}/measurement`, payloadBody())
      finish(res, 'Signature changes saved')
    } catch (e) {
      toast.error(e.message || 'Unable to save signature changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/measurement`)
      finish(res, 'Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset signature blocks')
    } finally {
      setSaving(false)
    }
  }

  const auto = data?.auto || {}
  const autoSigs = auto.signatures || {}

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current
          ? 'Saved signature blocks are used for Preview and Download.'
          : 'Edit either signature block; save to apply.'}
      </span>
      <button type="button" className="btn btn-ghost" onClick={onClose}>Close</button>
      <button type="button" className="btn btn-ghost" onClick={resetAll} disabled={saving || loading}>
        {saving ? <Spinner size={15} /> : <RotateCcw size={15} />} Reset to default
      </button>
      <button type="button" className="btn btn-primary" onClick={save} disabled={saving || loading}>
        {saving ? <Spinner size={15} /> : <Save size={15} />} Save signature edits
      </button>
    </>
  )

  return (
    <Modal
      open
      onClose={onClose}
      title="Edit Measurement Signatures"
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading signature defaults\u2026</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Signing blocks</h4>
              <span className="smb-ed-count">Order-derived defaults stay the single source of truth</span>
            </div>
            <label className="field dom-ed-check">
              <input
                type="checkbox"
                checked={showMiddle}
                onChange={(e) => setShowMiddle(e.target.checked)}
              />
              <span>Show a 3rd middle signature box (S.A.E. / Divisional Manager)</span>
            </label>
          </section>

          <BlockEditor id="left" block={signatures.left || {}} auto={autoSigs.left} onChange={setSig} />
          <BlockEditor id="right" block={signatures.right || {}} auto={autoSigs.right} onChange={setSig} />
          {showMiddle ? (
            <BlockEditor id="middle" block={signatures.middle || {}} auto={autoSigs.middle} onChange={setSig} />
          ) : null}
        </div>
      )}
    </Modal>
  )
}
