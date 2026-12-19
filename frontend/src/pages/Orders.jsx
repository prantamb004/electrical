import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Plus, Eye, Pencil, Trash2, ClipboardList, ArrowUpDown, IndianRupee, CheckCircle2,
  FileText, AlertTriangle,
} from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, ConfirmDialog, Modal, Field, Spinner, Progress, Tabs,
} from '../components/ui'
import { inr, inr2, fmtDate, statusTone, todayISO, addDays, orgPayload, siteLabel } from '../utils'
import OrgSiteFields, { OrgSiteFilters } from '../components/OrgSiteFields'
import { useSettings } from '../settings'
import { useAuth } from '../auth'
import {
  runExtract, flattenFields,
  mapExtractRows, assignDescriptions, mergeServiceRows, mergeExtractedFields, flagDuplicateCodes,
  EXTRACT_FORM_FIELDS, valuesEqual, blankRow, isExcelJob, reparseSheet, lineCalc, previewExtractJob,
  ExcelSheetSection, emptySheet, gridFromJob, rowsFromGrid, applyAmountCalcs, orderValueCalcs,
  parseSundryPercent,
} from './OrderExtract'

const STATUSES = ['Open', 'In Progress', 'On Hold', 'Completed', 'Cancelled', 'Closed']

const blank = {
  order_number: '', order_date: todayISO(), client_name: '', company_client_id: '', vendor_code: '', project_name: '', division_id: '',
  supply_id: '', substation_id: '',
  work_location: '', description: '', labour_value: '', scheme_value: '', start_date: todayISO(),
  expected_end_date: addDays(todayISO(), 60), status: 'Open', remarks: '',
  contractor_name: '', plant: '', store_name: '', po_number: '', memo_number: '', wbs_number: '',
  project_id: '', network_number: '', reservation_number: '', serial_number: '', reference_number: '',
  req_no: '',
  po_date: '', due_date: '', completion_date: '', tax_amount: '', document_total: '',
  sundry_charges_percent: 0,
  supervision_charges_percent: 10,
  cess_percent: 1,
}

const FIELD_LABELS = Object.fromEntries(EXTRACT_FORM_FIELDS)

function formFromOrder(initial, divisions, defaultContractor = '') {
  if (!initial) return { ...blank, contractor_name: defaultContractor, division_id: divisions[0]?.id || '' }
  return {
    order_number: initial.order_number || '', order_date: initial.order_date || todayISO(),
    client_name: initial.client_name || '', company_client_id: initial.company_client_id || '',
    vendor_code: initial.vendor_code || '', project_name: initial.project_name || '',
    division_id: initial.division_id || '', supply_id: initial.supply_id || '',
    substation_id: initial.substation_id || '', work_location: initial.work_location || '',
    description: initial.description || '', labour_value: initial.labour_value ?? '',
    scheme_value: initial.scheme_value ?? '',
    start_date: initial.start_date || '', expected_end_date: initial.expected_end_date || '',
    status: initial.status || 'Open', remarks: initial.remarks || '',
    contractor_name: initial.contractor_name || '', plant: initial.plant || '',
    store_name: initial.store_name || '', po_number: initial.po_number || '',
    memo_number: initial.memo_number || '', wbs_number: initial.wbs_number || '',
    project_id: initial.project_id || '', network_number: initial.network_number || '',
    reservation_number: initial.reservation_number || '', serial_number: initial.serial_number || '',
    reference_number: initial.reference_number || '', req_no: initial.req_no || '', po_date: initial.po_date || '',
    due_date: initial.due_date || initial.commencement_date || '',
    completion_date: initial.completion_date || '', tax_amount: initial.tax_amount ?? '',
    document_total: initial.document_total ?? '',
    sundry_charges_percent: initial.sundry_charges_percent ?? 0,
    supervision_charges_percent: initial.supervision_charges_percent ?? 0,
    cess_percent: initial.cess_percent ?? 0,
  }
}

function isDefaultValue(key, value) {
  if (value == null || String(value).trim() === '') return true
  if (key === 'order_date' || key === 'start_date') return value === todayISO()
  if (key === 'expected_end_date') return value === addDays(todayISO(), 60)
  if (key === 'status') return value === 'Open'
  if (['labour_value', 'scheme_value', 'tax_amount', 'document_total'].includes(key)) return Number(value) === 0
  return false
}

