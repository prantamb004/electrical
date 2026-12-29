import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  ChevronDown, ChevronRight, Download, Eye, FilePlus2, FileText, ListPlus, Maximize2,
  Minus, Plus, RefreshCw, RotateCcw, Save, Send, ShieldCheck, Trash2, X,
} from 'lucide-react'
import {
  api, downloadShutdownTemplateLogged, fetchBillPdf,
} from '../api'
import { useToast } from '../components/Toast'
import { Badge, Card, Field, Loading, Modal, Spinner, Tabs } from '../components/ui'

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
  division: '',
  division_region: '',
  feeder: '',
  location: '',
  date_of_works: '',
  start_time: '',
  end_time: '',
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
  { key: 'declaration', label: 'Declaration' },
  { key: 'copy', label: 'Copy Forwarded' },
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

function normalizeDocument(raw) {
  const next = { ...EMPTY_DOCUMENT, ...(raw || {}) }
  if (!Array.isArray(next.recipients)) next.recipients = []
  if (!next.date_of_works && next.shutdown_date) next.date_of_works = next.shutdown_date
  if (next.date_of_works && !next.shutdown_date) next.shutdown_date = next.date_of_works
  return next
}

const pad2 = (value) => {
  const digits = String(value == null ? '' : value).replace(/[^\d]/g, '')
  if (!digits) return '00'
  return digits.length === 1 ? `0${digits}` : digits.slice(0, 3)
}

function stepCount(value, delta) {
  const digits = String(value == null ? '' : value).replace(/[^\d]/g, '')
  const current = digits ? parseInt(digits, 10) : 0
  const next = Math.max(0, Math.min(999, current + delta))
  return String(next).padStart(2, '0')
}

const declarationDisplay = (raw, count) => String(raw || '').replace(/\{count\}/g, pad2(count))

function declarationFromEdit(raw, previous, value, count) {
  if (!String(previous || '').includes('{count}')) return value
  const token = pad2(count)
  const idx = value.indexOf(token)
  if (idx === -1) return value
  return value.slice(0, idx) + '{count}' + value.slice(idx + token.length)
}

