import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Download, Eye, FileText, ListPlus, Plus, RotateCcw, ShieldCheck, Trash2, X,
} from 'lucide-react'
import { api, downloadShutdownTemplatePdf, fetchBillPdf } from '../api'
import { useToast } from '../components/Toast'
import { Card, Field, Modal, Spinner } from '../components/ui'

const DRAFT_KEY = 'sep_shutdown_template_draft_v1'

const EMPTY_DOCUMENT = {
  org_line: '',
  org_subline: '',
  office_line1: '',
  office_line2: '',
  form_title: '',
  form_subtitle: '',
  contractor_name: '',
  address: '',
  loi_no: '',
  subject: '',
  division_region: '',
  feeder: '',
  location: '',
  date_of_works: '',
  duration: '',
  declaration_1: '',
  workmen_count: '',
  declaration_2: '',
  contractor_sig_label: '',
  verify_1: '',
  verify_2: '',
  verify_sig_label: '',
  memo_no: '',
  copy_forwarded_heading: '',
  recipients: [],
  dm_sig_label: '',
}

function readDraft() {
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch {
    return null
  }
}

function writeDraft(document) {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(document))
  } catch {
    /* ignore storage failures */
  }
}

function formatWorkOrderOption(order) {
  const parts = [order.order_number, order.project_name || order.description || 'Work order']
  if (order.division_name) parts.push(order.division_name)
  return parts.filter(Boolean).join(' \u00b7 ')
}

function isoToDisplay(value) {
  if (!value) return ''
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value))
  return match ? `${match[3]}.${match[2]}.${match[1]}` : String(value)
}

