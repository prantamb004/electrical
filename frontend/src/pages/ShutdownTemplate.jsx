import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ChevronDown, ChevronRight, Copy, Download, Eye, FilePlus2, FileText, ListPlus, Maximize2,
  Minus, Pencil, Plus, RefreshCw, RotateCcw, Save, Search, ShieldCheck, Trash2, X,
} from 'lucide-react'
import { api, downloadSavedShutdownFormPdf, downloadShutdownTemplatePdf, fetchBillPdf } from '../api'
import { useToast } from '../components/Toast'
import { Badge, Card, Empty, Field, Loading, Modal, SearchBox, Spinner, Tabs } from '../components/ui'
import { fmtDateTime } from '../utils'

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

const ACCORDION_TABS = [
  { key: 'header', label: 'Header & Contractor' },
  { key: 'declaration', label: 'Declaration & Verification' },
  { key: 'copy', label: 'Copy Forwarded & Signatures' },
]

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

function normalizeDocument(raw) {
  const next = { ...EMPTY_DOCUMENT, ...(raw || {}) }
  if (!Array.isArray(next.recipients)) next.recipients = []
  return next
}

function stepCount(value, delta) {
  const digits = String(value == null ? '' : value).replace(/[^\d]/g, '')
  const current = digits ? parseInt(digits, 10) : 0
  const next = Math.max(0, Math.min(999, current + delta))
  return String(next).padStart(2, '0')
}

