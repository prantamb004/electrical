import { useCallback, useEffect, useRef, useState } from 'react'
import { Plus, RotateCcw, Save, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Modal, Spinner } from './ui'

function newId(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

const INTRO_FIELDS = [
  { key: 'eyebrow', label: 'Eyebrow text' },
  { key: 'title', label: 'Document title' },
  { key: 'badge_label', label: 'Badge label' },
  { key: 'badge_value', label: 'Badge value' },
  { key: 'subhead', label: 'Certified-that heading' },
  { key: 'completion_date', label: 'Completion date', placeholder: 'DD.MM.YYYY' },
]

const KIND_TAGS = {
  text: 'Clause',
  completion: 'Clause + completion date pill',
  sirn: 'Clause + SIRN table',
  srn: 'Clause + SRN table',
}

export default function CertificateEditorModal({ orderId, orderNumber, onClose, onSaved, resumePreview }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [intro, setIntro] = useState({})
  const [clauses, setClauses] = useState([])
  const [sins, setSins] = useState([])
  const [srns, setSrns] = useState([])
  const [signatures, setSignatures] = useState([])
  const [confirmClause, setConfirmClause] = useState('')
  const [confirmSig, setConfirmSig] = useState('')
  const savedRef = useRef(false)

  const hydrate = (res) => {
    setData(res)
    const eff = res.effective || {}
    const nextIntro = {}
    INTRO_FIELDS.forEach(({ key }) => { nextIntro[key] = eff[key] ?? '' })
    setIntro(nextIntro)
    setClauses((eff.clauses || []).map((c, idx) => ({
      id: String(c.id || idx + 1),
      kind: c.kind || 'text',
      text: c.text || '',
    })))
    setSins((eff.sins || []).map((r, idx) => ({
      id: newId(`sin-${idx}`),
      number: r.number || '',
      date: r.date || '',
    })))
    setSrns((eff.srns || []).map((r, idx) => ({
      id: newId(`srn-${idx}`),
      number: r.number || '',
      date: r.date || '',
    })))
    setSignatures((eff.signatures || []).map((s, idx) => ({
      id: String(s.id || `sig-${idx}`),
      caption: s.caption || '',
      designation: s.designation || '',
      office: s.office || '',
      base: ['left', 'right'].includes(String(s.id)),
    })))
    setConfirmClause('')
    setConfirmSig('')
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/certificate`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load Certificate editor.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  const setIntroField = (key, value) => setIntro((prev) => ({ ...prev, [key]: value }))

  const setClauseText = (id, value) => setClauses((prev) => prev.map((c) => (c.id === id ? { ...c, text: value } : c)))
  const addClause = () => {
    setClauses((prev) => [...prev, { id: newId('cl'), kind: 'text', text: '' }])
  }
  const removeClause = (id) => {
    setClauses((prev) => prev.filter((c) => c.id !== id))
    setConfirmClause('')
  }

  const setNote = (setter, id, key, value) => {
    setter((prev) => prev.map((r) => (r.id === id ? { ...r, [key]: value } : r)))
  }
  const addNote = (setter, prefix) => {
    setter((prev) => [...prev, { id: newId(prefix), number: '', date: '' }])
  }
  const removeNote = (setter, id) => {
    setter((prev) => prev.filter((r) => r.id !== id))
  }

  const setSig = (id, key, value) => {
    setSignatures((prev) => prev.map((s) => (s.id === id ? { ...s, [key]: value } : s)))
  }
  const addSignature = () => {
    setSignatures((prev) => [...prev, {
      id: newId('sig'), caption: '', designation: '', office: '', base: false,
    }])
  }
  const removeSignature = (id) => {
    setSignatures((prev) => prev.filter((s) => s.id !== id))
    setConfirmSig('')
  }

  const payloadBody = () => ({
    ...intro,
    clauses: clauses.map((c, idx) => ({
      id: String(idx + 1),
      kind: c.kind || 'text',
      text: c.text ?? '',
    })),
    sins: sins.map((r) => ({ number: r.number ?? '', date: r.date ?? '' })),
    srns: srns.map((r) => ({ number: r.number ?? '', date: r.date ?? '' })),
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
      const res = await api.put(`/orders/${orderId}/certificate`, payloadBody())
      finish(res, 'Certificate changes saved')
    } catch (e) {
      toast.error(e.message || 'Unable to save Certificate changes')
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/certificate`)
      finish(res, 'Reset to order defaults')
    } catch (e) {
      toast.error(e.message || 'Unable to reset Certificate')
    } finally {
      setSaving(false)
    }
  }

  const auto = data?.auto || {}

  const footer = (
    <>
      <span className="smb-ed-note">
        {data?.saved || savedRef.current ? 'Saved values are used for Preview and Download.' : 'Edit the clauses, notes or signatories; save to apply.'}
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
      title="Edit Certificate"
      subtitle={orderNumber || `order-${orderId}`}
      size="xl"
      className="smb-editor-modal"
      footer={footer}
    >
      {loading ? (
        <div className="smb-ed-loading"><Spinner size={22} /><span>Loading Certificate content…</span></div>
      ) : error ? (
        <div className="alert alert-danger">{error}</div>
      ) : (
        <div className="smb-ed">
          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Header &amp; labels</h4>
              <span className="smb-ed-count">Auto-fetched defaults: {auto.badge_label || '\u2013'}{auto.badge_value ? ` · ${auto.badge_value}` : ''}</span>
            </div>
            <div className="smb-ed-grid-2">
              {INTRO_FIELDS.map(({ key, label, placeholder }) => (
                <label key={key} className="field">
                  <span className="field-label">{label}</span>
                  <input
                    className="input"
                    value={intro[key] ?? ''}
                    placeholder={placeholder || auto[key] || ''}
                    onChange={(e) => setIntroField(key, e.target.value)}
                  />
                  {auto[key] && auto[key] !== intro[key] ? (
                    <span className="field-hint">Order default: {auto[key]}</span>
                  ) : null}
                </label>
              ))}
            </div>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Certified clauses</h4>
              <span className="smb-ed-count">{clauses.length} clause{clauses.length === 1 ? '' : 's'}</span>
            </div>
            <div className="smb-ed-rows">
              {clauses.map((clause, idx) => (
                <div key={clause.id} className="cert-ed-clause">
                  <span className="smb-ed-sl">{String(idx + 1).padStart(2, '0')}</span>
                  <div className="cert-ed-clause-body">
                    <span className="cert-ed-kind">{KIND_TAGS[clause.kind] || 'Clause'}</span>
                    <textarea
                      className="textarea cert-ed-text"
                      rows={2}
                      value={clause.text}
                      placeholder="Clause text"
                      onChange={(e) => setClauseText(clause.id, e.target.value)}
                    />
                  </div>
                  {confirmClause === clause.id ? (
                    <div className="smb-ed-sig-confirm">
                      <button type="button" className="btn btn-sm smb-ed-danger" onClick={() => removeClause(clause.id)}>
                        Confirm
                      </button>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConfirmClause('')}>
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="icon-btn smb-ed-del"
                      title="Delete clause (remaining clauses renumber automatically)"
                      onClick={() => setConfirmClause(clause.id)}
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={addClause}>
              <Plus size={14} /> Add clause
            </button>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>SIRN rows</h4>
              <span className="smb-ed-count">{sins.length} row{sins.length === 1 ? '' : 's'}</span>
            </div>
            {sins.length === 0 ? (
              <p className="small muted" style={{ marginBottom: 10 }}>
                No SIRN rows. Clause 9 shows a dash placeholder in the PDF.
              </p>
            ) : null}
            <div className="smb-ed-rows">
              {sins.map((row, idx) => (
                <div key={row.id} className="cert-ed-note-row">
                  <span className="smb-ed-sl">{idx + 1}</span>
                  <input
                    className="input"
                    value={row.number}
                    placeholder="SIRN number"
                    onChange={(e) => setNote(setSins, row.id, 'number', e.target.value)}
                  />
                  <input
                    className="input decl-ed-numeric"
                    value={row.date}
                    placeholder="DD.MM.YYYY"
                    onChange={(e) => setNote(setSins, row.id, 'date', e.target.value)}
                  />
                  <button type="button" className="icon-btn smb-ed-del" title="Delete SIRN row" onClick={() => removeNote(setSins, row.id)}>
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={() => addNote(setSins, 'sin')}>
              <Plus size={14} /> Add SIRN row
            </button>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>SRN rows</h4>
              <span className="smb-ed-count">{srns.length} row{srns.length === 1 ? '' : 's'}</span>
            </div>
            {srns.length === 0 ? (
              <p className="small muted" style={{ marginBottom: 10 }}>
                No SRN rows. Clause 10 shows a dash placeholder in the PDF.
              </p>
            ) : null}
            <div className="smb-ed-rows">
              {srns.map((row, idx) => (
                <div key={row.id} className="cert-ed-note-row">
                  <span className="smb-ed-sl">{idx + 1}</span>
                  <input
                    className="input"
                    value={row.number}
                    placeholder="SRN number"
                    onChange={(e) => setNote(setSrns, row.id, 'number', e.target.value)}
                  />
                  <input
                    className="input decl-ed-numeric"
                    value={row.date}
                    placeholder="DD.MM.YYYY"
                    onChange={(e) => setNote(setSrns, row.id, 'date', e.target.value)}
                  />
                  <button type="button" className="icon-btn smb-ed-del" title="Delete SRN row" onClick={() => removeNote(setSrns, row.id)}>
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={() => addNote(setSrns, 'srn')}>
              <Plus size={14} /> Add SRN row
            </button>
          </section>

          <section className="smb-ed-section">
            <div className="smb-ed-head">
              <h4>Signature blocks</h4>
              <span className="smb-ed-count">{signatures.length} block{signatures.length === 1 ? '' : 's'}</span>
            </div>
            {signatures.length === 0 ? (
              <p className="small muted" style={{ marginBottom: 10 }}>
                No signature blocks. The PDF falls back to the default certifying and controlling officer signatures.
              </p>
            ) : null}
            <div className="smb-ed-sigs">
              {signatures.map((sig, idx) => (
                <div key={sig.id} className="smb-ed-sig">
                  <div className="smb-ed-sig-head">
                    <strong>Block {idx + 1}{sig.base ? ' · default' : ' · custom'}</strong>
                    {confirmSig === sig.id ? (
                      <div className="smb-ed-sig-confirm">
                        <button type="button" className="btn btn-sm smb-ed-danger" onClick={() => removeSignature(sig.id)}>
                          Confirm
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
                    <span className="field-label">Caption</span>
                    <input
                      className="input"
                      value={sig.caption}
                      placeholder="(Signature of the bill certifying authority)"
                      onChange={(e) => setSig(sig.id, 'caption', e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">Designation</span>
                    <input
                      className="input"
                      value={sig.designation}
                      placeholder="e.g. JE-I / A.E. & S.M."
                      onChange={(e) => setSig(sig.id, 'designation', e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">Office line</span>
                    <input
                      className="input"
                      value={sig.office}
                      placeholder="e.g. Basirhat Customer Care Center"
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
