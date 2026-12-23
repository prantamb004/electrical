import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, Download, Loader2, Printer, RotateCcw, Save, X } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Spinner } from './ui'

function qtyText(value, blankZero = false) {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value)
  if (Math.abs(n) < 1e-9) return blankZero ? '' : 'Nil'
  if (Math.abs(n - Math.round(n)) < 1e-9) return String(Math.round(n))
  return n.toFixed(4).replace(/0+$/, '').replace(/\.$/, '')
}

function QtyInput({ value, onChange, className = '' }) {
  const display = value === null || value === undefined || value === '' ? '' : String(value)
  return (
    <input
      className={`mcs-cell-input ${className}`}
      value={display}
      inputMode="decimal"
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

export default function McsBillWorkspace({ orderId, orderNumber, onClose }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [exporting, setExporting] = useState('')
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [fields, setFields] = useState({})
  const [rowsA, setRowsA] = useState([])
  const [rowsB, setRowsB] = useState([])
  const [previewUrl, setPreviewUrl] = useState('')
  const [previewOpen, setPreviewOpen] = useState(false)
  const previewUrlRef = useRef('')

  const hydrate = (res) => {
    setData(res)
    const f = {}
    ;(res.fields || []).forEach((field) => { f[field.key] = field.value || '' })
    setFields(f)
    setRowsA((res.rows_a || []).map((row) => ({
      ...row,
      sin_quantities: [...(row.sin_quantities || [])],
    })))
    setRowsB((res.rows_b || []).map((row) => ({
      ...row,
      quantities: [...(row.quantities || [])],
    })))
  }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/mcs-bill`)
      hydrate(res)
    } catch (e) {
      setError(e.message || 'Unable to load MCS workspace.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  const orderNo = data?.order?.order_number || orderNumber || `order-${orderId}`
  const sinHeaders = data?.sin_headers || []
  const notesB = data?.notes_b || []

  const editedCount = useMemo(() => {
    let count = 0
    ;(data?.fields || []).forEach((f) => {
      if (String(fields[f.key] ?? '') !== String(f.auto_value ?? '')) count += 1
    })
    return count
  }, [data, fields])

  const payloadBody = useCallback(() => {
    const rows_a = {}
    rowsA.forEach((row) => {
      rows_a[String(row.id)] = {
        description: row.description ?? '',
        unit: row.unit ?? '',
        eo_qty: row.eo_qty,
        sin_quantities: (row.sin_quantities || []).map((v) => (v === '' ? null : Number(v))),
        total: row.total,
        consumption: row.consumption,
        balance: row.balance,
      }
    })
    const rows_b = {}
    rowsB.forEach((row) => {
      rows_b[String(row.key)] = {
        description: row.description ?? '',
        unit: row.unit ?? '',
        eo_qty: row.eo_qty,
        quantities: (row.quantities || []).map((v) => (v === '' ? null : Number(v))),
        balance: row.balance,
      }
    })
    return { fields: { ...fields }, rows_a, rows_b }
  }, [fields, rowsA, rowsB])

  const save = async () => {
    setSaving(true)
    try {
      const res = await api.put(`/orders/${orderId}/mcs-bill`, payloadBody())
      hydrate(res)
      toast.success('MCS saved')
      return res
    } catch (e) {
      toast.error(e.message || 'Save failed')
      return null
    } finally {
      setSaving(false)
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/mcs-bill`)
      hydrate(res)
      toast.success('Reset to auto-fetched values')
    } catch (e) {
      toast.error(e.message || 'Reset failed')
    } finally {
      setSaving(false)
    }
  }

  const blobDownload = async (url, filename) => {
    const res = await api.blob(url)
    const blob = await res.blob()
    const urlObj = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = urlObj
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(urlObj), 4000)
  }

  const previewPdf = async () => {
    setExporting('preview')
    try {
      const saved = await save()
      if (!saved) return
      const res = await api.blob(`/orders/${orderId}/download-mcs`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = url
      setPreviewUrl(url)
      setPreviewOpen(true)
    } catch (e) {
      toast.error(e.message || 'Preview failed')
    } finally {
      setExporting('')
    }
  }

  const downloadPdf = async () => {
    setExporting('pdf')
    try {
      const saved = await save()
      if (!saved) return
      const safe = String(orderNo).replace(/[^\w.-]+/g, '-')
      await blobDownload(`/orders/${orderId}/download-mcs`, `MCS_${safe}.pdf`)
      toast.success('MCS PDF downloaded')
    } catch (e) {
      toast.error(e.message || 'Download failed')
    } finally {
      setExporting('')
    }
  }

  const setField = (key, value) => setFields((prev) => ({ ...prev, [key]: value }))

  const setRowA = (index, key, value) => {
    setRowsA((prev) => prev.map((row, i) => (i === index ? { ...row, [key]: value } : row)))
  }

  const setSinQty = (index, sinIdx, value) => {
    setRowsA((prev) => prev.map((row, i) => {
      if (i !== index) return row
      const next = [...(row.sin_quantities || [])]
      next[sinIdx] = value
      return { ...row, sin_quantities: next }
    }))
  }

  const setRowB = (index, key, value) => {
    setRowsB((prev) => prev.map((row, i) => (i === index ? { ...row, [key]: value } : row)))
  }

  const setNoteQty = (index, noteIdx, value) => {
    setRowsB((prev) => prev.map((row, i) => {
      if (i !== index) return row
      const next = [...(row.quantities || [])]
      next[noteIdx] = value
      return { ...row, quantities: next }
    }))
  }

  if (loading) {
    return (
      <div className="mb-ws mb-ws-loading">
        <Spinner size={26} />
        <span>Loading Material Consumption Statement…</span>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="mb-ws mb-ws-loading">
        <p>{error || 'MCS workspace unavailable.'}</p>
        <button className="btn btn-ghost" onClick={onClose}><ArrowLeft size={15} /> Back to Bills</button>
      </div>
    )
  }

  return (
    <div className="mb-ws">
      <div className="mb-ws-toolbar">
        <button className="mb-tool-btn" onClick={onClose}>
          <ArrowLeft size={16} /> Back to Bills
        </button>
        <span className="mb-ws-order">{orderNo}</span>
        <span className="mb-ws-pill">
          {data.stats?.row_count ?? rowsA.length} material row(s) · {data.stats?.return_count ?? rowsB.length} return row(s)
        </span>
        {data.saved ? <span className="mb-ws-pill mb-ws-pill-saved">Saved review</span> : null}
        <div className="mb-ws-toolbar-right">
          <button className="mb-tool-btn" onClick={resetAll} disabled={saving}>
            <RotateCcw size={15} /> Reset to auto-fetched
          </button>
          <button className="mb-tool-btn" onClick={save} disabled={saving}>
            {saving ? <Loader2 className="spin" size={15} /> : <Save size={15} />} Save Changes
          </button>
          <button className="mb-tool-btn" onClick={previewPdf} disabled={!!exporting}>
            {exporting === 'preview' ? <Loader2 className="spin" size={15} /> : <Printer size={15} />} Preview PDF
          </button>
          <button className="mb-tool-btn mb-tool-primary" onClick={downloadPdf} disabled={!!exporting}>
            {exporting === 'pdf' ? <Loader2 className="spin" size={15} /> : <Download size={15} />} Download PDF
          </button>
        </div>
      </div>

      <div className="mb-ws-subbar">
        <div className="mcs-legend">
          <span className="mb-legend-auto">Auto-fetched from order</span>
          <span className="mb-legend-blank">Blank to review</span>
          <span className="mb-legend-edit">Edited</span>
        </div>
        <div className="mcs-sub-note">
          {editedCount ? `${editedCount} header field(s) edited · ` : ''}Edits are saved against this order only.
        </div>
      </div>

      <div className="mcs-scroll">
        <div className="mcs-sheet">
          <div className="mcs-head">
            <div className="mcs-head-row">
              <div className="mcs-head-left">
                {['memo_number', 'po_number', 'project_id', 'order_number', 'computer_no'].map((key) => {
                  const field = (data.fields || []).find((f) => f.key === key)
                  if (!field) return null
                  const edited = String(fields[key] ?? '') !== String(field.auto_value ?? '')
                  return (
                    <label key={key} className="mcs-head-field">
                      <span>{field.label}</span>
                      <input
                        className={`mcs-head-input ${edited ? 'edited' : ''}`}
                        value={fields[key] ?? ''}
                        onChange={(e) => setField(key, e.target.value)}
                        title={field.source}
                        placeholder={field.source}
                      />
                    </label>
                  )
                })}
              </div>
              <div className="mcs-head-title">
                <h2>Material Consumption Statement i.r.o</h2>
                <strong>{data.party ? `M/S ${data.party.replace(/^M\/S\.?\s*/i, '')}` : '—'}</strong>
              </div>
              <div className="mcs-head-right">
                {['memo_date', 'po_date', 'req_no', 'rev_no'].map((key) => {
                  const field = (data.fields || []).find((f) => f.key === key)
                  if (!field) return null
                  const edited = String(fields[key] ?? '') !== String(field.auto_value ?? '')
                  return (
                    <label key={key} className="mcs-head-field">
                      <span>{field.label}</span>
                      <input
                        className={`mcs-head-input ${edited ? 'edited' : ''}`}
                        value={fields[key] ?? ''}
                        onChange={(e) => setField(key, e.target.value)}
                        title={field.source}
                        placeholder={field.source}
                      />
                    </label>
                  )
                })}
              </div>
            </div>
            <div className="mcs-subject-row">
              <span className="mcs-subject-label">SUB:</span>
              <input
                className={`mcs-subject-input ${String(fields.subject ?? '') !== String((data.fields || []).find((f) => f.key === 'subject')?.auto_value ?? '') ? 'edited' : ''}`}
                value={fields.subject ?? ''}
                onChange={(e) => setField('subject', e.target.value)}
                placeholder="Subject / work description"
              />
            </div>
          </div>

          <div className="mcs-table-wrap">
            <table className="mcs-table">
              <thead>
                <tr>
                  <th rowSpan={2}>Sl No</th>
                  <th rowSpan={2}>Description</th>
                  <th rowSpan={2}>Unit</th>
                  <th rowSpan={2}>Qty as<br />Per P.O.</th>
                  {sinHeaders.length ? (
                    <th colSpan={sinHeaders.length}>Store Issue Note &amp; Date</th>
                  ) : null}
                  <th rowSpan={2}>Total</th>
                  <th rowSpan={2}>Consumption</th>
                  <th rowSpan={2}>Balance /<br />Return Qty</th>
                </tr>
                {sinHeaders.length ? (
                  <tr>
                    {sinHeaders.map((sin) => (
                      <th key={sin.id} className="mcs-sin-head">
                        <span>{sin.number || '—'}</span>
                        <small>Dt-{sin.date || '—'}</small>
                        <em>Receive Qty</em>
                      </th>
                    ))}
                  </tr>
                ) : null}
              </thead>
              <tbody>
                {rowsA.length === 0 ? (
                  <tr>
                    <td colSpan={7 + sinHeaders.length} className="mcs-empty">
                      No material records for this order.
                    </td>
                  </tr>
                ) : rowsA.map((row, idx) => (
                  <tr key={row.id ?? idx} className={row.edited ? 'mcs-row-edited' : ''}>
                    <td className="mcs-num">{row.sl_no ?? idx + 1}</td>
                    <td>
                      <input
                        className="mcs-cell-input mcs-desc-input"
                        value={row.description ?? ''}
                        onChange={(e) => setRowA(idx, 'description', e.target.value)}
                        title={row.auto?.description ? `Auto: ${row.auto.description}` : 'Description'}
                      />
                    </td>
                    <td>
                      <input
                        className="mcs-cell-input mcs-unit-input"
                        value={row.unit ?? ''}
                        onChange={(e) => setRowA(idx, 'unit', e.target.value)}
                      />
                    </td>
                    <td className="mcs-num">
                      <QtyInput value={row.eo_qty} onChange={(v) => setRowA(idx, 'eo_qty', v)} />
                    </td>
                    {sinHeaders.map((sin, sinIdx) => (
                      <td key={sin.id ?? sinIdx} className="mcs-num">
                        <QtyInput
                          value={row.sin_quantities?.[sinIdx]}
                          onChange={(v) => setSinQty(idx, sinIdx, v)}
                        />
                      </td>
                    ))}
                    <td className="mcs-num mcs-auto-cell">{qtyText(row.total)}</td>
                    <td className="mcs-num">
                      <QtyInput value={row.consumption} onChange={(v) => setRowA(idx, 'consumption', v)} />
                    </td>
                    <td className="mcs-num">
                      <QtyInput value={row.balance} onChange={(v) => setRowA(idx, 'balance', v)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {rowsB.length > 0 || notesB.length > 0 ? (
              <table className="mcs-table mcs-table-b">
                <thead>
                  <tr>
                    <th rowSpan={2}>Sl No</th>
                    <th rowSpan={2}>Description</th>
                    <th rowSpan={2}>UoM</th>
                    <th rowSpan={2}>Qty as<br />Per P.O.</th>
                    {notesB.length ? (
                      <th colSpan={notesB.length}>Store Return Note &amp; Date</th>
                    ) : null}
                    <th rowSpan={2}>Balance /<br />Return Qty</th>
                  </tr>
                  {notesB.length ? (
                    <tr>
                      {notesB.map((note) => (
                        <th key={note.id} className="mcs-sin-head">
                          <span>{note.number || '—'}</span>
                          <small>Dt-{note.date || '—'}</small>
                        </th>
                      ))}
                    </tr>
                  ) : null}
                </thead>
                <tbody>
                  {rowsB.length === 0 ? (
                    <tr>
                      <td colSpan={5 + notesB.length} className="mcs-empty">No store return records.</td>
                    </tr>
                  ) : rowsB.map((row, idx) => (
                    <tr key={row.key ?? idx} className={row.edited ? 'mcs-row-edited' : ''}>
                      <td className="mcs-num">{row.sl_no ?? idx + 1}</td>
                      <td>
                        <input
                          className="mcs-cell-input mcs-desc-input"
                          value={row.description ?? ''}
                          onChange={(e) => setRowB(idx, 'description', e.target.value)}
                        />
                      </td>
                      <td>
                        <input
                          className="mcs-cell-input mcs-unit-input"
                          value={row.unit ?? ''}
                          onChange={(e) => setRowB(idx, 'unit', e.target.value)}
                        />
                      </td>
                      <td className="mcs-num">
                        {row.na ? (
                          <span className="mcs-na">N/A</span>
                        ) : (
                          <QtyInput value={row.eo_qty} onChange={(v) => setRowB(idx, 'eo_qty', v)} />
                        )}
                      </td>
                      {notesB.map((note, noteIdx) => (
                        <td key={note.id ?? noteIdx} className="mcs-num">
                          <QtyInput
                            value={row.quantities?.[noteIdx]}
                            onChange={(v) => setNoteQty(idx, noteIdx, v)}
                          />
                        </td>
                      ))}
                      <td className="mcs-num">
                        <QtyInput value={row.balance} onChange={(v) => setRowB(idx, 'balance', v)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
          </div>

          <div className="mcs-certified">
            <strong>Certified that:-</strong>
            <p>No other materials received by us from any store of DCL except shown in this MCS. All the materials regulised against this order and shown MCS.</p>
            <p>If subsiquently found irregularity of the same may be deducted from any bill laying in W.B.S.E.D.C.L.</p>
          </div>
        </div>
      </div>

      {previewOpen && previewUrl ? (
        <div className="mb-preview-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) setPreviewOpen(false) }}>
          <div className="mb-preview-modal mcs-preview-modal">
            <div className="mb-preview-head">
              <div>
                <h3>MCS preview</h3>
                <p>{orderNo} · Material Consumption Statement</p>
              </div>
              <div className="mb-preview-actions">
                <button className="btn btn-ghost" onClick={() => setPreviewOpen(false)}>
                  <X size={15} /> Close
                </button>
              </div>
            </div>
            <iframe className="mb-preview-frame mcs-preview-frame" title="MCS PDF preview" src={previewUrl} />
          </div>
        </div>
      ) : null}
    </div>
  )
}