export default function ShutdownTemplate() {
  const toast = useToast()
  const [document, setDocument] = useState(EMPTY_DOCUMENT)
  const [defaults, setDefaults] = useState(EMPTY_DOCUMENT)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [saveBusy, setSaveBusy] = useState(false)
  const [orders, setOrders] = useState([])
  const [orderId, setOrderId] = useState('')
  const [loadedOrder, setLoadedOrder] = useState(null)
  const [workOrderId, setWorkOrderId] = useState(null)
  const [preview, setPreview] = useState(null)
  const [resetOpen, setResetOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [view, setView] = useState('saved')
  const [savedForms, setSavedForms] = useState([])
  const [formsLoading, setFormsLoading] = useState(true)
  const [savedSearch, setSavedSearch] = useState('')
  const [currentFormId, setCurrentFormId] = useState(null)
  const [accordionOpen, setAccordionOpen] = useState(false)
  const [accordionTab, setAccordionTab] = useState('header')
  const [livePreview, setLivePreview] = useState({ url: '', loading: false, error: '' })
  const previewUrlRef = useRef('')
  const liveUrlRef = useRef('')
  const liveSeqRef = useRef(0)
  const subjectRef = useRef(null)

  const applyDocument = useCallback((raw) => {
    setDocument(normalizeDocument(raw))
  }, [])

  const loadSavedForms = useCallback(async () => {
    setFormsLoading(true)
    try {
      const rows = await api.get('/templates/shutdown/forms')
      const list = Array.isArray(rows) ? rows : []
      setSavedForms(list)
      return list
    } catch (e) {
      toast.error(e.message || 'Unable to load saved forms.')
      return []
    } finally {
      setFormsLoading(false)
    }
  }, [toast])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    Promise.all([
      api.get('/templates/shutdown'),
      api.get('/orders').catch(() => []),
      api.get('/templates/shutdown/forms').catch(() => []),
    ])
      .then(([tpl, orderRows, formRows]) => {
        if (cancelled) return
        const serverDefaults = normalizeDocument(tpl.defaults || tpl.document || {})
        setDefaults(serverDefaults)
        const savedList = Array.isArray(formRows) ? formRows : []
        setSavedForms(savedList)
        setFormsLoading(false)
        const hasForms = savedList.length > 0
        setView(hasForms ? 'saved' : 'edit')
        if (hasForms) {
          applyDocument(serverDefaults)
        } else {
          const draft = readDraft()
          applyDocument(draft || serverDefaults)
        }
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
    if (loading || view !== 'edit') return
    writeDraft(document)
  }, [document, loading, view])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    if (liveUrlRef.current) URL.revokeObjectURL(liveUrlRef.current)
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

  const autoGrowSubject = (el) => {
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(160, Math.max(40, el.scrollHeight))}px`
  }

  useEffect(() => {
    if (view === 'edit') autoGrowSubject(subjectRef.current)
  }, [document.subject, view])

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
    setWorkOrderId(order.id)
    setLoadedOrder(order)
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
      if (currentFormId) {
        await downloadSavedShutdownFormPdf(currentFormId, normalizedDocument)
      } else {
        await downloadShutdownTemplatePdf(normalizedDocument)
      }
      toast.success('Safety Induction Form downloaded.')
    } catch (e) {
      toast.error(e.message || 'Unable to download the PDF.')
    } finally {
      setBusy('')
    }
  }

  const resetToDefaults = () => {
    applyDocument(defaults)
    setCurrentFormId(null)
    setWorkOrderId(null)
    setLoadedOrder(null)
    try { localStorage.removeItem(DRAFT_KEY) } catch { /* ignore */ }
    setResetOpen(false)
    toast.success('Reset to the template defaults.')
  }

  const startNewForm = () => {
    setCurrentFormId(null)
    setWorkOrderId(null)
    setLoadedOrder(null)
    setOrderId('')
    applyDocument(defaults)
    try { localStorage.removeItem(DRAFT_KEY) } catch { /* ignore */ }
    setAccordionOpen(false)
    setView('edit')
  }

  const openSavedForm = async (row, { duplicate = false } = {}) => {
    setBusy(duplicate ? 'duplicate' : 'open')
    try {
      const full = await api.get(`/templates/shutdown/forms/${row.id}`)
      const doc = normalizeDocument(full.document || {})
      if (duplicate) {
        doc.memo_no = ''
        setCurrentFormId(null)
        setWorkOrderId(null)
        setLoadedOrder(null)
      } else {
        setCurrentFormId(row.id)
        setWorkOrderId(row.work_order_id || null)
        setLoadedOrder(row.work_order_number ? { order_number: row.work_order_number } : null)
      }
      applyDocument(duplicate ? doc : { ...defaults, ...doc })
      setAccordionOpen(false)
      setView('edit')
      toast.success(duplicate ? 'Duplicated saved form. Update Memo No. or Workmen Count and save.' : 'Saved form opened for editing.')
    } catch (e) {
      toast.error(e.message || 'Unable to open the saved form.')
    } finally {
      setBusy('')
    }
  }

  const saveForm = async () => {
    setSaveBusy(true)
    try {
      const payload = {
        document: normalizedDocument,
        memo_no: normalizedDocument.memo_no || '',
        work_order_id: workOrderId || null,
        work_order_number: loadedOrder?.order_number || '',
      }
      const saved = currentFormId
        ? await api.put(`/templates/shutdown/forms/${currentFormId}`, payload)
        : await api.post('/templates/shutdown/forms', payload)
      setCurrentFormId(saved.id)
      toast.success(currentFormId ? 'Saved changes.' : 'Shutdown form saved.')
      loadSavedForms()
    } catch (e) {
      toast.error(e.message || 'Unable to save the form.')
    } finally {
      setSaveBusy(false)
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await api.del(`/templates/shutdown/forms/${deleteTarget.id}`)
      if (currentFormId === deleteTarget.id) setCurrentFormId(null)
      toast.success('Saved form deleted.')
      setDeleteTarget(null)
      const rows = await loadSavedForms()
      if (!rows.length && view === 'saved') {
        setView('edit')
      }
    } catch (e) {
      toast.error(e.message || 'Unable to delete the saved form.')
    } finally {
      setDeleting(false)
    }
  }

  const exportSavedPdf = async (row) => {
    setBusy(`pdf-${row.id}`)
    try {
      await downloadSavedShutdownFormPdf(row.id)
      toast.success('Safety Induction Form downloaded.')
    } catch (e) {
      toast.error(e.message || 'Unable to download the PDF.')
    } finally {
      setBusy('')
    }
  }

  const selectedOrder = orders.find((o) => String(o.id) === String(orderId))

  const filteredSaved = useMemo(() => {
    const term = savedSearch.trim().toLowerCase()
    if (!term) return savedForms
    return savedForms.filter((row) => (
      [row.memo_no, row.subject, row.feeder, row.work_order_number, row.workmen_count]
        .some((v) => String(v || '').toLowerCase().includes(term))
    ))
  }, [savedForms, savedSearch])

  useEffect(() => {
    if (view !== 'edit' || loading) return
    const seq = liveSeqRef.current + 1
    liveSeqRef.current = seq
    setLivePreview((prev) => ({ ...prev, loading: true, error: '' }))
    const timer = setTimeout(() => {
      fetchBillPdf('/templates/shutdown/preview', {
        method: 'POST',
        body: { document: normalizedDocument },
      })
        .then((blob) => {
          if (liveSeqRef.current !== seq) return
          if (liveUrlRef.current) URL.revokeObjectURL(liveUrlRef.current)
          const url = URL.createObjectURL(blob)
          liveUrlRef.current = url
          setLivePreview({ url, loading: false, error: '' })
        })
        .catch((e) => {
          if (liveSeqRef.current !== seq) return
          setLivePreview((prev) => ({ ...prev, loading: false, error: e.message || 'Preview could not be generated.' }))
        })
    }, 350)
    return () => clearTimeout(timer)
  }, [normalizedDocument, view, loading])

  const savingLabel = currentFormId ? 'Save Changes' : 'Save Form'

  if (loading) {
    return (
      <>
        <div className="page-head">
          <div>
            <h1>Shutdown Safety Induction Form</h1>
            <p>Loading the editable template...</p>
          </div>
          <div className="page-actions"><Spinner size={18} /></div>
        </div>
        <Card><Loading label="Loading template..." /></Card>
      </>
    )
  }

  return (
    <>
      <div className="page-head shutdown-head">
        <div>
          <h1>Shutdown Safety Induction Form</h1>
          <p>Prepare, save and download the single-page A4 Safety Induction Form.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-primary" onClick={startNewForm} disabled={!!busy}>
            <FilePlus2 size={16} /> New Shutdown Form
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => setResetOpen(true)} disabled={!!busy || saveBusy || view !== 'edit'}>
            <RotateCcw size={16} /> Reset to defaults
          </button>
          <button type="button" className="btn btn-ghost" onClick={showPreview} disabled={!!busy || saveBusy || view !== 'edit'}>
            {busy === 'preview' ? <Spinner size={15} /> : <Eye size={16} />} Preview
          </button>
          <button type="button" className="btn btn-ghost" onClick={downloadPdf} disabled={!!busy || saveBusy || view !== 'edit'}>
            {busy === 'download' ? <Spinner size={15} /> : <Download size={16} />} Download PDF
          </button>
          <button type="button" className="btn btn-primary" onClick={saveForm} disabled={!!busy || saveBusy || view !== 'edit'}>
            {saveBusy ? <Spinner size={15} /> : <Save size={16} />} {savingLabel}
          </button>
        </div>
      </div>

      <div className="shutdown-view-tabs">
        <Tabs
          tabs={[
            { key: 'saved', label: 'Saved Forms', count: savedForms.length },
            { key: 'edit', label: 'New / Edit Form' },
          ]}
          active={view}
          onChange={(key) => {
            if (key === 'saved') {
              setView('saved')
              loadSavedForms()
            } else {
              setView('edit')
            }
          }}
        />
      </div>

      {view === 'saved' && (
        <Card>
          <div className="card-head">
            <div className="shutdown-card-title">
              <div>
                <h3>Saved Shutdown Forms</h3>
                <p>Open a previous form, duplicate it to change Memo No. / Workmen Count, or download the PDF.</p>
              </div>
            </div>
            <SearchBox value={savedSearch} onChange={setSavedSearch} placeholder="Search memo, subject, feeder, work order..." />
          </div>
          <div className="card-body shutdown-saved-body">
            {formsLoading ? (
              <Loading label="Loading saved forms..." />
            ) : savedForms.length === 0 ? (
              <Empty
                icon={FileText}
                title="No saved forms yet"
                message="Create the first Safety Induction Form, fill the details and click Save Form."
                action={(
                  <button type="button" className="btn btn-primary" onClick={startNewForm}>
                    <FilePlus2 size={15} /> New Shutdown Form
                  </button>
                )}
              />
            ) : (
              <div className="table-wrap">
                <table className="data shutdown-saved-table">
                  <thead>
                    <tr>
                      <th>Memo No.</th>
                      <th>Work Order / Verbal</th>
                      <th>Feeder</th>
                      <th className="num">Workmen</th>
                      <th>Updated</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredSaved.map((row) => (
                      <tr key={row.id}>
                        <td><strong>{row.memo_no || '—'}</strong></td>
                        <td>
                          <div className="cell-main">
                            <span>{row.work_order_number || 'Verbal Instruction'}</span>
                            {row.subject && <small>{row.subject}</small>}
                          </div>
                        </td>
                        <td>{row.feeder || '—'}</td>
                        <td className="num">{row.workmen_count || '—'}</td>
                        <td>{row.updated_at ? fmtDateTime(row.updated_at) : '—'}</td>
                        <td>
                          <div className="cell-actions shutdown-row-actions">
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => openSavedForm(row)} disabled={!!busy}>
                              {busy === 'open' ? <Spinner size={14} /> : <Pencil size={14} />} Edit
                            </button>
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => openSavedForm(row, { duplicate: true })} disabled={!!busy}>
                              {busy === 'duplicate' ? <Spinner size={14} /> : <Copy size={14} />} Duplicate
                            </button>
                            <button type="button" className="btn btn-ghost btn-sm" onClick={() => exportSavedPdf(row)} disabled={!!busy}>
                              {busy === `pdf-${row.id}` ? <Spinner size={14} /> : <Download size={14} />} PDF
                            </button>
                            <button type="button" className="icon-btn danger" title="Delete saved form" onClick={() => setDeleteTarget(row)} disabled={!!busy}>
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filteredSaved.length === 0 && (
                  <Empty icon={Search} title="No matching saved forms" message="Try a different search keyword." />
                )}
              </div>
            )}
          </div>
        </Card>
      )}

      {view === 'edit' && (
        <div className="shutdown-split">
          <div className="shutdown-form-col">
            <Card className="shutdown-card">
              <div className="shutdown-wo-row">
                <div className="shutdown-wo-title">
                  <ListPlus size={16} />
                  <span>Load from Work Order</span>
                  <Badge tone="neutral">Optional</Badge>
                </div>
                <div className="shutdown-wo-controls">
                  <select className="select" value={orderId} onChange={(e) => setOrderId(e.target.value)} aria-label="Select work order">
                    <option value="">No order — enter manual details</option>
                    {orders.map((order) => (
                      <option key={order.id} value={order.id}>{formatWorkOrderOption(order)}</option>
                    ))}
                  </select>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={loadFromOrder} disabled={!selectedOrder}>
                    <FileText size={15} /> Load from Work Order
                  </button>
                </div>
                {loadedOrder?.order_number && (
                  <span className="shutdown-loaded-pill">
                    <ShieldCheck size={14} /> Loaded {loadedOrder.order_number}
                  </span>
                )}
              </div>
            </Card>

            <Card className="shutdown-card">
              <div className="card-head shutdown-main-head">
                <div className="shutdown-card-title">
                  <ShieldCheck size={17} style={{ color: 'var(--primary-2)' }} />
                  <div>
                    <h3>Form details</h3>
                    <p>Only the fields that change per form. All values update the PDF live.</p>
                  </div>
                </div>
              </div>
              <div className="card-body">
                <div className="form-grid shutdown-main-grid">
                  <Field label="L.O.I. / E.O. / P.O. No." hint="Leave empty or set Verbal Instruction for a verbal work.">
                    <div className="shutdown-inline-control">
                      <input className="input" value={document.loi_no} onChange={(e) => setField('loi_no', e.target.value)} />
                      <button
                        type="button"
                        className="chip-btn"
                        onClick={() => setField('loi_no', 'Verbal Instruction')}
                      >
                        Verbal Instruction
                      </button>
                    </div>
                  </Field>
                  <Field label="Memo No.">
                    <input className="input" value={document.memo_no} onChange={(e) => setField('memo_no', e.target.value)} />
                  </Field>
                  <Field label="Workmen Count" className="span-2">
                    <div className="shutdown-stepper">
                      <button type="button" className="stepper-btn" aria-label="Decrease workmen count"
                        onClick={() => setField('workmen_count', stepCount(document.workmen_count, -1))}>
                        <Minus size={15} />
                      </button>
                      <input
                        className="input stepper-input"
                        value={document.workmen_count}
                        inputMode="numeric"
                        onChange={(e) => setField('workmen_count', e.target.value.replace(/[^\d]/g, '').slice(0, 3))}
                      />
                      <button type="button" className="stepper-btn" aria-label="Increase workmen count"
                        onClick={() => setField('workmen_count', stepCount(document.workmen_count, 1))}>
                        <Plus size={15} />
                      </button>
                      <span className="stepper-hint">Printed automatically in the declaration.</span>
                    </div>
                  </Field>
                  <Field label="Name of Work / Subject" className="span-2">
                    <textarea
                      ref={subjectRef}
                      className="textarea shutdown-subject"
                      value={document.subject}
                      onChange={(e) => {
                        setField('subject', e.target.value)
                        autoGrowSubject(e.target)
                      }}
                    />
                  </Field>
                  <Field label="Feeder">
                    <input className="input" value={document.feeder} placeholder="e.g. Kalibari & Gopalpur 11KV Feeder"
                      onChange={(e) => setField('feeder', e.target.value)} />
                  </Field>
                  <Field label="Location">
                    <input className="input" value={document.location} placeholder="Optional — blank line if empty"
                      onChange={(e) => setField('location', e.target.value)} />
                  </Field>
                  <Field label="Division / Region" className="span-2">
                    <input className="input shutdown-wide" value={document.division_region} placeholder="e.g. Baduria Division / N 24 PGNS Region."
                      onChange={(e) => setField('division_region', e.target.value)} />
                  </Field>
                  <Field label="Office line 1" className="span-2">
                    <input className="input shutdown-wide" value={document.office_line1} onChange={(e) => setField('office_line1', e.target.value)} />
                  </Field>
                  <Field label="Office line 2" className="span-2">
                    <input className="input shutdown-wide" value={document.office_line2} onChange={(e) => setField('office_line2', e.target.value)} />
                  </Field>
                </div>
              </div>
            </Card>

            <Card className="shutdown-card shutdown-accordion-card">
              <button
                type="button"
                className="shutdown-accordion-toggle"
                onClick={() => setAccordionOpen((v) => !v)}
                aria-expanded={accordionOpen}
              >
                <span className="shutdown-accordion-left">
                  {accordionOpen ? <ChevronDown size={17} /> : <ChevronRight size={17} />}
                  <span>
                    <strong>Edit Fixed Text, Office Header &amp; Signatures (rarely changed)</strong>
                    <small>Declaration wording, office header lines, copy-forwarded list and signature labels.</small>
                  </span>
                </span>
                <span className="shutdown-accordion-tag">{accordionOpen ? 'Hide' : 'Open'}</span>
              </button>
              {accordionOpen && (
                <div className="shutdown-accordion-body">
                  <Tabs tabs={ACCORDION_TABS} active={accordionTab} onChange={setAccordionTab} />
                  {accordionTab === 'header' && (
                    <div className="form-grid shutdown-accordion-grid">
                      <Field label="Organization line" className="span-2">
                        <input className="input" value={document.org_line} onChange={(e) => setField('org_line', e.target.value)} />
                      </Field>
                      <Field label="Organization subline" className="span-2">
                        <input className="input" value={document.org_subline} onChange={(e) => setField('org_subline', e.target.value)} />
                      </Field>
                      <Field label="Form title" className="span-2">
                        <input className="input" value={document.form_title} onChange={(e) => setField('form_title', e.target.value)} />
                      </Field>
                      <Field label="Form subtitle" className="span-2">
                        <input className="input" value={document.form_subtitle} onChange={(e) => setField('form_subtitle', e.target.value)} />
                      </Field>
                      <Field label="Name of the Contractor / Agency" className="span-2">
                        <input className="input" value={document.contractor_name} onChange={(e) => setField('contractor_name', e.target.value)} />
                      </Field>
                      <Field label="Address" className="span-2">
                        <input className="input" value={document.address} onChange={(e) => setField('address', e.target.value)} />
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
                  )}
                  {accordionTab === 'declaration' && (
                    <div className="form-grid shutdown-accordion-grid">
                      <Field label="Declaration paragraph 1" className="span-2">
                        <textarea className="textarea" value={document.declaration_1} onChange={(e) => setField('declaration_1', e.target.value)} />
                      </Field>
                      <Field label="Declaration paragraph 2" className="span-2" hint="Workmen count inserts automatically.">
                        <textarea className="textarea" value={document.declaration_2} onChange={(e) => setField('declaration_2', e.target.value)} />
                      </Field>
                      <Field label="Contractor signature label" className="span-2">
                        <input className="input" value={document.contractor_sig_label} onChange={(e) => setField('contractor_sig_label', e.target.value)} />
                      </Field>
                      <Field label="Verification line 1" className="span-2">
                        <textarea className="textarea" value={document.verify_1} onChange={(e) => setField('verify_1', e.target.value)} />
                      </Field>
                      <Field label="Verification line 2" className="span-2">
                        <textarea className="textarea" value={document.verify_2} onChange={(e) => setField('verify_2', e.target.value)} />
                      </Field>
                      <Field label="Verification signature label" className="span-2">
                        <input className="input" value={document.verify_sig_label} onChange={(e) => setField('verify_sig_label', e.target.value)} />
                      </Field>
                    </div>
                  )}
                  {accordionTab === 'copy' && (
                    <div className="form-grid shutdown-accordion-grid">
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
                      <Field label="Divisional Manager signature label" className="span-2">
                        <input className="input" value={document.dm_sig_label} onChange={(e) => setField('dm_sig_label', e.target.value)} />
                      </Field>
                    </div>
                  )}
                </div>
              )}
            </Card>
          </div>

          <div className="shutdown-preview-col">
            <Card className="shutdown-preview-card">
              <div className="card-head">
                <div className="shutdown-card-title">
                  <FileText size={17} style={{ color: 'var(--primary-2)' }} />
                  <div>
                    <h3>Live A4 preview</h3>
                    <p>Matches the downloaded single-page PDF exactly.</p>
                  </div>
                </div>
                <div className="shutdown-preview-actions">
                  {livePreview.loading && <span className="shutdown-preview-status"><RefreshCw size={13} className="spin" /> Updating...</span>}
                  <button type="button" className="btn btn-ghost btn-sm" onClick={showPreview} disabled={!!busy}>
                    <Maximize2 size={14} /> Full-screen
                  </button>
                </div>
              </div>
              <div className="shutdown-preview-body">
                {livePreview.error ? (
                  <div className="shutdown-preview-error">
                    <p>{livePreview.error}</p>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={showPreview}>Retry preview</button>
                  </div>
                ) : livePreview.url ? (
                  <iframe
                    className="bill-preview-frame shutdown-live-frame"
                    title="Safety Induction Form live preview"
                    src={livePreview.url}
                  />
                ) : (
                  <Loading label="Generating preview..." />
                )}
              </div>
            </Card>
          </div>
        </div>
      )}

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

      <Modal
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Delete saved form?"
        size="sm"
        footer={(
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setDeleteTarget(null)} disabled={deleting}>Cancel</button>
            <button type="button" className="btn btn-danger" onClick={confirmDelete} disabled={deleting}>
              {deleting ? <Spinner size={15} /> : <Trash2 size={15} />} Delete
            </button>
          </>
        )}
      >
        <p className="confirm-text">This saved form {deleteTarget?.memo_no ? `(${deleteTarget.memo_no}) ` : ''}will be permanently removed.</p>
      </Modal>
    </>
  )
}
