import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, Plus, RotateCcw, Save, Trash2, X } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'

const TEXT_FIELDS = [
  ['kicker', 'Header kicker'],
  ['title', 'Document title'],
  ['po_label', 'Reference PO label'],
  ['section_title', 'Contract details heading'],
  ['verification_title', 'Signature block heading'],
]

function newId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

function dotDate(iso) {
  if (!iso) return ''
  const [y, m, d] = String(iso).split('-')
  return y && m && d ? `${d}.${m}.${y}` : ''
}

export default function SmbEditorModal({ orderId, orderNumber, onClose }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [texts, setTexts] = useState({})
  const [rows, setRows] = useState([])
  const [signatures, setSignatures] = useState([])
  const [measureDate, setMeasureDate] = useState('')
  const [measuredBy, setMeasuredBy] = useState('')
  const [confirmRow, setConfirmRow] = useState('')
  const [confirmSig, setConfirmSig] = useState('')
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    const nextTexts = {}
    ;(res.texts || []).forEach((t) => { nextTexts[t.key] = t.value || '' })
    setTexts(nextTexts)
    setRows((res.rows || []).map((r) => ({
      id: String(r.id),
      label: r.label || '',
      value: r.value || '',
      vendor_code: r.vendor_code || '',
      custom: !!r.custom,
    })))
    setSignatures((res.signatures || []).map((s, idx) => ({
      id: String(s.id || `sig-${idx}`),
      designation: s.designation || '',
      office: s.office || '',
      custom: !!s.custom,
    })))
    setMeasureDate(res.order?.measurement_date || '')
    setMeasuredBy(res.order?.measured_by || '')
    setConfirmRow('')
    setConfirmSig('')
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/smb-bill`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load SMB editor.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  const setText = (key, value) => setTexts((prev) => ({ ...prev, [key]: value }))
  const setRow = (id, key, value) => setRows((prev) => prev.map((r) => (r.id === id ? { ...r, [key]: value } : r)))
  const setSig = (id, key, value) => setSignatures((prev) => prev.map((s) => (s.id === id ? { ...s, [key]: value } : s)))

  const addRow = () => {
    setRows((prev) => [...prev, { id: newId('row'), label: '', value: '', vendor_code: '', custom: true }])
  }

  const moveRow = (id, dir) => {
    setRows((prev) => {
      const idx = prev.findIndex((r) => r.id === id)
      const swap = idx + dir
      if (idx < 0 || swap < 0 || swap >= prev.length) return prev
      const copy = [...prev]
      ;[copy[idx], copy[swap]] = [copy[swap], copy[idx]]
      return copy
    })
  }

  const removeRow = (id) => {
    setRows((prev) => prev.filter((r) => r.id !== id))
    setConfirmRow('')
  }

  const addSignature = () => {
    setSignatures((prev) => [...prev, { id: newId('sig'), designation: '', office: '', custom: true }])
  }

  const removeSignature = (id) => {
    setSignatures((prev) => prev.filter((s) => s.id !== id))
    setConfirmSig('')
  }

  const payloadBody = () => ({
    fields: { ...texts },
    measurement_date: measureDate || '',
    measured_by: measuredBy,
    rows: rows.map((r) => ({
      id: r.id,
      label: r.label ?? '',
      value: r.id === '8' ? dotDate(measureDate) : r.id === '9' ? measuredBy : (r.value ?? ''),
      ...(r.vendor_code !== undefined && r.vendor_code !== '' ? { vendor_code: r.vendor_code } : {}),
    })),
    signatures: signatures.map((s) => ({
      id: s.id,
      designation: s.designation ?? '',
      office: s.office ?? '',
    })),
  })

  const save = async () => {
    setSaving(true)
    try {
      const res = await api.put(`/orders/${orderId}/smb-bill`, payloadBody())
      hydrate(res)
      savedRef.current = true
      toast.success('SMB changes saved')
    } catch (e) {
      toast.error(e.message || 'Unable to save SMB changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/smb-bill`)
      hydrate(res)
      savedRef.current = true
      toast.success('Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset SMB')
    } finally {
      setSaving(false)
    }
  }

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current ? 'Saved custom SMB content is used for Preview and Download.' : 'Fill from the order record; save to apply.'}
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
      title="Edit SMB document"
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading SMB content…</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Measurement details</h4>
            </div>
            <div className="smb-ed-grid-2">
              <label className="field">
                <span className="field-label">Date of Measurement</span>
                <input
                  type="date"
                  className="input"
                  value={measureDate}
                  onChange={(e) => setMeasureDate(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Measurement Taken By</span>
                <input
                  className="input"
                  value={measuredBy}
                  placeholder="Name / designation"
                  onChange={(e) => setMeasuredBy(e.target.value)}
                />
              </label>
            </div>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Document title / header</h4>
            </div>
            <div className="smb-ed-grid-2">
              {TEXT_FIELDS.map(([key, label]) => (
                <label key={key} className="field">
                  <span className="field-label">{label}</span>
                  <input
                    className="input"
                    value={texts[key] ?? ''}
                    onChange={(e) => setText(key, e.target.value)}
                  />
                </label>
              ))}
            </div>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Numbered fields &amp; custom rows</h4>
              <span className="smb-ed-count">{rows.length} row{rows.length === 1 ? '' : 's'}</span>
            </div>
            <div className="smb-ed-rows">
              {rows.map((row, idx) => (
                <div key={row.id} className={`smb-ed-row ${row.custom ? 'custom' : ''} ${row.vendor_code ? 'has-vc' : ''}`.trim()}>
                  <span className="smb-ed-sl">{idx + 1}</span>
                  <input
                    className="input smb-ed-label-input"
                    value={row.label}
                    placeholder="Label"
                    onChange={(e) => setRow(row.id, 'label', e.target.value)}
                  />
                  <input
                    className="input smb-ed-value-input"
                    value={row.id === '8' ? dotDate(measureDate) : row.id === '9' ? measuredBy : row.value}
                    placeholder={row.id === '8' || row.id === '9' ? 'Set in Measurement details above' : 'Value'}
                    readOnly={row.id === '8' || row.id === '9'}
                    onChange={(e) => setRow(row.id, 'value', e.target.value)}
                  />
                  {row.vendor_code ? (
                    <input
                      className="input smb-ed-vc-input"
                      value={row.vendor_code}
                      placeholder="Vendor code"
                      onChange={(e) => setRow(row.id, 'vendor_code', e.target.value)}
                    />
                  ) : null}
                  <div className="smb-ed-row-actions">
                    <button type="button" className="icon-btn" title="Move up" disabled={idx === 0} onClick={() => moveRow(row.id, -1)}>
                      <ArrowUp size={14} />
                    </button>
                    <button type="button" className="icon-btn" title="Move down" disabled={idx === rows.length - 1} onClick={() => moveRow(row.id, 1)}>
                      <ArrowDown size={14} />
                    </button>
                    {confirmRow === row.id ? (
                      <>
                        <button type="button" className="btn btn-sm smb-ed-danger" onClick={() => removeRow(row.id)}>
                          Confirm remove
                        </button>
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConfirmRow('')}>
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button type="button" className="icon-btn smb-ed-del" title="Delete row" onClick={() => setConfirmRow(row.id)}>
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={addRow}>
              <Plus size={14} /> Add row
            </button>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Signature blocks</h4>
              <span className="smb-ed-count">{signatures.length} block{signatures.length === 1 ? '' : 's'}</span>
            </div>
            <div className="smb-ed-sigs">
              {signatures.map((sig, idx) => (
                <div key={sig.id} className="smb-ed-sig">
                  <div className="smb-ed-sig-head">
                    <strong>Block {idx + 1}{sig.custom ? ' · custom' : ''}</strong>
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
                      <button type="button" className="icon-btn smb-ed-del" title="Delete signature block" onClick={() => setConfirmSig(sig.id)}>
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                  <label className="field">
                    <span className="field-label">Designation</span>
                    <input
                      className="input"
                      value={sig.designation}
                      placeholder="e.g. JE-I"
                      onChange={(e) => setSig(sig.id, 'designation', e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">Office / Organization lines</span>
                    <textarea
                      className="textarea smb-ed-office"
                      rows={2}
                      value={sig.office}
                      placeholder={'OFFICE NAME\nWBSEDCL'}
                      onChange={(e) => setSig(sig.id, 'office', e.target.value)}
                    />
                  </label>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={addSignature}>
              <Plus size={14} /> Add signature block
            </button>
          </section>
        </div>
      )}
    </Modal>
  )
}