export function OrderForm({ open, onClose, initial, divisions, clients, onSaved, extractSeed }) {
  const { settings } = useSettings() || {}
  const { user } = useAuth()
  const isAdmin = (user?.role || '').toLowerCase() === 'admin'
  const defaultContractor = (settings?.company_name || '').trim()
  const [form, setForm] = useState(blank)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [serverError, setServerError] = useState('')
  const [extractBusy, setExtractBusy] = useState('')
  const [serviceJob, setServiceJob] = useState(null)
  const [descJob, setDescJob] = useState(null)
  const [serviceRows, setServiceRows] = useState([])
  const [descRows, setDescRows] = useState([])
  const [serviceGrid, setServiceGrid] = useState(emptySheet('service'))
  const [descGrid, setDescGrid] = useState(emptySheet('description'))
  const [serviceSheetCache, setServiceSheetCache] = useState({})
  const [descSheetCache, setDescSheetCache] = useState({})
  const [conflicts, setConflicts] = useState([])
  const [manual, setManual] = useState({})
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [materialsReady, setMaterialsReady] = useState(false)
  const [fieldMeta, setFieldMeta] = useState({})
  const toast = useToast()

  const splitRows = (rows) => {
    const mapped = mapExtractRows(rows)
    const service = mapped.filter((r) => (r.kind || 'material_service') !== 'material_description')
    const desc = mapped.filter((r) => r.kind === 'material_description')
    if (desc.length || mapped.some((r) => r.kind === 'material_description')) {
      return { service, desc }
    }
    return {
      service: mapped,
      desc: mapped.filter((r) => r.material_description).map((r) => ({
        ...blankRow('material_description'), serial_no: r.serial_no,
        material_code: r.material_code, material_description: r.material_description,
        flags: r.flags || [], _derived: true,
      })),
    }
  }

  const collectFieldMeta = (jobs) => {
    const meta = {}
    ;(jobs || []).forEach((job) => {
      const src = job?.extracted?.fields || {}
      Object.entries(src).forEach(([key, info]) => {
        const val = info && typeof info === 'object' ? info.value : info
        const packed = typeof info === 'object' && info ? { ...info, job_id: job.id } : { value: info, job_id: job.id }
        if (val == null || String(val).trim() === '') return
        if (!meta[key] || (packed.confidence === 'high' && meta[key].confidence !== 'high')) {
          meta[key] = packed
        }
      })
    })
    setFieldMeta(meta)
  }

  const seedFromJobs = (service, desc) => {
    const serviceFields = isExcelJob(service) ? {} : flattenFields(service?.extracted || {})
    const descFields = isExcelJob(desc) ? {} : flattenFields(desc?.extracted || {})
    const merged = mergeExtractedFields(serviceFields, descFields)
    setForm((current) => {
      const next = { ...current }
      EXTRACT_FORM_FIELDS.forEach(([key]) => {
        if (key === 'order_number') return
        const incoming = merged.fields[key]
        if (incoming == null || String(incoming).trim() === '') return
        next[key] = incoming
      })
      const divisionName = merged.fields.division
      if (divisionName) {
        const match = divisions.find((d) => d.name.toLowerCase() === String(divisionName).toLowerCase())
        if (match) next.division_id = match.id
      }
      if (merged.fields.completion_date && isDefaultValue('expected_end_date', next.expected_end_date)) {
        next.expected_end_date = merged.fields.completion_date
      } else if (merged.fields.due_date && isDefaultValue('expected_end_date', next.expected_end_date) && !merged.fields.completion_date) {
        next.expected_end_date = merged.fields.due_date
      }
      if (merged.fields.client_name) {
        const matched = (clients || []).find((c) => (c.name || '').toLowerCase() === String(merged.fields.client_name).trim().toLowerCase())
        if (matched) {
          next.company_client_id = matched.id
          next.client_name = matched.name
          next.vendor_code = matched.vendor_code || ''
        }
      }
      return next
    })
    setConflicts(merged.conflicts.map((c) => ({ ...c, label: FIELD_LABELS[c.key] || c.key })))
    if (service) applyJobRows(service, 'material_service', { replace: true })
    if (desc) applyJobRows(desc, 'material_description', { replace: true })
    collectFieldMeta([service, desc].filter(Boolean))
    setMaterialsReady(true)
  }

  useEffect(() => {
    if (!open) return
    setErrors({}); setServerError(''); setConflicts([]); setManual({})
    setServiceJob(null); setDescJob(null); setExtractBusy('')
    setServiceGrid(emptySheet('service')); setDescGrid(emptySheet('description'))
    setServiceSheetCache({}); setDescSheetCache({})
    setConfirmOpen(false); setMaterialsReady(!initial?.id)
    setFieldMeta({})
    setForm(formFromOrder(initial, divisions, defaultContractor))
    if (extractSeed?.serviceJob || extractSeed?.descJob) {
      seedFromJobs(extractSeed.serviceJob, extractSeed.descJob)
      return
    }
    if (initial?.id) {
      Promise.all([
        api.get(`/orders/${initial.id}/materials`),
        api.get(`/orders/${initial.id}/extract-jobs`).catch(() => []),
      ]).then(async ([rows, jobs]) => {
        const { service, desc } = splitRows(rows)
        setServiceRows(flagDuplicateCodes(service))
        setDescRows(desc)
        const list = await Promise.all((jobs || []).map((j) => api.get(`/extract-jobs/${j.id}`).catch(() => j)))
        const svc = list.find((j) => (j.kind || 'material_service') === 'material_service') || null
        const dsc = list.find((j) => j.kind === 'material_description') || null
        setServiceJob(svc)
        setDescJob(dsc)
        setServiceGrid(applyAmountCalcs(gridFromJob(svc, service, 'service'), { kind: 'material_service' }))
        setDescGrid(applyAmountCalcs(gridFromJob(dsc, desc.filter((r) => !r._derived), 'description'), { kind: 'material_description' }))
        collectFieldMeta(list)
        setMaterialsReady(true)
      }).catch(() => { setServiceRows([]); setDescRows([]); setServiceGrid(emptySheet('service')); setDescGrid(emptySheet('description')); setMaterialsReady(false) })
    } else {
      setServiceRows([]); setDescRows([])
      setServiceGrid(emptySheet('service')); setDescGrid(emptySheet('description'))
    }
  }, [open, initial, extractSeed]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open || initial?.id) return
    let cancelled = false
    const date = form.order_date || todayISO()
    api.get(`/orders/next-number?order_date=${encodeURIComponent(date)}`)
      .then((d) => {
        if (cancelled) return
        setForm((f) => (f.order_number === d.order_number ? f : { ...f, order_number: d.order_number || '' }))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [open, initial, form.order_date]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (k, v) => {
    setForm((f) => ({ ...f, [k]: v }))
    setManual((m) => ({ ...m, [k]: true }))
    setConflicts((list) => list.filter((c) => c.key !== k))
  }

  const selectClient = (id) => {
    const match = (clients || []).find((c) => String(c.id) === String(id))
    setForm((f) => ({
      ...f,
      company_client_id: id,
      client_name: match?.name || '',
      vendor_code: match?.vendor_code || '',
    }))
    setManual((m) => ({ ...m, client_name: true, company_client_id: true }))
    setConflicts((list) => list.filter((c) => c.key !== 'client_name' && c.key !== 'company_client_id'))
  }

  const matchClient = (name) => {
    if (!name) return null
    const needle = String(name).trim().toLowerCase()
    return (clients || []).find((c) => (c.name || '').toLowerCase() === needle) || null
  }

  const applyFields = (extracted) => {
    const nextConflicts = []
    setForm((current) => {
      const next = { ...current }
      EXTRACT_FORM_FIELDS.forEach(([key]) => {
        if (key === 'order_number') return
        const incoming = extracted[key]
        if (incoming == null || String(incoming).trim() === '') return
        const existing = current[key]
        const untouched = !manual[key] && isDefaultValue(key, existing)
        if (untouched) {
          next[key] = incoming
          return
        }
        if (!valuesEqual(existing, incoming)) {
          nextConflicts.push({
            key,
            label: FIELD_LABELS[key] || key,
            current: existing,
            extracted: incoming,
          })
        }
      })
      const divisionName = extracted.division
      if (divisionName && !manual.division_id) {
        const match = divisions.find((d) => d.name.toLowerCase() === String(divisionName).toLowerCase())
        if (match && (!current.division_id || isDefaultValue('division_id', current.division_id))) {
          next.division_id = match.id
        }
      }
      if (extracted.completion_date && !manual.expected_end_date && isDefaultValue('expected_end_date', current.expected_end_date)) {
        next.expected_end_date = extracted.completion_date
      } else if (extracted.due_date && !manual.expected_end_date && isDefaultValue('expected_end_date', current.expected_end_date) && !extracted.completion_date) {
        next.expected_end_date = extracted.due_date
      }
      if (next.client_name) {
        const matched = matchClient(next.client_name)
        if (matched) {
          next.company_client_id = matched.id
          next.client_name = matched.name
          next.vendor_code = matched.vendor_code || ''
        }
      }
      return next
    })
    setConflicts((list) => {
      const keys = new Set(nextConflicts.map((c) => c.key))
      return [...list.filter((c) => !keys.has(c.key)), ...nextConflicts]
    })
  }

  const applyServiceRows = (incoming, replace = false) => {
    setServiceRows((prev) => flagDuplicateCodes(replace ? incoming : mergeServiceRows(prev, incoming)))
  }

  const applyJobRows = (job, kind, { replace = false } = {}) => {
    const extracted = job.extracted || job.reviewed || {}
    const rows = mapExtractRows(extracted.materials).map((r) => ({
      ...r, kind, extract_job_id: job.id, source: isExcelJob(job) ? 'Excel' : (r.source || 'Extracted'),
    }))
    const mode = kind === 'material_description' ? 'description' : 'service'
    const grid = applyAmountCalcs(gridFromJob(job, rows, mode), { kind: mode === 'description' ? 'material_description' : 'material_service' })
    const sheetName = extracted.sheet || job.sheet || ''
    const otherGrids = extracted.sheet_grids || {}
    if (kind === 'material_service') {
      setServiceJob(job)
      applyServiceRows(rows, replace || isExcelJob(job))
      setServiceGrid(grid)
      setServiceSheetCache((prev) => ({ ...otherGrids, ...prev, ...(sheetName ? { [sheetName]: grid } : {}) }))
    } else {
      setDescJob(job)
      setDescRows(rows)
      setDescGrid(grid)
      setDescSheetCache((prev) => ({ ...otherGrids, ...prev, ...(sheetName ? { [sheetName]: grid } : {}) }))
    }
    return rows
  }

  const onUpload = async (file, kind) => {
    if (!file) return
    setExtractBusy(kind)
    try {
      const job = await runExtract(file, { orderId: initial?.id, toast, kind, excelOnly: true, silent: true })
      if (!job) return
      if (kind === 'material_service') setServiceSheetCache({})
      else setDescSheetCache({})
      if (!isExcelJob(job)) applyFields(flattenFields(job.extracted || {}))
      const rows = applyJobRows(job, kind, { replace: true })
      collectFieldMeta([
        kind === 'material_service' ? job : serviceJob,
        kind === 'material_description' ? job : descJob,
      ].filter(Boolean))
      const label = kind === 'material_service' ? 'Material / Service' : 'Description of Material'
      toast.success(`Imported ${rows.length} ${label} row${rows.length === 1 ? '' : 's'}`)
      ;(job.warnings || []).slice(0, 2).forEach((w) => toast.info(w))
    } catch (e) { toast.error(e.message) } finally { setExtractBusy('') }
  }

  const onSheetChange = async (kind, sheet) => {
    const current = kind === 'material_service' ? serviceJob : descJob
    if (!current?.id || !sheet) return
    const currentName = current.extracted?.sheet || current.sheet || ''
    if (kind === 'material_service') {
      if (currentName) setServiceSheetCache((prev) => ({ ...prev, [currentName]: serviceGrid }))
      if (serviceSheetCache[sheet]) {
        const grid = applyAmountCalcs(serviceSheetCache[sheet], { kind: 'material_service' })
        setServiceGrid(grid)
        setServiceRows(flagDuplicateCodes(rowsFromGrid(grid, 'material_service', { extract_job_id: current.id, source: 'Excel' })))
        setServiceJob({ ...current, extracted: { ...(current.extracted || {}), sheet } })
        return
      }
    } else {
      if (currentName) setDescSheetCache((prev) => ({ ...prev, [currentName]: descGrid }))
      if (descSheetCache[sheet]) {
        const grid = applyAmountCalcs(descSheetCache[sheet], { kind: 'material_description' })
        setDescGrid(grid)
        setDescRows(rowsFromGrid(grid, 'material_description', { extract_job_id: current.id, source: 'Excel' }))
        setDescJob({ ...current, extracted: { ...(current.extracted || {}), sheet } })
        return
      }
    }
    setExtractBusy(kind)
    try {
      const job = await reparseSheet(current.id, sheet)
      const rows = applyJobRows(job, kind, { replace: true })
      toast.success(`Loaded ${rows.length} row${rows.length === 1 ? '' : 's'} from ${sheet}`)
    } catch (e) { toast.error(e.message) } finally { setExtractBusy('') }
  }

  const onServiceGridChange = (grid) => {
    const next = applyAmountCalcs(grid, { kind: 'material_service' })
    setServiceGrid(next)
    setServiceRows(flagDuplicateCodes(rowsFromGrid(next, 'material_service', {
      extract_job_id: serviceJob?.id, source: isExcelJob(serviceJob) ? 'Excel' : 'Extracted',
    })))
  }

  const onDescGridChange = (grid) => {
    const next = applyAmountCalcs(grid, { kind: 'material_description' })
    setDescGrid(next)
    setDescRows(rowsFromGrid(next, 'material_description', {
      extract_job_id: descJob?.id, source: isExcelJob(descJob) ? 'Excel' : 'Extracted',
    }))
  }

  const combinedRows = useMemo(() => {
    if (!descRows.length) return flagDuplicateCodes(serviceRows)
    if (!serviceRows.length) return flagDuplicateCodes(descRows)
    return flagDuplicateCodes(assignDescriptions(serviceRows, descRows))
  }, [serviceRows, descRows])

  const unmatchedCount = combinedRows.filter((r) => (r.flags || []).includes('unmatched_description') || (r.flags || []).includes('ambiguous_code')).length
  const hasExtract = !!(serviceJob || descJob)
  const excelOnly = [serviceJob, descJob].filter(Boolean).every((j) => isExcelJob(j))
  const needsConfirm = hasExtract && !excelOnly
  const lineFlags = combinedRows.filter((r) => (r.flags || []).length || Number(r.quantity) < 0 || Number(r.unit_rate) < 0).length
  const printedTotal = serviceRows.reduce((s, r) => s + (Number(r.total_amount) || 0), 0)
  const calcTotal = serviceRows.reduce((s, r) => s + (lineCalc(r) || 0), 0)
  const valueCalcs = useMemo(
    () => orderValueCalcs(serviceGrid, descGrid, {
      sundryPercent: form.sundry_charges_percent,
      supervisionPercent: form.supervision_charges_percent,
      cessPercent: form.cess_percent,
    }),
    [serviceGrid, descGrid, form.sundry_charges_percent, form.supervision_charges_percent, form.cess_percent],
  )
  const totalMismatch = form.document_total !== '' && form.document_total != null
    && Math.abs(Number(form.document_total) - calcTotal) > 1
  const fieldClass = (key, extra = '') => {
    const conf = fieldMeta[key]?.confidence
    const empty = !String(form[key] ?? '').trim()
    const missing = hasExtract && empty && (key === 'client_name' || key === 'project_name')
    return `${extra} ${conf === 'low' && !empty ? 'is-low' : ''} ${missing ? 'is-missing' : ''}`.trim()
  }
  const fieldHint = (key) => {
    const info = fieldMeta[key]
    const bits = []
    if (key === 'order_number') {
      bits.push(initial?.id ? 'Assigned when the order was created' : 'Generated from the order date (Indian financial year)')
    }
    if (info?.source_label && key !== 'order_number') bits.push(`From “${info.source_label}”`)
    if (info?.confidence === 'low') bits.push('Low-confidence OCR — review before saving')
    return bits.join(' · ')
  }
  const openSource = (key) => {
    const jobId = fieldMeta[key]?.job_id
    const job = [serviceJob, descJob].find((j) => j?.id === jobId)
    if (job) previewExtractJob(job)
  }

  const validate = () => {
    const e = {}
    if (initial?.id && !form.order_number.trim()) e.order_number = 'Order number is required'
    if (!form.company_client_id && !form.client_name.trim() && !form.project_name.trim()) e.client_name = 'Select a company / client or enter a project name'
    if (Number(valueCalcs.labour_value) < 0) e.labour_value = 'Labour value cannot be negative'
    if (Number(valueCalcs.scheme_value) < 0) e.scheme_value = 'Scheme value cannot be negative'
    if (form.start_date && form.expected_end_date && form.expected_end_date < form.start_date) {
      e.expected_end_date = 'End date must be after start date'
    }
    if (form.due_date && form.completion_date && form.completion_date < form.due_date) {
      e.completion_date = 'Date of completion must not be earlier than date of commencement'
    }
    if (parseSundryPercent(form.sundry_charges_percent) == null) e.sundry_charges_percent = 'Sundry charges cannot be negative'
    if (parseSundryPercent(form.supervision_charges_percent) == null) e.supervision_charges_percent = 'Supervision charges cannot be negative'
    if (parseSundryPercent(form.cess_percent) == null) e.cess_percent = 'Cess cannot be negative'
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const requestSave = () => {
    if (!validate()) return
    if (needsConfirm) { setConfirmOpen(true); return }
    submit()
  }

  const submit = async () => {
    setBusy(true); setServerError('')
    try {
      const payload = {
        ...form,
        ...orgPayload(form),
        labour_value: valueCalcs.labour_value,
        scheme_value: valueCalcs.scheme_value,
        tax_amount: valueCalcs.tax_amount,
        document_total: form.document_total === '' ? 0 : Number(form.document_total) || 0,
        sundry_charges_percent: parseSundryPercent(form.sundry_charges_percent) ?? 0,
        supervision_charges_percent: parseSundryPercent(form.supervision_charges_percent) ?? 0,
        cess_percent: parseSundryPercent(form.cess_percent) ?? 0,
      }
      if (materialsReady || hasExtract) {
        payload.extract_job_ids = [serviceJob?.id, descJob?.id].filter(Boolean)
        const serialize = (rows, kind) => rows.map((r, i) => ({
          ...r,
          kind,
          extract_job_id: r.extract_job_id || (kind === 'material_description' ? descJob?.id : serviceJob?.id) || null,
          row_index: i,
          quantity: r.quantity === '' ? null : Number(r.quantity),
          total_quantity: r.total_quantity === '' ? null : Number(r.total_quantity),
          unit_rate: r.unit_rate === '' ? null : Number(r.unit_rate),
          basic_amount: r.basic_amount === '' ? null : Number(r.basic_amount),
          cgst: r.cgst === '' ? null : Number(r.cgst),
          sgst: r.sgst === '' ? null : Number(r.sgst),
          igst: r.igst === '' ? null : Number(r.igst),
          other_charges: r.other_charges === '' ? null : Number(r.other_charges),
          total_amount: r.total_amount === '' ? null : Number(r.total_amount),
        }))
        payload.service_materials = serialize(
          serviceGrid.headers?.length ? rowsFromGrid(serviceGrid, 'material_service', { extract_job_id: serviceJob?.id, source: isExcelJob(serviceJob) ? 'Excel' : 'Extracted' }) : serviceRows,
          'material_service',
        )
        const descToSave = (descGrid.headers?.length
          ? rowsFromGrid(descGrid, 'material_description', { extract_job_id: descJob?.id, source: isExcelJob(descJob) ? 'Excel' : 'Extracted' })
          : descRows).filter((r) => !r._derived)
        if (descJob || descToSave.length || descGrid.headers?.length) {
          payload.description_materials = serialize(descToSave, 'material_description')
        }
        if (serviceGrid.headers?.length) payload.service_grid = applyAmountCalcs(serviceGrid, { kind: 'material_service' })
        if (descGrid.headers?.length) payload.description_grid = applyAmountCalcs(descGrid, { kind: 'material_description' })
      }
      const saved = initial ? await api.put(`/orders/${initial.id}`, payload) : await api.post('/orders', payload)
      toast.success(initial ? 'Order updated' : `${saved.order_number} created`)
      onSaved(saved, { created: !initial })
    } catch (err) { setServerError(err.message) } finally { setBusy(false); setConfirmOpen(false) }
  }

  return (
    <Modal open={open} onClose={onClose} size="xl"
      title={initial ? `Edit ${initial.order_number}` : (hasExtract && !excelOnly ? 'Review extracted order' : 'Create work order')}
      subtitle={hasExtract
        ? 'Review extracted fields and tables. Nothing is saved until you click Save order.'
        : 'Enter work order details, then upload Excel files for Material / Service and Description of Material.'}
      footer={<>
        <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" onClick={requestSave} disabled={busy || !!extractBusy}>
          {busy ? <Spinner size={15} /> : initial ? 'Save changes' : 'Save order'}
        </button>
      </>}>
      {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
      {extractBusy && <div className="alert alert-info mb-16"><Spinner size={15} /> Reading {extractBusy === 'material_service' ? 'Material / Service' : 'Description of Material'} document...</div>}
      {hasExtract && !initial?.id && (
        <div className="alert alert-info mb-16">Work order number is generated automatically from the order date. Nothing is stored until you confirm.</div>
      )}
      {conflicts.length > 0 && (
        <div className="alert alert-warn mb-16">
          <AlertTriangle size={15} /> Extracted values differ from fields already on this form. Keep the current value or use the extracted one.
          <div className="conflict-list">
            {conflicts.map((c) => (
              <div key={c.key} className="conflict-row">
                <span><strong>{c.label}</strong> · current “{String(c.current || '—')}” · extracted “{String(c.extracted || '—')}”</span>
                <span className="page-actions">
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConflicts((list) => list.filter((x) => x.key !== c.key))}>Keep current</button>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => { set(c.key, c.extracted); setConflicts((list) => list.filter((x) => x.key !== c.key)) }}>Use extracted</button>
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
      <section className="order-details-section">
        <div className="order-sheet-head">
          <div>
            <h4>Work Order Details</h4>
            <p>Order number is generated automatically. Enter the site, values and dates. Spreadsheet uploads sit in the sections below.</p>
          </div>
        </div>
      <div className="form-grid cols-3">
        <Field label="Order number" required error={errors.order_number} hint={fieldHint('order_number')}>
          <div className="extract-field">
            <input className={`input ${errors.order_number ? 'invalid' : ''} ${fieldClass('order_number')}`} value={form.order_number}
              readOnly placeholder="IS/26-27/001" />
          </div>
        </Field>
        <Field label="Order date" hint={fieldHint('order_date')}>
          <input type="date" className={`input ${fieldClass('order_date')}`} value={form.order_date}
            onChange={(e) => set('order_date', e.target.value)} onFocus={() => openSource('order_date')} />
        </Field>
        <OrgSiteFields form={form} setForm={(updater) => setForm((f) => (typeof updater === 'function' ? updater(f) : updater))} divisions={divisions} />
        <Field label="Client / Department" error={errors.client_name} hint={fieldHint('client_name') || 'Select from Company / Client master'}>
          <select className={`select ${errors.client_name ? 'invalid' : ''} ${fieldClass('client_name')}`}
            value={form.company_client_id || ''}
            onChange={(e) => selectClient(e.target.value)}
            onFocus={() => openSource('client_name')}>
            <option value="">Select company / client</option>
            {(clients || []).filter((c) => c.active || String(c.id) === String(form.company_client_id)).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Vendor Code" hint="From Company / Client master">
          <input className="input" value={form.vendor_code || ''} readOnly placeholder="Auto-filled from selected client" />
        </Field>
        <Field label="Project name" className="span-2" hint={fieldHint('project_name')}>
          <input className={`input ${fieldClass('project_name')}`} value={form.project_name}
            onChange={(e) => set('project_name', e.target.value)} placeholder="Sai Residency - Tower B"
            onFocus={() => openSource('project_name')} />
        </Field>
        <Field label="Work location" className="span-2" hint={fieldHint('work_location')}>
          <input className={`input ${fieldClass('work_location')}`} value={form.work_location}
            onChange={(e) => set('work_location', e.target.value)} placeholder="Baner, Pune"
            onFocus={() => openSource('work_location')} />
        </Field>
        <Field label="Status">
          <select className="select" value={form.status} onChange={(e) => set('status', e.target.value)}>
            {STATUSES.map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Start date">
          <input type="date" className="input" value={form.start_date} onChange={(e) => set('start_date', e.target.value)} />
        </Field>
        <Field label="Expected completion" error={errors.expected_end_date}>
          <input type="date" className={`input ${errors.expected_end_date ? 'invalid' : ''}`} value={form.expected_end_date}
            onChange={(e) => set('expected_end_date', e.target.value)} />
        </Field>
        <Field label="Work description" className="span-3" hint={fieldHint('description')}>
          <textarea className={`textarea ${fieldClass('description')}`} value={form.description}
            onChange={(e) => set('description', e.target.value)}
            placeholder="Scope of work covered by this order..." onFocus={() => openSource('description')} />
        </Field>
        <Field label="Remarks" className="span-3">
          <input className="input" value={form.remarks} onChange={(e) => set('remarks', e.target.value)} />
        </Field>
        <Field label="Contractor" hint={fieldHint('contractor_name')}>
          <input className={`input ${fieldClass('contractor_name')}`} value={form.contractor_name || ''}
            onChange={(e) => set('contractor_name', e.target.value)} onFocus={() => openSource('contractor_name')} />
        </Field>
        <Field label="Plant" hint={fieldHint('plant')}>
          <input className={`input ${fieldClass('plant')}`} value={form.plant || ''}
            onChange={(e) => set('plant', e.target.value)} onFocus={() => openSource('plant')} />
        </Field>
        <Field label="Store" hint={fieldHint('store_name')}>
          <input className={`input ${fieldClass('store_name')}`} value={form.store_name || ''}
            onChange={(e) => set('store_name', e.target.value)} onFocus={() => openSource('store_name')} />
        </Field>
        <Field label="Req No" hint={fieldHint('req_no')}>
          <input className={`input ${fieldClass('req_no')}`} value={form.req_no || ''}
            onChange={(e) => set('req_no', e.target.value)} onFocus={() => openSource('req_no')} />
        </Field>
        <Field label="PO number" hint={fieldHint('po_number')}>
          <input className={`input ${fieldClass('po_number')}`} value={form.po_number || ''}
            onChange={(e) => set('po_number', e.target.value)} onFocus={() => openSource('po_number')} />
        </Field>
        <Field label="Memo number" hint={fieldHint('memo_number')}>
          <input className={`input ${fieldClass('memo_number')}`} value={form.memo_number || ''}
            onChange={(e) => set('memo_number', e.target.value)} onFocus={() => openSource('memo_number')} />
        </Field>
        <Field label="E Office Number" hint={fieldHint('wbs_number')}>
          <input className={`input ${fieldClass('wbs_number')}`} value={form.wbs_number || ''}
            onChange={(e) => set('wbs_number', e.target.value)} onFocus={() => openSource('wbs_number')} />
        </Field>
        <Field label="Project Id and Order Number" hint={fieldHint('project_id')}>
          <input className={`input ${fieldClass('project_id')}`} value={form.project_id || ''}
            onChange={(e) => set('project_id', e.target.value)} onFocus={() => openSource('project_id')} />
        </Field>
        <Field label="Network number" hint={fieldHint('network_number')}>
          <input className={`input ${fieldClass('network_number')}`} value={form.network_number || ''}
            onChange={(e) => set('network_number', e.target.value)} onFocus={() => openSource('network_number')} />
        </Field>
        <Field label="Reservation number" hint={fieldHint('reservation_number')}>
          <input className={`input ${fieldClass('reservation_number')}`} value={form.reservation_number || ''}
            onChange={(e) => set('reservation_number', e.target.value)} onFocus={() => openSource('reservation_number')} />
        </Field>
        <Field label="Reference number" hint={fieldHint('reference_number')}>
          <input className={`input ${fieldClass('reference_number')}`} value={form.reference_number || ''}
            onChange={(e) => set('reference_number', e.target.value)} onFocus={() => openSource('reference_number')} />
        </Field>
        <Field label="PO date" hint={fieldHint('po_date')}>
          <input type="date" className={`input ${fieldClass('po_date')}`} value={form.po_date || ''}
            onChange={(e) => set('po_date', e.target.value)} onFocus={() => openSource('po_date')} />
        </Field>
        <Field label="Date of commencement" hint={fieldHint('due_date')}>
          <input type="date" className={`input ${fieldClass('due_date')}`} value={form.due_date || ''}
            onChange={(e) => set('due_date', e.target.value)} onFocus={() => openSource('due_date')} />
        </Field>
        <Field label="Date of completion" error={errors.completion_date} hint={fieldHint('completion_date')}>
          <input type="date" className={`input ${errors.completion_date ? 'invalid' : ''} ${fieldClass('completion_date')}`} value={form.completion_date || ''}
            onChange={(e) => set('completion_date', e.target.value)} onFocus={() => openSource('completion_date')} />
        </Field>
         <Field label="Document total (₹)" hint={fieldHint('document_total')}>
          <input type="number" min="0" step="0.01" className={`input ${fieldClass('document_total')}`}
            value={form.document_total} onChange={(e) => set('document_total', e.target.value)}
            onFocus={() => openSource('document_total')} />
        </Field>
      </div>
      </section>
      <ExcelSheetSection
        title="Material / Service Details"
        description="Edit this worksheet like Excel. Paste several rows and columns from a workbook, or upload a file to fill the same grid."
        job={serviceJob} grid={serviceGrid} busy={extractBusy === 'material_service'}
        onFile={(f) => onUpload(f, 'material_service')}
        onClear={() => { setServiceJob(null); setServiceRows([]); setServiceGrid(emptySheet('service')); setServiceSheetCache({}) }}
        onSheet={(name) => onSheetChange('material_service', name)}
        onGridChange={onServiceGridChange}
        emptyTitle="Material / Service Details"
        emptyMessage="Type or paste material / service rows here. Columns stay aligned for Excel copy/paste."
        mode="service"
        readOnlyCols={isAdmin ? [6, 8] : [6, 7, 8]}
        footerNote={`Labour value ${inr2(valueCalcs.labour_value)} · Tax 18% ${inr2(valueCalcs.tax_amount)}`} />
      <ExcelSheetSection
        title="Description of Material"
        description="Edit this worksheet like Excel. Paste several rows and columns from a workbook, or upload a file to fill the same grid."
        job={descJob} grid={descGrid} busy={extractBusy === 'material_description'}
        onFile={(f) => onUpload(f, 'material_description')}
        onClear={() => { setDescJob(null); setDescRows([]); setDescGrid(emptySheet('description')); setDescSheetCache({}) }}
        onSheet={(name) => onSheetChange('material_description', name)}
        onGridChange={onDescGridChange}
        emptyTitle="Description of Material"
        emptyMessage="Type or paste material rows here. Columns stay aligned for Excel copy/paste."
        mode="description"
        readOnlyCols={isAdmin ? [6, 8] : [6, 7, 8]}
        showSundry
        sundryPercent={form.sundry_charges_percent}
        onSundryPercentChange={(v) => set('sundry_charges_percent', v)}
        sundryError={errors.sundry_charges_percent}
        footerNote={`Scheme value ${inr2(valueCalcs.scheme_value)}`} />
      <div className="scheme-calc" style={{ marginTop: 12, marginBottom: 16 }}>
        <div className="form-grid cols-2">
          <Field label="Material Cost (₹)" hint="Description of Material total including sundry charges">
            <input type="number" min="0" step="0.01" className="input" value={valueCalcs.material_cost} readOnly />
          </Field>
          <Field label="Labour Cost (₹)" error={errors.labour_value} hint="Sum of Material / Service Details amounts">
            <input type="number" min="0" step="0.01" className={`input ${errors.labour_value ? 'invalid' : ''}`}
              value={valueCalcs.labour_value} readOnly />
          </Field>
          <Field label="Supervision Charges @" error={errors.supervision_charges_percent}
            hint={`Amount ${inr2(valueCalcs.supervision_amount)}`}>
            <div className="sundry-charges-pct">
              <input type="number" min="0" step="0.01" className={`input ${errors.supervision_charges_percent ? 'invalid' : ''}`}
                value={form.supervision_charges_percent}
                onChange={(e) => set('supervision_charges_percent', e.target.value)} />
              <span>%</span>
              <strong className="scheme-calc-amount">{inr2(valueCalcs.supervision_amount)}</strong>
            </div>
          </Field>
          <Field label="Cess @" error={errors.cess_percent}
            hint={`Amount ${inr2(valueCalcs.cess_amount)}`}>
            <div className="sundry-charges-pct">
              <input type="number" min="0" step="0.01" className={`input ${errors.cess_percent ? 'invalid' : ''}`}
                value={form.cess_percent}
                onChange={(e) => set('cess_percent', e.target.value)} />
              <span>%</span>
              <strong className="scheme-calc-amount">{inr2(valueCalcs.cess_amount)}</strong>
            </div>
          </Field>
          <Field label="GST @ 18% on Labour (₹)" hint="Fixed 18% on Labour Cost">
            <input type="number" min="0" step="0.01" className="input" value={valueCalcs.tax_amount} readOnly />
          </Field>
          <Field label="Total Scheme Value (₹)" error={errors.scheme_value}
            hint="Material + Labour + Supervision + Cess + GST">
            <input type="number" min="0" step="0.01" className={`input ${errors.scheme_value ? 'invalid' : ''}`}
              value={valueCalcs.scheme_value} readOnly />
          </Field>
        </div>
      </div>
      {unmatchedCount > 0 && (
        <div className="alert alert-warn mb-16"><AlertTriangle size={15} /> {unmatchedCount} description row{unmatchedCount === 1 ? '' : 's'} could not be matched by item code and will stay flagged.</div>
      )}
      {lineFlags > 0 && (
        <div className="alert alert-warn mb-16"><AlertTriangle size={15} /> {lineFlags} material row{lineFlags === 1 ? '' : 's'} have duplicate codes, quantity mismatches, negative values or other review flags.</div>
      )}
      {totalMismatch && (
        <div className="alert alert-warn mb-16"><AlertTriangle size={15} /> Document total {inr2(form.document_total)} differs from calculated line totals {inr2(calcTotal)} (printed {inr2(printedTotal)}). The source amount is kept for review.</div>
      )}
      <Modal open={confirmOpen} onClose={() => setConfirmOpen(false)} size="sm"
        title="Save extracted order?"
        subtitle="OCR data is not applied until you confirm. Spreadsheet rows stay in their own tables and do not change order fields."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setConfirmOpen(false)}>Keep reviewing</button>
          <button className="btn btn-primary" onClick={submit} disabled={busy}>
            {busy ? <Spinner size={15} /> : 'Confirm and save'}
          </button>
        </>}>
        <p className="confirm-text">
          {form.order_number || 'This order'} will be saved with {combinedRows.length} material row{combinedRows.length === 1 ? '' : 's'}
          {serviceJob ? `, ${serviceJob.original_name}` : ''}
          {descJob ? ` and ${descJob.original_name}` : ''}.
          {unmatchedCount ? ` ${unmatchedCount} unmatched description${unmatchedCount === 1 ? '' : 's'} stay flagged.` : ''}
        </p>
      </Modal>
    </Modal>
  )
}

export default function Orders() {
  const [rows, setRows] = useState([])
  const [divisions, setDivisions] = useState([])
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [orgFilters, setOrgFilters] = useState({ division_id: '', supply_id: '', substation_id: '' })
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [sort, setSort] = useState({ key: 'order_date', dir: 'desc' })
  const navigate = useNavigate()
  const toast = useToast()

  const load = () => {
    setLoading(true)
    api.get('/orders').then(setRows).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    api.get('/divisions').then(setDivisions).catch(() => {})
    api.get('/company-clients').then(setClients).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = useMemo(() => {
    let out = rows.filter((o) => {
      if (status && o.status !== status) return false
      if (orgFilters.division_id && String(o.division_id) !== String(orgFilters.division_id)) return false
      if (orgFilters.supply_id && String(o.supply_id) !== String(orgFilters.supply_id)) return false
      if (orgFilters.substation_id && String(o.substation_id) !== String(orgFilters.substation_id)) return false
      if (fromDate && (!o.order_date || o.order_date < fromDate)) return false
      if (toDate && (!o.order_date || o.order_date > toDate)) return false
      if (search) {
        const t = search.toLowerCase()
        if (!`${o.order_number} ${o.client_name} ${o.project_name} ${o.work_location} ${o.division_name} ${siteLabel(o)}`.toLowerCase().includes(t)) return false
      }
      return true
    })
    out = [...out].sort((a, b) => {
      const av = a[sort.key]; const bv = b[sort.key]
      if (typeof av === 'string') return sort.dir === 'asc' ? av.localeCompare(bv || '') : (bv || '').localeCompare(av)
      return sort.dir === 'asc' ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
    })
    return out
  }, [rows, search, status, fromDate, toDate, orgFilters, sort])

  useEffect(() => { setPage(1) }, [search, status, fromDate, toDate, orgFilters, pageSize])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/orders/${deleting.id}`)
      toast.success('Order deleted')
      setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const counts = useMemo(() => Object.fromEntries(STATUSES.map((s) => [s, rows.filter((r) => r.status === s).length])), [rows])
  const totalLabour = filtered.reduce((s, o) => s + (o.labour_value || 0), 0)
  const totalScheme = filtered.reduce((s, o) => s + (o.scheme_value || 0), 0)
  const totalActual = filtered.reduce((s, o) => s + o.actual_cost, 0)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Work Orders</h1>
          <p>Central register of client orders, labour and scheme values, and work progress.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => { setEditing(null); setFormOpen(true) }}>
            <Plus size={16} /> New order
          </button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Total orders</span><span className="stat-icon"><ClipboardList size={17} /></span></div>
          <div className="stat-value">{filtered.length}</div>
          <div className="stat-foot"><span className="stat-sub">{counts['In Progress']} in progress · {counts.Open} open</span></div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Scheme value</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totalScheme)}</div>
          <div className="stat-foot"><span className="stat-sub">Labour {inr(totalLabour)}</span></div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Actual cost</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totalActual)}</div>
          <div className="stat-foot"><span className="stat-sub">Across linked assignments</span></div>
        </div>
        <div className={`stat-card ${totalScheme - totalActual >= 0 ? 'stat-success' : 'stat-danger'}`}>
          <div className="stat-top"><span className="stat-label">Scheme remaining</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{inr(totalScheme - totalActual)}</div>
          <div className="stat-foot"><span className="stat-sub">{totalScheme ? Math.round((totalActual / totalScheme) * 100) : 0}% of scheme used</span></div>
        </div>
      </div>

      <Card>
        <Tabs active={status} onChange={setStatus}
          tabs={[{ key: '', label: 'All orders', count: rows.length },
            ...STATUSES.map((s) => ({ key: s, label: s, count: counts[s] }))]} />
        <div className="toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search order, client, project..." />
          <label className="filter-date">
            <span>From date</span>
            <input type="date" className="input" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          </label>
          <label className="filter-date">
            <span>To date</span>
            <input type="date" className="input" value={toDate} onChange={(e) => setToDate(e.target.value)} />
          </label>
          <OrgSiteFilters filters={orgFilters} setFilters={setOrgFilters} divisions={divisions} />
        </div>
        {loading ? <Loading label="Loading orders..." /> : (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th className="sortable" onClick={() => toggleSort('order_number')}>Order <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                    <th className="sortable" onClick={() => toggleSort('po_number')}>PO Number <ArrowUpDown size={11} style={{ display: 'inline', opacity: 0.5 }} /></th>
                    <th>Client / project</th>
                    <th>Division</th>
                    <th className="sortable num" onClick={() => toggleSort('labour_value')}>Labour value</th>
                    <th className="sortable num" onClick={() => toggleSort('scheme_value')}>Scheme value</th>
                    <th className="num">Actual</th>
                    <th>Progress</th>
                    <th className="sortable" onClick={() => toggleSort('status')}>Status</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {paged.map((o) => (
                    <tr key={o.id} className="clickable" onClick={() => navigate(`/orders/${o.id}`)}>
                      <td>
                        <div className="cell-main">
                          <strong className="mono">{o.order_number}</strong>
                          <small>{fmtDate(o.order_date)}</small>
                          {o.pdf && (
                            <span className="pdf-chip" title={o.pdf.original_name}>
                              <FileText size={10} /> PDF
                            </span>
                          )}
                        </div>
                      </td>
                      <td><strong className="mono">{o.po_number || '—'}</strong></td>
                      <td style={{ maxWidth: 240 }}>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 550 }}>{o.project_name || '—'}</strong>
                          <small>{o.client_name || 'No client'}</small>
                        </div>
                      </td>
                      <td>
                        <div className="cell-main">
                          <strong style={{ fontWeight: 500 }}>{o.division_name || '—'}</strong>
                          <small>{o.description || '—'}</small>
                        </div>
                      </td>
                      <td className="num"><strong>{inr(o.labour_value)}</strong></td>
                      <td className="num"><strong>{inr(o.scheme_value)}</strong></td>
                      <td className="num">
                        <span style={{ color: o.actual_cost > o.scheme_value ? 'var(--danger)' : 'var(--ink-2)', fontWeight: 550 }}>
                          {inr(o.actual_cost)}
                        </span>
                      </td>
                      <td style={{ minWidth: 118 }}>
                        <div className="flex-between" style={{ marginBottom: 4 }}>
                          <span className="small muted">{o.completed_count}/{o.assignment_count}</span>
                          <span className="small" style={{ fontWeight: 650 }}>{o.progress}%</span>
                        </div>
                        <Progress value={o.progress} tone={o.progress >= 100 ? 'success' : 'primary'} />
                      </td>
                      <td><Badge tone={statusTone(o.status)} dot>{o.status}</Badge></td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <div className="cell-actions">
                          <button className="icon-btn" title="View" onClick={() => navigate(`/orders/${o.id}`)}><Eye size={15} /></button>
                          <button className="icon-btn" title="Edit" onClick={() => { setEditing(o); setFormOpen(true) }}><Pencil size={15} /></button>
                          <button className="icon-btn" title="Delete" onClick={() => setDeleting(o)}><Trash2 size={15} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {filtered.length === 0 && (
                <Empty icon={ClipboardList} title="No orders found"
                  message="Create an order to group daily work under a client budget."
                  action={<button className="btn btn-primary btn-sm" onClick={() => { setEditing(null); setFormOpen(true) }}><Plus size={14} /> New order</button>} />
              )}
            </div>
            {filtered.length > 0 && (
              <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
            )}
          </>
        )}
      </Card>

      <OrderForm open={formOpen} onClose={() => setFormOpen(false)}
        initial={editing} divisions={divisions} clients={clients}
        onSaved={() => {
          setFormOpen(false)
          load()
        }} />

      <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} onConfirm={remove} busy={busy}
        title="Delete order?" message={deleting ? `${deleting.order_number} — ${deleting.project_name}. Orders with linked assignments cannot be deleted; close them instead.` : ''} />
    </>
  )
}