export default function ShutdownTemplate() {
  const toast = useToast()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const editId = searchParams.get('id')
  const [fromList] = useState(() => new URLSearchParams(window.location.search).get('from') === 'list')

  const [document, setDocument] = useState(EMPTY_DOCUMENT)
  const [defaults, setDefaults] = useState(EMPTY_DOCUMENT)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [saveBusy, setSaveBusy] = useState(false)
  const [orders, setOrders] = useState([])
  const [divisions, setDivisions] = useState([])
  const [orderId, setOrderId] = useState('')
  const [loadedOrder, setLoadedOrder] = useState(null)
  const [workOrderId, setWorkOrderId] = useState(null)
  const [record, setRecord] = useState(null)
  const [preview, setPreview] = useState(null)
  const [resetOpen, setResetOpen] = useState(false)
  const [accordionOpen, setAccordionOpen] = useState(false)
  const [accordionTab, setAccordionTab] = useState('header')
  const [pane, setPane] = useState('form')
  const [livePreview, setLivePreview] = useState({ url: '', loading: false, error: '' })
  const previewUrlRef = useRef('')
  const liveUrlRef = useRef('')
  const liveSeqRef = useRef(0)
  const subjectRef = useRef(null)
  const accordionBodyRef = useRef(null)

  const applyDocument = useCallback((raw) => {
    setDocument(normalizeDocument(raw))
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    Promise.all([
      api.get('/templates/shutdown'),
      api.get('/orders').catch(() => []),
      api.get('/divisions?active=true').catch(() => []),
    ])
      .then(([loaded, orderRows, divisionRows]) => {
        if (cancelled) return
        const serverDefaults = normalizeDocument(loaded.defaults || loaded.document || {})
        setDefaults(serverDefaults)
        setOrders(Array.isArray(orderRows) ? orderRows : [])
        setDivisions(Array.isArray(divisionRows) ? divisionRows : [])
        if (editId) {
          return api.get(`/shutdowns/${editId}`).then((row) => {
            if (cancelled) return
            setRecord(row)
            setWorkOrderId(row.order_id || null)
            setLoadedOrder(row.order_ref ? { order_number: row.order_ref } : null)
            applyDocument({ ...serverDefaults, ...(row.document || {}), ...rowToDocumentFields(row) })
          })
        }
        if (!cancelled) {
          applyDocument((editId && fromList) ? serverDefaults : (readDraft() || serverDefaults))
        }
        return null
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
    const id = searchParams.get('id')
    if (!id) return undefined
    if (String(record?.id || '') === String(id)) return undefined
    let cancelled = false
    setBusy('load')
    api.get(`/shutdowns/${id}`)
      .then((row) => {
        if (cancelled) return
        setRecord(row)
        setWorkOrderId(row.order_id || null)
        setLoadedOrder(row.order_ref ? { order_number: row.order_ref } : null)
        applyDocument({ ...defaults, ...(row.document || {}), ...rowToDocumentFields(row) })
      })
      .catch((e) => {
        if (!cancelled) toast.error(e.message || 'Unable to open the shutdown.')
      })
      .finally(() => {
        if (!cancelled) setBusy('')
      })
    return () => { cancelled = true }
  }, [searchParams]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (loading) return
    writeDraft(document)
  }, [document, loading])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    if (liveUrlRef.current) URL.revokeObjectURL(liveUrlRef.current)
  }, [])

  const setField = (key, value) => setDocument((prev) => ({ ...prev, [key]: value }))

  const setDivision = (value) => setDocument((prev) => {
    const oldAuto = !prev.division_region || prev.division_region === prev.division
    return {
      ...prev,
      division: value,
      division_region: oldAuto ? value : prev.division_region,
    }
  })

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

  const autoGrowTextarea = (el) => {
    if (!el) return
    el.style.height = 'auto'
    const border = el.offsetHeight - el.clientHeight
    el.style.height = `${el.scrollHeight + border}px`
  }

  const autoGrowAccordionTextareas = useCallback(() => {
    const container = accordionBodyRef.current
    if (!container) return
    container.querySelectorAll('textarea[data-autogrow]').forEach(autoGrowTextarea)
  }, [])

  useEffect(() => {
    autoGrowSubject(subjectRef.current)
  }, [document.subject])

  const countText = pad2(document.workmen_count)
  const declarationValue = declarationDisplay(document.declaration_2, document.workmen_count)

  useEffect(() => {
    if (!accordionOpen) return undefined
    const frame = window.requestAnimationFrame(autoGrowAccordionTextareas)
    return () => window.cancelAnimationFrame(frame)
  }, [
    accordionOpen,
    accordionTab,
    autoGrowAccordionTextareas,
    declarationValue,
    document.declaration_1,
    document.declaration_2,
    document.verify_1,
    document.verify_2,
  ])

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
    const divisionName = (order.division_name || '').trim()
    const regionBits = [divisionName, order.work_location].map((v) => (v || '').trim()).filter(Boolean)
    setDocument((prev) => ({
      ...prev,
      contractor_name: (order.contractor_name || '').trim() || prev.contractor_name,
      loi_no: loi,
      subject: subject || prev.subject,
      division: divisionName || prev.division,
      division_region: regionBits.length ? regionBits.join(' / ') : prev.division_region,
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

  const buildPayload = (extra = {}) => ({
    document: normalizedDocument,
    shutdown_date: normalizedDocument.date_of_works || '',
    start_time: normalizedDocument.start_time || '',
    end_time: normalizedDocument.end_time || '',
    workmen_count: normalizedDocument.workmen_count || '',
    memo_no: normalizedDocument.memo_no || '',
    loi_no: normalizedDocument.loi_no || '',
    work_subject: normalizedDocument.subject || '',
    feeder: normalizedDocument.feeder || '',
    location: normalizedDocument.location || '',
    division: normalizedDocument.division || '',
    division_region: normalizedDocument.division_region || '',
    order_id: workOrderId || null,
    order_ref: loadedOrder?.order_number || '',
    ...extra,
  })

  const syncRecord = (saved) => {
    if (!saved) return
    setRecord(saved)
    if (saved.id && String(saved.id) !== String(editId || '')) {
      setSearchParams({ id: String(saved.id) }, { replace: true })
    }
  }

  const saveDraft = async () => {
    setSaveBusy(true)
    try {
      const payload = buildPayload()
      const saved = record?.id
        ? await api.put(`/shutdowns/${record.id}`, payload)
        : await api.post('/shutdowns', payload)
      syncRecord(saved)
      toast.success(saved.tracking_id ? `Draft saved (${saved.tracking_id}).` : 'Draft saved.')
    } catch (e) {
      toast.error(e.message || 'Unable to save the draft.')
    } finally {
      setSaveBusy(false)
    }
  }

  const issueShutdown = async () => {
    setSaveBusy(true)
    try {
      const payload = buildPayload({ issue: true })
      const saved = record?.id
        ? await api.put(`/shutdowns/${record.id}`, payload)
        : await api.post('/shutdowns', payload)
      syncRecord(saved)
      toast.success(`Issued shutdown ${saved.tracking_id} \u2014 added to Shutdown List.`)
    } catch (e) {
      toast.error(e.message || 'Unable to issue the shutdown.')
    } finally {
      setSaveBusy(false)
    }
  }

  const downloadPdf = async () => {
    setBusy('download')
    try {
      const result = await downloadShutdownTemplateLogged(normalizedDocument, record?.id || null)
      if (result.shutdownId) {
        const nextRecord = {
          ...(record || {}),
          id: Number(result.shutdownId),
          tracking_id: result.trackingId || record?.tracking_id || '',
          status: result.status || 'Issued',
        }
        setRecord(nextRecord)
        if (String(result.shutdownId) !== String(editId || '')) {
          setSearchParams({ id: String(result.shutdownId) }, { replace: true })
        }
        toast.success(`Logged ${result.trackingId || 'shutdown'} to Shutdown List & downloading PDF...`)
      } else {
        toast.success('Safety Induction Form downloaded.')
      }
    } catch (e) {
      toast.error(e.message || 'Unable to download the PDF.')
    } finally {
      setBusy('')
    }
  }

  const resetToDefaults = () => {
    applyDocument(defaults)
    setRecord(null)
    setWorkOrderId(null)
    setLoadedOrder(null)
    setOrderId('')
    try { localStorage.removeItem(DRAFT_KEY) } catch { /* ignore */ }
    setResetOpen(false)
    if (editId) navigate('/templates/shutdown', { replace: true })
    toast.success('Reset to the template defaults.')
  }

  const startNewForm = () => {
    setRecord(null)
    setWorkOrderId(null)
    setLoadedOrder(null)
    setOrderId('')
    applyDocument(defaults)
    try { localStorage.removeItem(DRAFT_KEY) } catch { /* ignore */ }
    setAccordionOpen(false)
    if (editId) navigate('/templates/shutdown', { replace: true })
  }

  useEffect(() => {
    if (loading) return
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
  }, [normalizedDocument, loading])

  const statusTone = record?.status === 'Issued' ? 'info' : (record?.status ? 'neutral' : 'neutral')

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
          <p>
            {record?.tracking_id
              ? <>Editing <strong>{record.tracking_id}</strong> <Badge tone={statusTone}>{record.status || 'Draft'}</Badge></>
              : 'Prepare, issue and download the single-page A4 Safety Induction Form.'}
          </p>
        </div>
        <div className="page-actions">
          <Link to="/templates/shutdown/list" className="btn btn-ghost">
            <FileText size={16} /> View Shutdown List
          </Link>
          <button type="button" className="btn btn-ghost" onClick={startNewForm} disabled={!!busy || saveBusy}>
            <FilePlus2 size={16} /> New Shutdown Form
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => setResetOpen(true)} disabled={!!busy || saveBusy}>
            <RotateCcw size={16} /> Reset to defaults
          </button>
          <button type="button" className="btn btn-ghost" onClick={showPreview} disabled={!!busy || saveBusy}>
            {busy === 'preview' ? <Spinner size={15} /> : <Eye size={16} />} Preview
          </button>
        </div>
      </div>

      <div className="shutdown-action-bar">
        <div className="shutdown-action-info">
          {record?.tracking_id ? (
            <Badge tone={statusTone}>{record.tracking_id} &middot; {record.status || 'Draft'}</Badge>
          ) : (
            <span className="shutdown-action-hint">Not logged yet. Save Draft, Issue Shutdown or Download PDF to add it to the Shutdown List.</span>
          )}
        </div>
        <div className="shutdown-action-btns">
          <button type="button" className="btn btn-ghost" onClick={saveDraft} disabled={!!busy || saveBusy}>
            {saveBusy ? <Spinner size={15} /> : <Save size={16} />} Save Draft
          </button>
          <button type="button" className="btn btn-ghost" onClick={downloadPdf} disabled={!!busy || saveBusy}>
            {busy === 'download' ? <Spinner size={15} /> : <Download size={16} />} Download PDF
          </button>
          <button type="button" className="btn btn-primary" onClick={issueShutdown} disabled={!!busy || saveBusy}>
            <Send size={16} /> Issue Shutdown
          </button>
        </div>
      </div>

      <div className="shutdown-mobile-tabs">
        <Tabs
          tabs={[
            { key: 'form', label: 'Form' },
            { key: 'preview', label: 'Preview' },
          ]}
          active={pane}
          onChange={setPane}
        />
      </div>

      <div className="shutdown-split" data-pane={pane}>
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
                  <option value="">No order \u2014 enter manual details</option>
                  {orders.map((order) => (
                    <option key={order.id} value={order.id}>{formatWorkOrderOption(order)}</option>
                  ))}
                </select>
                <button type="button" className="btn btn-ghost btn-sm" onClick={loadFromOrder} disabled={!orderId}>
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
                  <h3>Shutdown details</h3>
                  <p>Only the fields that change per shutdown. All values update the PDF live.</p>
                </div>
              </div>
            </div>
            <div className="card-body">
              <div className="form-grid shutdown-main-grid">
                <Field label="Shutdown Date">
                  <input
                    type="date"
                    className="input"
                    value={document.date_of_works || ''}
                    onChange={(e) => setField('date_of_works', e.target.value)}
                  />
                </Field>
                <Field label="Start Time">
                  <input
                    type="time"
                    className="input"
                    value={document.start_time || ''}
                    onChange={(e) => setField('start_time', e.target.value)}
                  />
                </Field>
                <Field label="End Time">
                  <input
                    type="time"
                    className="input"
                    value={document.end_time || ''}
                    onChange={(e) => setField('end_time', e.target.value)}
                  />
                </Field>
                <Field label="Workmen Count" hint={`Auto-inserts as ${countText} in the declaration.`}>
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
                  </div>
                </Field>
                <Field label="Memo No.">
                  <input className="input" value={document.memo_no} onChange={(e) => setField('memo_no', e.target.value)} />
                </Field>
                <Field label="L.O.I. / E.O. / P.O. No.">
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
                  <input className="input" value={document.location} placeholder="Optional \u2014 blank line if empty"
                    onChange={(e) => setField('location', e.target.value)} />
                </Field>
                <Field label="Division / Region" className="span-2" hint="Used for Division-wise Summary grouping.">
                  <input
                    className="input shutdown-wide"
                    list="shutdown-divisions"
                    value={document.division}
                    placeholder="Select or type a division"
                    onChange={(e) => setDivision(e.target.value)}
                  />
                  <datalist id="shutdown-divisions">
                    {divisions.map((d) => (
                      <option key={d.id || d.name} value={d.name} />
                    ))}
                  </datalist>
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
                  <small>Office header lines, name of work, declaration wording, copy-forwarded list and signature labels.</small>
                </span>
              </span>
              <span className="shutdown-accordion-tag">{accordionOpen ? 'Hide' : 'Open'}</span>
            </button>
            {accordionOpen && (
              <div className="shutdown-accordion-body" ref={accordionBodyRef}>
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
                    <Field label="Office line 1" className="span-2">
                      <input className="input shutdown-wide" value={document.office_line1} onChange={(e) => setField('office_line1', e.target.value)} />
                    </Field>
                    <Field label="Office line 2" className="span-2">
                      <input className="input shutdown-wide" value={document.office_line2} onChange={(e) => setField('office_line2', e.target.value)} />
                    </Field>
                    <Field label="Name of the Contractor / Agency" className="span-2">
                      <input className="input" value={document.contractor_name} onChange={(e) => setField('contractor_name', e.target.value)} />
                    </Field>
                    <Field label="Address" className="span-2">
                      <input className="input" value={document.address} onChange={(e) => setField('address', e.target.value)} />
                    </Field>
                    <Field label="Duration of Works">
                      <input className="input" value={document.duration} onChange={(e) => setField('duration', e.target.value)} />
                    </Field>
                    <Field label="Division / Region line (as printed)">
                      <input className="input" value={document.division_region} onChange={(e) => setField('division_region', e.target.value)} />
                    </Field>
                  </div>
                )}
                {accordionTab === 'declaration' && (
                  <div className="form-grid shutdown-accordion-grid">
                    <div className="shutdown-accordion-badge-row span-2">
                      <Badge tone="info">Workmen count auto-inserts</Badge>
                    </div>
                    <Field label="Declaration paragraph 1" className="span-2">
                      <textarea
                        className="textarea shutdown-autogrow shutdown-autogrow-tall"
                        rows={4}
                        data-autogrow
                        value={document.declaration_1}
                        onChange={(e) => {
                          setField('declaration_1', e.target.value)
                          autoGrowTextarea(e.target)
                        }}
                      />
                    </Field>
                    <Field label="Declaration paragraph 2" className="span-2" hint={`The workmen count (${countText}) is inserted automatically in both the editor and the PDF.`}>
                      <textarea
                        className="textarea shutdown-autogrow shutdown-autogrow-tall"
                        rows={4}
                        data-autogrow
                        value={declarationValue}
                        onChange={(e) => {
                          setField(
                            'declaration_2',
                            declarationFromEdit(document.declaration_2, document.declaration_2, e.target.value, document.workmen_count),
                          )
                          autoGrowTextarea(e.target)
                        }}
                      />
                    </Field>
                    <Field label="Contractor signature label" className="span-2">
                      <input className="input" value={document.contractor_sig_label} onChange={(e) => setField('contractor_sig_label', e.target.value)} />
                    </Field>
                    <Field label="Verification line 1" className="span-2">
                      <textarea
                        className="textarea shutdown-autogrow"
                        rows={3}
                        data-autogrow
                        value={document.verify_1}
                        onChange={(e) => {
                          setField('verify_1', e.target.value)
                          autoGrowTextarea(e.target)
                        }}
                      />
                    </Field>
                    <Field label="Verification line 2" className="span-2">
                      <textarea
                        className="textarea shutdown-autogrow"
                        rows={3}
                        data-autogrow
                        value={document.verify_2}
                        onChange={(e) => {
                          setField('verify_2', e.target.value)
                          autoGrowTextarea(e.target)
                        }}
                      />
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
        <p className="confirm-text">All edits and the saved draft will be discarded and the original Safety Induction Form values restored. Any logged shutdown stays in the Shutdown List.</p>
      </Modal>
    </>
  )
}

function rowToDocumentFields(row) {
  return {
    date_of_works: row.shutdown_date || '',
    shutdown_date: row.shutdown_date || '',
    start_time: row.start_time || '',
    end_time: row.end_time || '',
    division: row.division || '',
    division_region: row.division_region || '',
    location: row.location || '',
    feeder: row.feeder || '',
    loi_no: row.loi_no || '',
    memo_no: row.memo_no || '',
    subject: row.work_subject || row.subject || '',
    workmen_count: row.workmen_count || '',
  }
}