export default function ShutdownTemplate() {
  const toast = useToast()
  const [document, setDocument] = useState(EMPTY_DOCUMENT)
  const [defaults, setDefaults] = useState(EMPTY_DOCUMENT)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [orders, setOrders] = useState([])
  const [orderId, setOrderId] = useState('')
  const [preview, setPreview] = useState(null)
  const [resetOpen, setResetOpen] = useState(false)
  const previewUrlRef = useRef('')

  const applyDocument = useCallback((raw) => {
    const next = { ...EMPTY_DOCUMENT, ...(raw || {}) }
    if (!Array.isArray(next.recipients)) next.recipients = []
    setDocument(next)
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    Promise.all([
      api.get('/templates/shutdown'),
      api.get('/orders').catch(() => []),
    ])
      .then(([tpl, orderRows]) => {
        if (cancelled) return
        const serverDefaults = { ...EMPTY_DOCUMENT, ...(tpl.defaults || tpl.document || {}) }
        setDefaults(serverDefaults)
        const draft = readDraft()
        applyDocument(draft || serverDefaults)
        setOrders(Array.isArray(orderRows) ? orderRows : [])
      })
      .catch((e) => {
        if (!cancelled) toast.error(e.message || 'Unable to load the Shutdown template.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => { cancelled = true }
  }, [applyDocument]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (loading) return
    writeDraft(document)
  }, [document, loading])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  const setField = (key, value) => setDocument((prev) => ({ ...prev, [key]: value }))

  const setRecipient = (index, value) => {
    setDocument((prev) => ({
      ...prev,
      recipients: (prev.recipients || []).map((item, idx) => (idx === index ? value : item)),
    }))
  }

  const addRecipient = () => {
    setDocument((prev) => ({ ...prev, recipients: [...(prev.recipients || []), ''] }))
  }

  const removeRecipient = (index) => {
    setDocument((prev) => ({
      ...prev,
      recipients: (prev.recipients || []).filter((_item, idx) => idx !== index),
    }))
  }

  const normalizedDocument = useMemo(() => ({
    ...document,
    recipients: (document.recipients || []).map((r) => String(r || '').trim()).filter(Boolean),
  }), [document])

  const loadFromOrder = () => {
    if (!orderId) {
      toast.error('Select a work order first.')
      return
    }
    const order = orders.find((o) => String(o.id) === String(orderId))
    if (!order) {
      toast.error('Selected work order could not be found.')
      return
    }
    const loi = (order.loi_number || '').trim() || (order.po_number || '').trim() || (order.memo_number || '').trim() || 'Verbal Instruction'
    const subject = (order.description || '').trim() || (order.project_name || '').trim() || ''
    const divisionBits = [order.division_name, order.work_location].map((v) => (v || '').trim()).filter(Boolean)
    setDocument((prev) => ({
      ...prev,
      contractor_name: (order.contractor_name || '').trim() || prev.contractor_name,
      loi_no: loi,
      subject: subject || prev.subject,
      division_region: divisionBits.length ? divisionBits.join(' / ') : prev.division_region,
      location: (order.work_location || '').trim() || prev.location,
    }))
    toast.success(`Loaded details from ${order.order_number || 'work order'}`)
  }

  const closePreview = () => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = ''
    }
    setPreview(null)
  }

  const showPreview = async () => {
    setBusy('preview')
    try {
      const blob = await fetchBillPdf('/templates/shutdown/preview', {
        method: 'POST',
        body: { document: normalizedDocument },
      })
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      const url = URL.createObjectURL(blob)
      previewUrlRef.current = url
      setPreview({ url })
    } catch (e) {
      toast.error(e.message || 'Unable to generate the preview.')
    } finally {
      setBusy('')
    }
  }

  const downloadPdf = async () => {
    setBusy('download')
    try {
      await downloadShutdownTemplatePdf(normalizedDocument)
      toast.success('Safety Induction Form downloaded.')
    } catch (e) {
      toast.error(e.message || 'Unable to download the PDF.')
    } finally {
      setBusy('')
    }
  }

  const resetToDefaults = () => {
    applyDocument(defaults)
    try { localStorage.removeItem(DRAFT_KEY) } catch { /* ignore */ }
    setResetOpen(false)
    toast.success('Reset to the template defaults.')
  }

  const selectedOrder = orders.find((o) => String(o.id) === String(orderId))

  if (loading) {
    return (
      <div className="page-head">
        <div><h1>Shutdown Safety Induction Form</h1><p>Loading the editable template...</p></div>
        <div className="page-actions"><Spinner size={18} /></div>
      </div>
    )
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Shutdown Safety Induction Form</h1>
          <p>Edit the single-page Safety Induction Form and download it as a print-ready A4 PDF.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-ghost" onClick={() => setResetOpen(true)} disabled={!!busy}>
            <RotateCcw size={16} /> Reset to defaults
          </button>
          <button type="button" className="btn btn-ghost" onClick={showPreview} disabled={!!busy}>
            {busy === 'preview' ? <Spinner size={15} /> : <Eye size={16} />} Preview
          </button>
          <button type="button" className="btn btn-primary" onClick={downloadPdf} disabled={!!busy}>
            {busy === 'download' ? <Spinner size={15} /> : <Download size={16} />} Download PDF
          </button>
        </div>
      </div>

      <Card className="shutdown-card">
        <div className="card-head">
          <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
            <ListPlus size={17} style={{ color: 'var(--primary-2)' }} />
            <div>
              <h3>Load from Work Order</h3>
              <p>Optional. Autofill L.O.I./E.O./P.O. No., Subject, Division / Region and Location from an existing order.</p>
            </div>
          </div>
        </div>
        <div className="card-body">
          <div className="shutdown-order-row">
            <label className="field" style={{ flex: 1, minWidth: 0 }}>
              <span className="field-label">Select work order</span>
              <select className="select" value={orderId} onChange={(e) => setOrderId(e.target.value)}>
                <option value="">No order - keep manual details</option>
                {orders.map((order) => (
                  <option key={order.id} value={order.id}>{formatWorkOrderOption(order)}</option>
                ))}
              </select>
            </label>
            <button type="button" className="btn btn-ghost" onClick={loadFromOrder} disabled={!selectedOrder}>
              <FileText size={15} /> Load from Work Order
            </button>
          </div>
          <p className="field-hint" style={{ marginTop: 8 }}>
            All fields remain fully editable after loading. Leave empty for a Verbal Instruction.
          </p>
        </div>
      </Card>

      <div className="shutdown-layout">
        <Card>
          <div className="card-head">
            <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
              <ShieldCheck size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>Office header</h3>
                <p>WBSEDCL organization, office and form title lines</p>
              </div>
            </div>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <Field label="Organization line" className="span-2">
                <input className="input" value={document.org_line} onChange={(e) => setField('org_line', e.target.value)} />
              </Field>
              <Field label="Organization subline" className="span-2">
                <input className="input" value={document.org_subline} onChange={(e) => setField('org_subline', e.target.value)} />
              </Field>
              <Field label="Office line 1">
                <input className="input" value={document.office_line1} onChange={(e) => setField('office_line1', e.target.value)} />
              </Field>
              <Field label="Office line 2">
                <input className="input" value={document.office_line2} onChange={(e) => setField('office_line2', e.target.value)} />
              </Field>
              <Field label="Form title">
                <input className="input" value={document.form_title} onChange={(e) => setField('form_title', e.target.value)} />
              </Field>
              <Field label="Form subtitle">
                <input className="input" value={document.form_subtitle} onChange={(e) => setField('form_subtitle', e.target.value)} />
              </Field>
            </div>
          </div>
        </Card>

        <Card>
          <div className="card-head">
            <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
              <FileText size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>Particulars (1-9)</h3>
                <p>Contractor, work details and schedule</p>
              </div>
            </div>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <Field label="Name of the Contractor / Agency" className="span-2">
                <input className="input" value={document.contractor_name} onChange={(e) => setField('contractor_name', e.target.value)} />
              </Field>
              <Field label="Address" className="span-2">
                <input className="input" value={document.address} onChange={(e) => setField('address', e.target.value)} />
              </Field>
              <Field label="L.O.I. / E.O. / P.O. No.">
                <input className="input" value={document.loi_no} onChange={(e) => setField('loi_no', e.target.value)} />
              </Field>
              <Field label="Division / Region">
                <input className="input" value={document.division_region} onChange={(e) => setField('division_region', e.target.value)} />
              </Field>
              <Field label="Name of Work / Subject" className="span-2">
                <textarea className="textarea" style={{ minHeight: 62 }} value={document.subject} onChange={(e) => setField('subject', e.target.value)} />
              </Field>
              <Field label="Feeder">
                <input className="input" value={document.feeder} onChange={(e) => setField('feeder', e.target.value)} />
              </Field>
              <Field label="Location">
                <input className="input" value={document.location} placeholder="Optional - shows a blank line if empty"
                  onChange={(e) => setField('location', e.target.value)} />
              </Field>
              <Field label="Date of Works">
                <input type="date" className="input" value={String(document.date_of_works || '').match(/^\d{4}-\d{2}-\d{2}$/) ? document.date_of_works : ''}
                  onChange={(e) => setField('date_of_works', e.target.value)} />
                {document.date_of_works && (
                  <span className="field-hint">Prints as {isoToDisplay(document.date_of_works)}</span>
                )}
              </Field>
              <Field label="Duration of Works">
                <input className="input" value={document.duration} onChange={(e) => setField('duration', e.target.value)} />
              </Field>
            </div>
          </div>
        </Card>

        <Card>
          <div className="card-head">
            <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
              <ShieldCheck size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>Declaration &amp; verification</h3>
                <p>Contractor declaration, workmen count and safety instructions</p>
              </div>
            </div>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <Field label="Declaration paragraph 1" className="span-2">
                <textarea className="textarea" value={document.declaration_1} onChange={(e) => setField('declaration_1', e.target.value)} />
              </Field>
              <Field label="Workmen count">
                <input className="input" value={document.workmen_count} onChange={(e) => setField('workmen_count', e.target.value)} />
              </Field>
              <Field label="Contractor signature label">
                <input className="input" value={document.contractor_sig_label} onChange={(e) => setField('contractor_sig_label', e.target.value)} />
              </Field>
              <Field label="Declaration paragraph 2" className="span-2" hint="Use {count} to insert the workmen count.">
                <textarea className="textarea" value={document.declaration_2} onChange={(e) => setField('declaration_2', e.target.value)} />
              </Field>
              <Field label="Verification line 1" className="span-2">
                <textarea className="textarea" value={document.verify_1} onChange={(e) => setField('verify_1', e.target.value)} />
              </Field>
              <Field label="Verification line 2" className="span-2">
                <textarea className="textarea" value={document.verify_2} onChange={(e) => setField('verify_2', e.target.value)} />
              </Field>
              <Field label="Verification signature label">
                <input className="input" value={document.verify_sig_label} onChange={(e) => setField('verify_sig_label', e.target.value)} />
              </Field>
            </div>
          </div>
        </Card>

        <Card>
          <div className="card-head">
            <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
              <FileText size={17} style={{ color: 'var(--primary-2)' }} />
              <div>
                <h3>Office memo &amp; copy forwarded</h3>
                <p>Memo reference, recipients and Divisional Manager signature</p>
              </div>
            </div>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <Field label="Memo No.">
                <input className="input" value={document.memo_no} onChange={(e) => setField('memo_no', e.target.value)} />
              </Field>
              <Field label="Divisional Manager signature label">
                <input className="input" value={document.dm_sig_label} onChange={(e) => setField('dm_sig_label', e.target.value)} />
              </Field>
              <Field label="Copy forwarded heading" className="span-2">
                <input className="input" value={document.copy_forwarded_heading} onChange={(e) => setField('copy_forwarded_heading', e.target.value)} />
              </Field>
              <div className="field span-2">
                <span className="field-label">Copy forwarded to</span>
                <div className="shutdown-recipients">
                  {(document.recipients || []).map((recipient, index) => (
                    <div key={index} className="shutdown-recipient-row">
                      <span className="shutdown-recipient-sl">{index + 1}</span>
                      <input className="input" value={recipient} placeholder="Recipient designation and office"
                        onChange={(e) => setRecipient(index, e.target.value)} />
                      <button type="button" className="icon-btn" title="Remove recipient"
                        onClick={() => removeRecipient(index)}>
                        <Trash2 size={15} />
                      </button>
                    </div>
                  ))}
                  <button type="button" className="btn btn-ghost btn-sm" onClick={addRecipient} style={{ alignSelf: 'flex-start' }}>
                    <Plus size={14} /> Add recipient
                  </button>
                </div>
              </div>
            </div>
          </div>
        </Card>
      </div>

      <Modal
        open={!!preview}
        onClose={closePreview}
        title="Safety Induction Form preview"
        subtitle="Shutdown template \u00b7 single-page A4"
        size="lg"
        className="bill-preview-modal smb-preview-modal"
        footer={(
          <>
            <button type="button" className="btn btn-ghost" onClick={closePreview}>Close</button>
            <button type="button" className="btn btn-primary" onClick={downloadPdf} disabled={!!busy}>
              {busy === 'download' ? <Spinner size={15} /> : <Download size={15} />} Download PDF
            </button>
          </>
        )}
      >
        {preview?.url ? (
          <iframe className="bill-preview-frame smb-preview-frame" title="Safety Induction Form preview" src={preview.url} />
        ) : null}
      </Modal>

      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title="Reset to defaults?"
        size="sm"
        footer={(
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setResetOpen(false)}>Cancel</button>
            <button type="button" className="btn btn-danger" onClick={resetToDefaults}>
              <X size={15} /> Reset template
            </button>
          </>
        )}
      >
        <p className="confirm-text">All edits and the saved draft will be discarded and the original Safety Induction Form values restored.</p>
      </Modal>
    </>
  )
}
