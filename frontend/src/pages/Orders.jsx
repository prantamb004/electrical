import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import {
  Plus, Eye, Pencil, Trash2, ClipboardList, ArrowUpDown, IndianRupee, CheckCircle2,
  FileText, AlertTriangle, LayoutList, Table2, Columns3, ChevronDown, ChevronUp, ChevronRight, Copy,
  FileSpreadsheet, X, Download, Lock, ExternalLink, RotateCcw, SlidersHorizontal, MoreVertical,
  ChevronLeft, PackageX, PackageOpen,
} from 'lucide-react'
import { api, downloadOrdersRegister } from '../api'
import { useToast } from '../components/Toast'
import {
  Card, Badge, Loading, SearchBox, Pagination, Empty, ConfirmDialog, Modal, Field, Spinner, Progress, Tabs,
} from '../components/ui'
import { inr, inr2, fmtDate, statusTone, todayISO, addDays, orgPayload, siteLabel, unitsForDivision, fileSize } from '../utils'
import OrgSiteFields from '../components/OrgSiteFields'
import { useSettings } from '../settings'
import { useAuth } from '../auth'
import {
  runExtract, flattenFields,
  mapExtractRows, assignDescriptions, mergeServiceRows, mergeExtractedFields, flagDuplicateCodes,
  EXTRACT_FORM_FIELDS, valuesEqual, blankRow, isExcelJob, reparseSheet, lineCalc, previewExtractJob,
  ExcelSheetSection, emptySheet, gridFromJob, rowsFromGrid, applyAmountCalcs, orderValueCalcs,
  parseSundryPercent, assetIdsIssue, assetIdsFromCell, gridFromMappedRows, poServiceRows, poMaterialRows,
} from './OrderExtract'
import DateInput from '../components/DateInput'

const STATUSES = ['Open', 'In Progress', 'On Hold', 'Completed', 'Cancelled', 'Closed']

const blank = {
  order_number: '', order_date: todayISO(), client_name: '', company_client_id: '', vendor_code: '', project_name: '', division_id: '',
  supply_id: '', substation_id: '',
  work_location: '', description: '', labour_value: '', scheme_value: '', start_date: todayISO(),
  expected_end_date: addDays(todayISO(), 60), status: 'Open', remarks: '',
  contractor_name: '', plant: '', store_name: '',   po_number: '', memo_number: '', wbs_number: '',
  project_id: '', network_number: '', reservation_number: '', serial_number: '', reference_number: '',
  req_no: '',
  asset_id: '', loi_number: '', loi_date: '', note_sheet_no: '', note_sheet_date: '',
  bill_sent_company_memo: '', bill_sent_memo_no: '', division_memo_no: '', mb_no: '', br_no: '',
  po_date: '', due_date: '', completion_date: '', memo_date: '', tax_amount: '', document_total: '',
  sundry_charges_percent: 0,
  supervision_charges_percent: 10,
  cess_percent: 1,
  gst_rate: 18,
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
    asset_id: initial.asset_id || '', loi_number: initial.loi_number || '', loi_date: initial.loi_date || '',
    note_sheet_no: initial.note_sheet_no || '', note_sheet_date: initial.note_sheet_date || '',
    bill_sent_company_memo: initial.bill_sent_company_memo || '', bill_sent_memo_no: initial.bill_sent_memo_no || '',
    division_memo_no: initial.division_memo_no || '', mb_no: initial.mb_no || '', br_no: initial.br_no || '',
    memo_date: initial.memo_date || '',
    due_date: initial.due_date || initial.commencement_date || '',
    completion_date: initial.completion_date || '', tax_amount: initial.tax_amount ?? '',
    document_total: initial.document_total ?? '',
    sundry_charges_percent: initial.sundry_charges_percent ?? 0,
    supervision_charges_percent: initial.supervision_charges_percent ?? 0,
    cess_percent: initial.cess_percent ?? 0,
    gst_rate: initial.gst_rate ?? 18,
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

const EDIT_ONLY_FORM_FIELDS = [
  'memo_date', 'loi_number', 'loi_date', 'note_sheet_no', 'note_sheet_date',
  'bill_sent_company_memo', 'bill_sent_memo_no', 'division_memo_no', 'mb_no', 'br_no',
]

const WIZARD_STEPS = [
  { n: 1, label: 'Work Order Details' },
  { n: 2, label: 'Material / Service' },
  { n: 3, label: 'Materials & Cost' },
]
const WIZARD_STEP3_KEYS = new Set(['scheme_value', 'sundry_charges_percent', 'supervision_charges_percent', 'cess_percent', 'gst_rate'])

export function OrderForm({ open, onClose, initial, divisions, clients, onSaved, extractSeed }) {
  const isEdit = !!initial?.id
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
  const [descAssetNotice, setDescAssetNotice] = useState('')
  const [fieldMeta, setFieldMeta] = useState({})
  const [step, setStep] = useState(1)
  const [poFile, setPoFile] = useState(null)
  const [poResult, setPoResult] = useState(null)
  const [poBusy, setPoBusy] = useState(false)
  const [poError, setPoError] = useState('')
  const [poWarnOpen, setPoWarnOpen] = useState(false)
  const [autoFields, setAutoFields] = useState({})
  const [autoRows, setAutoRows] = useState({ service: false, desc: false })
  const poInputRef = useRef(null)
  const [poDrag, setPoDrag] = useState(false)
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
    setServiceSheetCache({}); setDescSheetCache({}); setDescAssetNotice('')
    setConfirmOpen(false); setMaterialsReady(!initial?.id)
    setFieldMeta({})
    setStep(1)
    setPoFile(null); setPoResult(null); setPoBusy(false); setPoError('')
    setPoWarnOpen(false); setAutoFields({}); setAutoRows({ service: false, desc: false })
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

  // --- PO PDF auto-fill -------------------------------------------------
  const mapPoHeader = (header, current) => {
    const next = { ...current }
    const touched = {}
    const put = (key, value) => {
      if (value == null || String(value).trim() === '') return
      next[key] = value
      touched[key] = true
    }
    put('po_number', header.po_number)
    put('po_date', header.po_date)
    put('order_date', header.po_date)
    put('start_date', header.po_date)
    put('memo_number', header.memo_number)
    put('memo_date', header.memo_date)
    put('req_no', header.req_no)
    put('wbs_number', header.wbs_number)
    put('project_id', header.project_id)
    put('reference_number', header.reference_number || header.wbs_code)
    put('network_number', header.network_number)
    put('reservation_number', header.reservation_number)
    put('plant', header.plant)
    put('store_name', header.store_name)
    put('contractor_name', header.contractor_name)
    put('description', header.description)
    if (header.vendor_code) put('vendor_code', header.vendor_code)
    next.status = next.status || 'Open'
    // Division / supply fuzzy match using names.
    if (header.division) {
      const needle = String(header.division).toLowerCase().replace(/\(d\)/g, '').replace(/division/g, '').trim()
      const match = (divisions || []).find((d) => {
        const name = String(d.name || '').toLowerCase()
        return needle && (name.includes(needle) || needle.includes(name.replace(/division/g, '').trim()))
      })
      if (match) {
        next.division_id = match.id
        touched.division_id = true
        const units = unitsForDivision(divisions, match.id)
        if (header.supply) {
          const sNeedle = String(header.supply).toLowerCase().replace(/ccc/g, '').trim()
          const smatch = (units.supplies || []).find((s) => {
            const name = String(s.name || '').toLowerCase()
            return sNeedle && (name.includes(sNeedle) || sNeedle.includes(name.replace(/ccc/g, '').trim()))
          })
          if (smatch) { next.supply_id = smatch.id; touched.supply_id = true }
        }
      }
    }
    // Client: pick the WBSEDCL company client when vendor code matches, else by name keyword.
    if (header.vendor_code) {
      const cmatch = (clients || []).find((c) => String(c.vendor_code || '') === String(header.vendor_code))
      if (cmatch) {
        next.company_client_id = cmatch.id
        next.client_name = cmatch.name
        touched.company_client_id = true
        touched.client_name = true
      }
    }
    if (!next.company_client_id) {
      const nameMatch = (clients || []).find((c) => /west bengal state electricity/i.test(c.name || ''))
      if (nameMatch) {
        next.company_client_id = nameMatch.id
        next.client_name = nameMatch.name
        next.vendor_code = nameMatch.vendor_code || next.vendor_code || ''
        touched.company_client_id = true
        touched.client_name = true
      }
    }
    next.client_name = next.client_name || header.client_name || ''
    return { next, touched }
  }

  const applyPoResult = (result) => {
    if (!result) return
    const bias = mapPoHeader(result.header || {}, form)
    if (result.totals?.subtotal != null) {
      bias.next.document_total = String(result.totals.subtotal)
      bias.touched.document_total = true
    }
    setForm(bias.next)
    setAutoFields(bias.touched || {})
    setManual((m) => ({ ...m, ...bias.touched }))
    setPoResult(result)
    setPoWarnOpen(false)
    const svcRows = poServiceRows(result.services || [])
    const matRows = poMaterialRows(result.materials || [])
    if (svcRows.length) {
      const grid = applyAmountCalcs(gridFromMappedRows(svcRows, 'service'), { kind: 'material_service' })
      setServiceRows(flagDuplicateCodes(svcRows))
      setServiceGrid(grid)
      setServiceJob(null)
      setServiceSheetCache({})
      setAutoRows((r) => ({ ...r, service: true }))
    }
    if (matRows.length) {
      const grid = applyAmountCalcs(gridFromMappedRows(matRows, 'description'), { kind: 'material_description' })
      setDescRows(matRows)
      setDescGrid(grid)
      setDescJob(null)
      setDescSheetCache({})
      setAutoRows((r) => ({ ...r, desc: true }))
    }
    setMaterialsReady(true)
  }

  const onPoFile = async (file) => {
    if (!file) return
    if (!/\.pdf$/i.test(file.name) && file.type !== 'application/pdf') {
      toast.error('Upload a PDF file (.pdf)')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error('PDF exceeds the 10 MB limit')
      return
    }
    setPoError('')
    setPoBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const result = await api.upload('/orders/parse-po-pdf', fd, { timeout: 120000 })
      const warnings = result.warnings || []
      setPoFile(file)
      applyPoResult(result)
      if (warnings.length) setPoWarnOpen(true)
      const n = (result.services || []).length
      const m = (result.materials || []).length
      if (!n && !m) {
        const msg = warnings[0] || 'No purchase-order rows could be extracted from this PDF'
        setPoError(msg)
        toast.error(msg)
      } else {
        toast.success(`PO read: ${n} service row${n === 1 ? '' : 's'} and ${m} material row${m === 1 ? '' : 's'}`)
      }
    } catch (e) {
      setPoError(e.message)
      toast.error(e.message)
    } finally { setPoBusy(false) }
  }

  const clearPoResult = () => {
    setPoFile(null); setPoResult(null); setPoError(''); setPoWarnOpen(false)
    setAutoFields({}); setAutoRows({ service: false, desc: false })
    if (poInputRef.current) poInputRef.current.value = ''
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
      gstPercent: form.gst_rate,
    }),
    [serviceGrid, descGrid, form.sundry_charges_percent, form.supervision_charges_percent, form.cess_percent, form.gst_rate],
  )
  const totalMismatch = form.document_total !== '' && form.document_total != null
    && Math.abs(Number(form.document_total) - calcTotal) > 1
  const fieldClass = (key, extra = '') => {
    const conf = fieldMeta[key]?.confidence
    const empty = !String(form[key] ?? '').trim()
    const missing = hasExtract && empty && (key === 'client_name' || key === 'project_name')
    const auto = autoFields[key] && !empty ? 'is-autofilled' : ''
    return `${extra} ${conf === 'low' && !empty ? 'is-low' : ''} ${missing ? 'is-missing' : ''} ${auto}`.trim()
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

  const collectErrors = () => {
    const e = {}
    if (initial?.id && !form.order_number.trim()) e.order_number = 'Order number is required'
    if (!form.company_client_id && !form.client_name.trim() && !form.project_name.trim()) e.client_name = 'Select a company / client or enter a project name'
    if (!isEdit) {
      if (Number(valueCalcs.labour_value) < 0) e.labour_value = 'Labour value cannot be negative'
      if (Number(valueCalcs.scheme_value) < 0) e.scheme_value = 'Scheme value cannot be negative'
    }
    if (form.start_date && form.expected_end_date && form.expected_end_date < form.start_date) {
      e.expected_end_date = 'End date must be after start date'
    }
    if (form.due_date && form.completion_date && form.completion_date < form.due_date) {
      e.completion_date = 'Date of completion must not be earlier than date of commencement'
    }
    if (!isEdit) {
      if (parseSundryPercent(form.sundry_charges_percent) == null) e.sundry_charges_percent = 'Sundry charges cannot be negative'
      if (parseSundryPercent(form.supervision_charges_percent) == null) e.supervision_charges_percent = 'Supervision charges cannot be negative'
      if (parseSundryPercent(form.cess_percent) == null) e.cess_percent = 'Cess cannot be negative'
      if (parseSundryPercent(form.gst_rate) == null) e.gst_rate = 'GST rate cannot be negative'
    }
    return e
  }

  const validate = () => {
    const e = collectErrors()
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const stepForField = (key) => (WIZARD_STEP3_KEYS.has(key) ? 3 : 1)

  const errorStep = (e) => {
    const keys = Object.keys(e)
    if (!keys.length) return null
    if (keys.some((k) => stepForField(k) === 1)) return 1
    return 3
  }

  const stepError = (n) => Object.keys(errors).some((k) => stepForField(k) === n)

  const goNext = () => {
    const e = collectErrors()
    setErrors(e)
    if (step === 1) {
      if (Object.keys(e).some((k) => stepForField(k) === 1)) return
      setStep(2)
    } else if (step === 2) {
      setStep(3)
    }
  }

  const requestSave = () => {
    const e = collectErrors()
    setErrors(e)
    if (Object.keys(e).length) {
      const target = errorStep(e)
      if (target && target !== step) setStep(target)
      return
    }
    if (!isEdit && needsConfirm) { setConfirmOpen(true); return }
    submit()
  }

  const submit = async () => {
    setBusy(true); setServerError('')
    try {
      const payload = {
        ...form,
        ...orgPayload(form),
        document_total: form.document_total === '' ? 0 : Number(form.document_total) || 0,
      }
      if (!isEdit) {
        payload.labour_value = valueCalcs.labour_value
        payload.scheme_value = valueCalcs.scheme_value
        payload.tax_amount = valueCalcs.tax_amount
        payload.sundry_charges_percent = parseSundryPercent(form.sundry_charges_percent) ?? 0
        payload.supervision_charges_percent = parseSundryPercent(form.supervision_charges_percent) ?? 0
        payload.cess_percent = parseSundryPercent(form.cess_percent) ?? 0
        payload.gst_rate = parseSundryPercent(form.gst_rate) ?? 18
      } else {
        ;['labour_value', 'scheme_value', 'tax_amount', 'sundry_charges_percent',
          'supervision_charges_percent', 'cess_percent', 'gst_rate'].forEach((key) => { delete payload[key] })
      }
      delete payload.asset_id
      if (!isEdit) EDIT_ONLY_FORM_FIELDS.forEach((key) => { delete payload[key] })
      if (!isEdit && (materialsReady || hasExtract)) {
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
          asset_ids: assetIdsFromCell(r.asset_ids),
        }))
        payload.service_materials = serialize(
          serviceGrid.headers?.length ? rowsFromGrid(serviceGrid, 'material_service', { extract_job_id: serviceJob?.id, source: isExcelJob(serviceJob) ? 'Excel' : 'Extracted' }) : serviceRows,
          'material_service',
        )
        const descToSave = (descGrid.headers?.length
          ? rowsFromGrid(descGrid, 'material_description', { extract_job_id: descJob?.id, source: isExcelJob(descJob) ? 'Excel' : 'Extracted' })
          : descRows).filter((r) => !r._derived)
        const assetProblem = descToSave.map((r) => {
          const label = r.material_code || r.material_description || r.description || 'this material'
          const ids = assetIdsFromCell(r.asset_ids)
          const duplicates = ids.find((id, i) => ids.findIndex((x) => x.toLowerCase() === id.toLowerCase()) !== i)
          if (duplicates) return `Duplicate Asset ID ${duplicates} is not allowed for ${label}`
          const value = r.consumption === '' || r.consumption == null ? 0 : Number(r.consumption)
          return assetIdsIssue(ids, value, label)
        }).find(Boolean)
        if (assetProblem) {
          setServerError(assetProblem)
          toast.error(assetProblem)
          return
        }
        if (descJob || descToSave.length || descGrid.headers?.length) {
          payload.description_materials = serialize(descToSave, 'material_description')
        }
        if (serviceGrid.headers?.length) payload.service_grid = applyAmountCalcs(serviceGrid, { kind: 'material_service' })
        if (descGrid.headers?.length) payload.description_grid = applyAmountCalcs(descGrid, { kind: 'material_description' })
      }
      const saved = initial ? await api.put(`/orders/${initial.id}`, payload) : await api.post('/orders', payload)
      if (poFile && saved?.id) {
        try {
          const fd = new FormData()
          fd.append('file', poFile)
          await api.upload(`/orders/${saved.id}/pdf`, fd)
        } catch (e) { toast.error(`Order saved, but PO PDF upload failed: ${e.message}`) }
      }
      toast.success(initial ? 'Order updated' : `${saved.order_number} created`)
      onSaved(saved, { created: !initial })
    } catch (err) { setServerError(err.message) } finally { setBusy(false); setConfirmOpen(false) }
  }

  return (
    <Modal open={open} onClose={onClose} size="xl" className="wizard-modal"
      title={initial ? `Edit ${initial.order_number}` : (hasExtract && !excelOnly ? 'Review extracted order' : 'Create work order')}
      subtitle={initial
        ? 'Update work order details only. Material / Service and Description of Material tables are edited from the Order Detail page.'
        : (hasExtract
          ? 'Review extracted fields and tables. Nothing is saved until you click Save order.'
          : 'Follow the steps: details, material / service rows, then description of material and cost summary.')}
      footer={<div className="wizard-foot">
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        {!isEdit && step > 1 && (
          <button type="button" className="btn btn-ghost" onClick={() => setStep((s) => Math.max(1, s - 1))}>
            <ChevronLeft size={15} /> Back
          </button>
        )}
        <span className="wizard-foot-spacer" />
        {!isEdit && (
          <span className="wizard-foot-total">
            <span className="muted small">Total Scheme Value</span>
            <strong>{inr2(valueCalcs.scheme_value)}</strong>
          </span>
        )}
        {isEdit ? (
          <button type="button" className="btn btn-primary" onClick={requestSave} disabled={busy || !!extractBusy}>
            {busy ? <Spinner size={15} /> : 'Save changes'}
          </button>
        ) : step < 3 ? (
          <button type="button" className="btn btn-primary" onClick={goNext} disabled={!!extractBusy}>
            {step === 1 ? 'Next: Material / Service' : 'Next: Materials & Cost'}
          </button>
        ) : (
          <button type="button" className="btn btn-primary" onClick={requestSave} disabled={busy || !!extractBusy}>
            {busy ? <Spinner size={15} /> : 'Save order'}
          </button>
        )}
      </div>}>
      <nav className="wizard-steps" aria-label={isEdit ? 'Edit work order step' : 'Create work order steps'}>
        {(isEdit ? WIZARD_STEPS.slice(0, 1) : WIZARD_STEPS).map((s) => {
          const done = s.n < step
          const active = s.n === step
          return (
            <button key={s.n} type="button"
              className={`wizard-step${active ? ' active' : ''}${done ? ' done' : ''}${stepError(s.n) ? ' has-error' : ''}`}
              onClick={() => { if (isEdit) return; if (s.n < step) setStep(s.n); else if (s.n === step + 1) goNext() }}
              aria-current={active ? 'step' : undefined}>
              <span className="wizard-step-num">{done ? <CheckCircle2 size={15} /> : s.n}</span>
              <span className="wizard-step-text">
                <small>{isEdit ? 'Details' : `Step ${s.n}`}</small>
                <strong>{s.label}</strong>
              </span>
            </button>
          )
        })}
      </nav>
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
      {step === 1 && (
      <section className="order-details-section wizard-panel">
        <div className="order-sheet-head">
          <div>
            <h4>Work Order Details</h4>
            <p>{isEdit
              ? 'Update work order details here. Material / Service and Description of Material tables are edited from the Order Detail page.'
              : 'Order number is generated automatically. Enter the site, values and dates, then continue to the material tables.'}</p>
          </div>
        </div>
        {!isEdit && (
        <div className={`po-dropzone${poDrag ? ' is-drag' : ''}${poResult ? ' has-result' : ''}`}>
          <input ref={poInputRef} type="file" accept="application/pdf,.pdf" hidden
            disabled={poBusy}
            onChange={(e) => { onPoFile(e.target.files?.[0]); e.target.value = '' }} />
          {!poResult ? (
            <div className="po-dropzone-empty" role="button" tabIndex={0}
              onClick={() => !poBusy && poInputRef.current?.click()}
              onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (!poBusy) poInputRef.current?.click() } }}
              onDragOver={(e) => { e.preventDefault(); setPoDrag(true) }}
              onDragLeave={() => setPoDrag(false)}
              onDrop={(e) => { e.preventDefault(); setPoDrag(false); if (!poBusy) onPoFile(e.dataTransfer.files?.[0]) }}>
              {poBusy ? <Spinner size={20} /> : <FileText size={22} className="pdf-icon" />}
              <div>
                <strong>{poBusy ? 'Reading PO pages & extracting tables...' : 'Auto-fill from Office PO PDF'}</strong>
                <small>{poBusy ? 'This can take up to a minute for scanned documents.' : 'Drop a WBSEDCL purchase order PDF here, or click to choose a file. PDF only, max 10 MB.'}</small>
              </div>
            </div>
          ) : (
            <div className="po-summary">
              <div className="po-summary-main">
                <FileText size={20} className="pdf-icon" />
                <div className="po-summary-text">
                  <strong>
                    {poResult.header?.po_number ? `Extracted PO ${poResult.header.po_number}` : 'Extracted PO PDF'}
                    {' · '}{(poResult.services || []).length} service row{(poResult.services || []).length === 1 ? '' : 's'}
                    {' · '}{(poResult.materials || []).length} material row{(poResult.materials || []).length === 1 ? '' : 's'}
                    {poResult.totals?.grand_total ? ` · ${inr2(poResult.totals.grand_total)} incl. tax` : ''}
                  </strong>
                  <small>{poFile?.name}{poFile?.size ? ` · ${fileSize(poFile.size)}` : ''}</small>
                </div>
              </div>
              <div className="po-summary-actions">
                {(poResult.warnings || []).length > 0 && (
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPoWarnOpen((v) => !v)}>
                    <AlertTriangle size={14} /> Review warnings ({(poResult.warnings || []).length})
                    {poWarnOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  </button>
                )}
                <label className="btn btn-ghost btn-sm">
                  Re-upload
                  <input type="file" accept="application/pdf,.pdf" hidden disabled={poBusy}
                    onChange={(e) => { onPoFile(e.target.files?.[0]); e.target.value = '' }} />
                </label>
                <button type="button" className="btn btn-ghost btn-sm" onClick={clearPoResult} disabled={poBusy}>Clear</button>
              </div>
            </div>
          )}
          {poError && <div className="po-error"><AlertTriangle size={14} /> {poError}</div>}
          {poResult && poWarnOpen && (poResult.warnings || []).length > 0 && (
            <ul className="po-warnings">
              {(poResult.warnings || []).map((w, i) => <li key={i}>{w}</li>)}
            </ul>
          )}
        </div>
        )}
      <div className="form-grid cols-3">
        <Field label="Order number" required error={errors.order_number} hint={fieldHint('order_number')}>
          <div className="extract-field">
            <input className={`input ${errors.order_number ? 'invalid' : ''} ${fieldClass('order_number')}`} value={form.order_number}
              readOnly placeholder="IS/26-27/001" />
          </div>
        </Field>
        <Field label="Order date" hint={fieldHint('order_date')}>
          <DateInput className={`input ${fieldClass('order_date')}`} value={form.order_date}
            onChange={(_v) => set('order_date', _v)} onFocus={() => openSource('order_date')} />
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
          <DateInput className="input" value={form.start_date} onChange={(_v) => set('start_date', _v)} />
        </Field>
        <Field label="Expected completion" error={errors.expected_end_date}>
          <DateInput className={`input ${errors.expected_end_date ? 'invalid' : ''}`} value={form.expected_end_date}
            onChange={(_v) => set('expected_end_date', _v)} />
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
          <DateInput className={`input ${fieldClass('po_date')}`} value={form.po_date || ''}
            onChange={(_v) => set('po_date', _v)} onFocus={() => openSource('po_date')} />
        </Field>
        {isEdit && (
          <>
            <Field label="Memo date" hint={fieldHint('memo_date')}>
              <DateInput className={`input ${fieldClass('memo_date')}`} value={form.memo_date || ''}
                onChange={(_v) => set('memo_date', _v)} onFocus={() => openSource('memo_date')} />
            </Field>
            <Field label="L.O.I. No" hint={fieldHint('loi_number')}>
              <input className={`input ${fieldClass('loi_number')}`} value={form.loi_number || ''}
                onChange={(e) => set('loi_number', e.target.value)} onFocus={() => openSource('loi_number')} />
            </Field>
            <Field label="L.O.I. date" hint={fieldHint('loi_date')}>
              <DateInput className={`input ${fieldClass('loi_date')}`} value={form.loi_date || ''}
                onChange={(_v) => set('loi_date', _v)} onFocus={() => openSource('loi_date')} />
            </Field>
            <Field label="Note Sheet No" hint={fieldHint('note_sheet_no')}>
              <input className={`input ${fieldClass('note_sheet_no')}`} value={form.note_sheet_no || ''}
                onChange={(e) => set('note_sheet_no', e.target.value)} onFocus={() => openSource('note_sheet_no')} />
            </Field>
            <Field label="Note Sheet date" hint={fieldHint('note_sheet_date')}>
              <DateInput className={`input ${fieldClass('note_sheet_date')}`} value={form.note_sheet_date || ''}
                onChange={(_v) => set('note_sheet_date', _v)} onFocus={() => openSource('note_sheet_date')} />
            </Field>
            <Field label="Bill Sent Co. Memo" hint={fieldHint('bill_sent_company_memo')}>
              <input className={`input ${fieldClass('bill_sent_company_memo')}`} value={form.bill_sent_company_memo || ''}
                onChange={(e) => set('bill_sent_company_memo', e.target.value)} onFocus={() => openSource('bill_sent_company_memo')} />
            </Field>
            <Field label="Bill Sent & Memo No" hint={fieldHint('bill_sent_memo_no')}>
              <input className={`input ${fieldClass('bill_sent_memo_no')}`} value={form.bill_sent_memo_no || ''}
                onChange={(e) => set('bill_sent_memo_no', e.target.value)} onFocus={() => openSource('bill_sent_memo_no')} />
            </Field>
            <Field label="Division Memo No" hint={fieldHint('division_memo_no')}>
              <input className={`input ${fieldClass('division_memo_no')}`} value={form.division_memo_no || ''}
                onChange={(e) => set('division_memo_no', e.target.value)} onFocus={() => openSource('division_memo_no')} />
            </Field>
            <Field label="M.B. No." hint={fieldHint('mb_no')}>
              <input className={`input ${fieldClass('mb_no')}`} value={form.mb_no || ''}
                onChange={(e) => set('mb_no', e.target.value)} onFocus={() => openSource('mb_no')} />
            </Field>
            <Field label="BR No." hint={fieldHint('br_no')}>
              <input className={`input ${fieldClass('br_no')}`} value={form.br_no || ''}
                onChange={(e) => set('br_no', e.target.value)} onFocus={() => openSource('br_no')} />
            </Field>
          </>
        )}
        <Field label="Date of commencement" hint={fieldHint('due_date')}>
          <DateInput className={`input ${fieldClass('due_date')}`} value={form.due_date || ''}
            onChange={(_v) => set('due_date', _v)} onFocus={() => openSource('due_date')} />
        </Field>
        <Field label="Date of completion" error={errors.completion_date} hint={fieldHint('completion_date')}>
          <DateInput className={`input ${errors.completion_date ? 'invalid' : ''} ${fieldClass('completion_date')}`} value={form.completion_date || ''}
            onChange={(_v) => set('completion_date', _v)} onFocus={() => openSource('completion_date')} />
        </Field>
         <Field label="Document total (₹)" hint={fieldHint('document_total')}>
          <input type="number" min="0" step="0.01" className={`input ${fieldClass('document_total')}`}
            value={form.document_total} onChange={(e) => set('document_total', e.target.value)}
            onFocus={() => openSource('document_total')} />
        </Field>
      </div>
      </section>
      )}
      {!isEdit && step === 2 && (
      <div className="wizard-panel">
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
        footerNote={`Labour value ${inr2(valueCalcs.labour_value)} · GST @ ${valueCalcs.gst_percent ?? form.gst_rate}% ${inr2(valueCalcs.tax_amount)}`} />
      <div className="scheme-calc" style={{ marginTop: 12, marginBottom: 16 }}>
        <div className="form-grid cols-2">
          <Field label="Labour Cost (₹)" error={errors.labour_value} hint="Sum of Material / Service Details amounts">
            <input type="number" min="0" step="0.01" className={`input ${errors.labour_value ? 'invalid' : ''}`}
              value={valueCalcs.labour_value} readOnly />
          </Field>
          <Field label={`GST @ ${form.gst_rate === '' ? 0 : form.gst_rate}% on Labour (₹)`} error={errors.gst_rate}
            hint={`Editable GST rate on Labour Cost`}>
            <div className="sundry-charges-pct">
              <input type="number" min="0" step="0.01" className={`input ${errors.gst_rate ? 'invalid' : ''}`}
                value={form.gst_rate}
                onChange={(e) => set('gst_rate', e.target.value)} />
              <span>%</span>
              <strong className="scheme-calc-amount">{inr2(valueCalcs.tax_amount)}</strong>
            </div>
          </Field>
        </div>
      </div>
      <div className="wizard-summary">
        <div><span className="muted small">Total Amount (₹)</span><strong>{inr2(valueCalcs.labour_value)}</strong></div>
        <div><span className="muted small">Labour value</span><strong>{inr2(valueCalcs.labour_value)}</strong></div>
        <div><span className="muted small">GST @ {form.gst_rate === '' ? 0 : form.gst_rate}%</span><strong>{inr2(valueCalcs.tax_amount)}</strong></div>
        <div><span className="muted small">Material / Service rows</span><strong>{serviceGrid?.rows?.length || 0}</strong></div>
      </div>
      </div>
      )}
      {!isEdit && step === 3 && (
      <div className="wizard-panel">
      <ExcelSheetSection
        title="Description of Material & Cost Summary"
        description="Edit this worksheet like Excel. Add Asset IDs against Description of Material rows, then review the scheme cost breakdown below."
        job={descJob} grid={descGrid} busy={extractBusy === 'material_description'}
        onFile={(f) => onUpload(f, 'material_description')}
        onClear={() => { setDescJob(null); setDescRows([]); setDescGrid(emptySheet('description')); setDescSheetCache({}) }}
        onSheet={(name) => onSheetChange('material_description', name)}
        onGridChange={onDescGridChange}
        emptyTitle="Description of Material"
        emptyMessage="Type or paste material rows here. Columns stay aligned for Excel copy/paste."
        mode="description"
        readOnlyCols={isAdmin ? [6, 8] : [6, 7, 8]}
        onCellInvalid={setDescAssetNotice}
        showSundry
        sundryPercent={form.sundry_charges_percent}
        onSundryPercentChange={(v) => set('sundry_charges_percent', v)}
        sundryError={errors.sundry_charges_percent}
        footerNote={`Scheme value ${inr2(valueCalcs.scheme_value)}`} />
      {descAssetNotice && <div className="alert alert-warn mb-16" style={{ marginTop: 8 }}><AlertTriangle size={15} /> {descAssetNotice}</div>}
      <div className="scheme-calc" style={{ marginTop: 12, marginBottom: 16 }}>
        <div className="form-grid cols-2">
          <Field label="Material Cost (₹)" hint="Description of Material total including sundry charges">
            <input type="number" min="0" step="0.01" className="input" value={valueCalcs.material_cost} readOnly />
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
          <Field label="Total Scheme Value (₹)" error={errors.scheme_value}
            hint="Material + Labour + Supervision + Cess + GST">
            <input type="number" min="0" step="0.01" className={`input ${errors.scheme_value ? 'invalid' : ''}`}
              value={valueCalcs.scheme_value} readOnly />
          </Field>
        </div>
      </div>
      </div>
      )}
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

const REGISTER_GROUPS = [
  { key: 'identity', label: 'Identity & Office', bg: '#e6f2f0', soft: '#f3faf8', ink: '#0f766e' },
  { key: 'loi', label: 'LOI & Schedule', bg: '#e8f0fe', soft: '#f4f8ff', ink: '#3b82f6' },
  { key: 'po', label: 'PO & Work Info', bg: '#f1ecfe', soft: '#f9f6ff', ink: '#7c3aed' },
  { key: 'labour', label: 'Labour Value', bg: '#e6f7ed', soft: '#f3fcf7', ink: '#10b981' },
  { key: 'billing', label: 'Billing / MB / Remarks', bg: '#fef3e2', soft: '#fffaf2', ink: '#f59e0b' },
]

const REGISTER_COLUMNS = [
  { key: 'order_number', label: 'Order ID', group: 'identity', locked: true, width: 140 },
  { key: 'ccc', label: 'C.C.C. Name', group: 'identity', locked: true, width: 140, minWidth: 130, maxWidth: 155 },
  { key: 'po_number', label: 'P.O. No.', group: 'identity', locked: true, width: 112 },
  { key: 'subject', label: 'Sub', group: 'identity', locked: true, width: 360, minWidth: 320, maxWidth: 400 },
  { key: 'eoffice', label: 'E-Office No', group: 'identity', width: 130 },
  { key: 'asset_id', label: 'Asset ID', group: 'identity', width: 178 },
  { key: 'network', label: 'Network No', group: 'identity', width: 122 },
  { key: 'loi_no', label: 'L.O.I. No', group: 'loi', width: 132 },
  { key: 'loi_date', label: 'L.O.I. Date', group: 'loi', width: 112 },
  { key: 'commencement', label: 'Commencement', group: 'loi', width: 118 },
  { key: 'completion', label: 'Completion', group: 'loi', width: 118 },
  { key: 'note_sheet', label: 'Note Sheet No & Date', group: 'po', width: 172 },
  { key: 'memo', label: 'Memo No & Date', group: 'po', width: 172 },
  { key: 'req_no', label: 'REQ No.', group: 'po', width: 112 },
  { key: 'labour', label: 'Labour Amount', group: 'labour', width: 132, align: 'right' },
  { key: 'bill_sent_co_memo', label: 'Bill Sent Co. Memo', group: 'billing', width: 152 },
  { key: 'bill_sent_memo_no', label: 'Bill Sent & Memo No', group: 'billing', width: 162 },
  { key: 'division_memo_no', label: 'Division Memo No', group: 'billing', width: 142 },
  { key: 'mb_no', label: 'M.B. No.', group: 'billing', width: 100 },
  { key: 'br_no', label: 'BR No.', group: 'billing', width: 100 },
  { key: 'remarks', label: 'Remarks', group: 'billing', width: 220 },
]

const COLUMN_BY_KEY = Object.fromEntries(REGISTER_COLUMNS.map((c) => [c.key, c]))
const GROUP_BY_KEY = Object.fromEntries(REGISTER_GROUPS.map((g) => [g.key, g]))
const ALL_COLUMN_KEYS = REGISTER_COLUMNS.map((c) => c.key)
const LOCKED_COLUMN_KEYS = REGISTER_COLUMNS.filter((c) => c.locked).map((c) => c.key)
const SMART_KEYS = ['order_number', 'ccc', 'po_number', 'eoffice', 'asset_id', 'network', 'loi_no', 'labour']

const REGISTER_PRESETS = [
  { key: 'all', label: 'All 21', columns: ALL_COLUMN_KEYS },
  { key: 'essential', label: 'Essential', columns: ['order_number', 'ccc', 'po_number', 'subject', 'eoffice', 'asset_id', 'network', 'req_no', 'labour', 'remarks'] },
  { key: 'loi', label: 'LOI & Dates', columns: ['order_number', 'ccc', 'po_number', 'subject', 'loi_no', 'loi_date', 'commencement', 'completion', 'note_sheet', 'memo'] },
  { key: 'billing', label: 'Billing & MB', columns: ['order_number', 'ccc', 'po_number', 'subject', 'bill_sent_co_memo', 'bill_sent_memo_no', 'division_memo_no', 'mb_no', 'br_no', 'remarks'] },
]

const VIEW_STORAGE_KEY = 'sep_orders_view'
const COLUMNS_STORAGE_KEY = 'sep_orders_columns'
const DENSITY_STORAGE_KEY = 'sep_orders_density'
const FILTERS_OPEN_STORAGE_KEY = 'sep_orders_filters_open'

function readStored(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw == null ? fallback : JSON.parse(raw)
  } catch { return fallback }
}

function writeStored(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* ignore */ }
}

function normalizeColumns(input) {
  const set = new Set([...(Array.isArray(input) ? input : []), ...LOCKED_COLUMN_KEYS])
  return ALL_COLUMN_KEYS.filter((key) => set.has(key))
}

function sameColumns(a, b) {
  const left = normalizeColumns(a)
  const right = normalizeColumns(b)
  return left.length === right.length && left.every((key, index) => key === right[index])
}

function groupColumns(groupKey) {
  return REGISTER_COLUMNS.filter((c) => c.group === groupKey)
}

function groupVars(group) {
  return { '--grp-bg': group.bg, '--grp-soft': group.soft, '--grp-ink': group.ink }
}

function registerPair(number, dateValue) {
  const text = String(number || '').trim()
  const dateText = dateValue ? fmtDate(dateValue) : ''
  if (text && dateText) return `${text} · ${dateText}`
  return text || dateText
}

function buildRegister(o) {
  const r = o?.register || {}
  const pick = (key, fallback) => {
    const value = r[key]
    if (value !== undefined && value !== null && String(value).trim() !== '') return value
    return fallback
  }
  const rawCcc = pick('ccc', o.client_name || '')
  const cccParts = String(rawCcc || '').split('\u00b7').map((part) => part.trim()).filter(Boolean)
  return {
    order_number: pick('order_number', o.order_number || ''),
    ccc: rawCcc,
    ccc_client: pick('ccc_client', cccParts[0] || o.client_name || ''),
    ccc_division: pick('ccc_division', cccParts.length > 1 ? cccParts.slice(1).join(' \u00b7 ') : ''),
    po_number: pick('po_number', o.po_number || ''),
    eoffice: pick('eoffice', o.wbs_number || ''),
    asset_id: pick('asset_id', o.asset_id || (o.material_asset_ids || []).join(', ')),
    network: pick('network', o.network_number || ''),
    loi_no: pick('loi_no', o.loi_number || o.invoice_loi_number || ''),
    loi_date: pick('loi_date', o.loi_date ? fmtDate(o.loi_date) : (o.invoice_loi_date ? fmtDate(o.invoice_loi_date) : '')),
    commencement: pick('commencement', o.due_date || o.commencement_date ? fmtDate(o.due_date || o.commencement_date) : ''),
    completion: pick('completion', o.completion_date ? fmtDate(o.completion_date) : ''),
    note_sheet: pick('note_sheet', registerPair(o.note_sheet_no, o.note_sheet_date)),
    memo: pick('memo', registerPair(o.memo_number, o.memo_date || o.invoice_memo_date)),
    req_no: pick('req_no', o.req_no || ''),
    subject: pick('subject', o.description || o.project_name || ''),
    labour: r.labour !== undefined && r.labour !== null ? r.labour : (o.labour_value || 0),
    bill_sent_co_memo: pick('bill_sent_co_memo', o.bill_sent_company_memo || ''),
    bill_sent_memo_no: pick('bill_sent_memo_no', o.bill_sent_memo_no || ''),
    division_memo_no: pick('division_memo_no', o.division_memo_no || ''),
    mb_no: pick('mb_no', o.mb_no || ''),
    br_no: pick('br_no', o.br_no || ''),
    remarks: pick('remarks', o.remarks || ''),
  }
}

function formatRegisterValue(key, value) {
  if (key === 'labour') {
    if (value === '' || value == null) return ''
    const n = Number(value)
    return Number.isFinite(n) ? inr2(n) : ''
  }
  if (value == null) return ''
  return String(value).trim()
}

function orderSearchText(o, reg) {
  return [
    o.order_number, o.project_name, o.status, o.division_name, o.supply_name, o.substation_name,
    siteLabel(o), o.work_location, o.client_name, o.vendor_code, o.po_date, o.memo_number,
    ...ALL_COLUMN_KEYS.map((key) => (key === 'labour' ? reg.labour : reg[key])),
  ].filter(Boolean).join(' ').toLowerCase()
}

function orderNumberSortValue(value) {
  const match = String(value || '').match(/(\d+)\s*$/)
  return match ? Number(match[1]) : -1
}

function registerSortValue(o, reg, key) {
  if (key === 'order_number') return orderNumberSortValue(reg.order_number || o.order_number)
  if (key === 'labour') return Number(reg.labour) || 0
  if (COLUMN_BY_KEY[key]) return String(reg[key] || '')
  if (key === 'scheme_value' || key === 'labour_value') return Number(o[key]) || 0
  return o[key] || ''
}

function RegisterGroupCards({ reg }) {
  return (
    <div className="smart-cards">
      {REGISTER_GROUPS.map((group) => (
        <div className="reg-card" style={groupVars(group)} key={group.key}>
          <h5>{group.label}</h5>
          {groupColumns(group.key).map((col) => {
            const text = formatRegisterValue(col.key, reg[col.key])
            return (
              <div className="reg-card-row" key={col.key}>
                <span>{col.label}</span>
                <strong className={text ? '' : 'reg-empty'} title={text}>{text || '—'}</strong>
              </div>
            )
          })}
        </div>
      ))}
    </div>
  )
}

function ColumnsPicker({ columns, onChange }) {
  const [open, setOpen] = useState(false)
  const wrapRef = useRef(null)
  const activePreset = REGISTER_PRESETS.find((preset) => sameColumns(preset.columns, columns))?.key || ''

  useEffect(() => {
    if (!open) return undefined
    const onDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false)
    }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const toggle = (key) => {
    if (LOCKED_COLUMN_KEYS.includes(key)) return
    const next = columns.includes(key)
      ? columns.filter((item) => item !== key)
      : [...columns, key]
    onChange(normalizeColumns(next))
  }

  return (
    <div className="reg-cols-wrap" ref={wrapRef}>
      <button type="button" className={`btn btn-ghost btn-sm ${open ? 'is-open' : ''}`}
        onClick={() => setOpen((value) => !value)} aria-expanded={open} aria-haspopup="dialog">
        <Columns3 size={14} /> Columns
        <span className="reg-count-badge" title={`${columns.length} of ${ALL_COLUMN_KEYS.length} register columns visible`}>
          {columns.length}/{ALL_COLUMN_KEYS.length}
        </span>
        <ChevronDown size={13} />
      </button>
      {open && (
        <div className="reg-cols-pop" role="dialog" aria-label="Choose register columns">
          <div className="reg-cols-head">
            <strong>Visible columns</strong>
            <span className="small muted">{columns.length} of {ALL_COLUMN_KEYS.length}</span>
          </div>
          <div className="reg-cols-actions">
            <button type="button" className="btn-link" onClick={() => onChange(ALL_COLUMN_KEYS)}>Select all 21</button>
            <button type="button" className="btn-link" onClick={() => onChange(normalizeColumns([]))}>Required only</button>
          </div>
          <div className="reg-cols-presets" role="group" aria-label="Column presets">
            {REGISTER_PRESETS.map((preset) => (
              <button type="button" key={preset.key}
                className={`reg-preset ${activePreset === preset.key ? 'active' : ''}`}
                onClick={() => onChange(preset.columns)}>
                {preset.label}
              </button>
            ))}
          </div>
          {REGISTER_GROUPS.map((group) => (
            <div className="reg-cols-group" style={groupVars(group)} key={group.key}>
              <div className="reg-cols-group-head"><i className="reg-dot" /> {group.label}</div>
              {groupColumns(group.key).map((col) => {
                const checked = columns.includes(col.key)
                const locked = !!col.locked
                return (
                  <label key={col.key} className={`reg-col-option ${locked ? 'locked' : ''}`}>
                    <input type="checkbox" checked={checked} disabled={locked} onChange={() => toggle(col.key)} />
                    <span>{col.label}</span>
                    {locked && <span className="reg-lock" title="Always visible"><Lock size={11} /></span>}
                  </label>
                )
              })}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function RowActionsMenu({ onView, onEdit, onDelete }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ top: 0, left: 0 })
  const btnRef = useRef(null)
  const menuRef = useRef(null)

  const place = () => {
    const btn = btnRef.current
    if (!btn) return
    const rect = btn.getBoundingClientRect()
    const menuW = 160
    const menuH = 128
    const left = Math.max(8, Math.min(rect.right - menuW, window.innerWidth - menuW - 8))
    const below = rect.bottom + 6
    const top = below + menuH > window.innerHeight - 8 ? Math.max(8, rect.top - menuH - 6) : below
    setPos({ top, left })
  }

  useEffect(() => {
    if (!open) return undefined
    place()
    const onDown = (e) => {
      if (btnRef.current?.contains(e.target)) return
      if (menuRef.current?.contains(e.target)) return
      setOpen(false)
    }
    const onKey = (e) => { if (e.key === 'Escape') { setOpen(false); btnRef.current?.focus() } }
    const onMove = () => setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    window.addEventListener('resize', onMove)
    window.addEventListener('scroll', onMove, true)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
      window.removeEventListener('resize', onMove)
      window.removeEventListener('scroll', onMove, true)
    }
  }, [open])

  const choose = (fn) => (e) => {
    e.stopPropagation()
    setOpen(false)
    fn()
  }

  return (
    <>
      <button ref={btnRef} type="button"
        className={`row-menu-btn ${open ? 'open' : ''}`}
        aria-label="Order actions" aria-haspopup="menu" aria-expanded={open} title="Actions"
        onClick={(e) => { e.stopPropagation(); setOpen((v) => !v) }}>
        <MoreVertical size={16} />
      </button>
      {open && createPortal(
        <div ref={menuRef} className="row-menu" role="menu"
          style={{ top: pos.top, left: pos.left }} onClick={(e) => e.stopPropagation()}>
          <button type="button" role="menuitem" className="row-menu-item" onClick={choose(onView)}>
            <Eye size={15} /> View
          </button>
          <button type="button" role="menuitem" className="row-menu-item" onClick={choose(onEdit)}>
            <Pencil size={15} /> Edit
          </button>
          <div className="row-menu-sep" />
          <button type="button" role="menuitem" className="row-menu-item danger" onClick={choose(onDelete)}>
            <Trash2 size={15} /> Delete
          </button>
        </div>,
        document.body,
      )}
    </>
  )
}

const MATERIAL_STATUS_ICONS = {
  unreturned: { Icon: AlertTriangle, color: '#D97706' },
  not_received: { Icon: PackageX, color: '#64748B' },
  partially_received: { Icon: PackageOpen, color: '#2563EB' },
  consumption_pending: { Icon: ClipboardList, color: '#4F46E5' },
}

function materialQtyText(value) {
  const n = Number(value)
  if (!Number.isFinite(n)) return ''
  return String(Math.round(n * 10000) / 10000)
}

function MaterialStatusIcons({ status, onOpenTab }) {
  const list = status?.statuses || []
  if (!list.length) return null
  const shown = list.slice(0, 2)
  const tooltip = list
    .map((s) => `${s.label}: ${s.count} item${s.count === 1 ? '' : 's'}${s.quantity ? ` (qty ${materialQtyText(s.quantity)})` : ''}`)
    .join('\n')
  const ariaLabel = list
    .map((s) => `${s.label} for ${s.count} item${s.count === 1 ? '' : 's'}`)
    .join('; ')
  return (
    <span className="ms-icons" onClick={(e) => e.stopPropagation()}>
      {shown.map((s) => {
        const cfg = MATERIAL_STATUS_ICONS[s.key] || {}
        const Icon = cfg.Icon || AlertTriangle
        return (
          <button
            type="button"
            key={s.key}
            className="ms-icon-btn"
            title={tooltip}
            aria-label={ariaLabel}
            onClick={(e) => {
              e.stopPropagation()
              onOpenTab?.(s.tab || 'receipts')
            }}
          >
            <Icon size={15} color={cfg.color || '#64748B'} strokeWidth={2.2} aria-hidden="true" />
          </button>
        )
      })}
    </span>
  )
}

function CccCell({ reg }) {
  const primary = (reg.ccc_client || '').trim()
  const secondary = (reg.ccc_division || '').trim()
  if (!primary && !secondary) return <span className="reg-empty">—</span>
  return (
    <span className="reg-ccc-stack">
      {primary && <span className="reg-ccc-primary">{primary}</span>}
      {secondary && <span className="reg-ccc-secondary">{secondary}</span>}
    </span>
  )
}

function RegisterGrid({ items, columns, density, sort, onSort, onOpen, onEdit, onDelete, onMaterialTab }) {
  const visibleCols = columns.map((key) => COLUMN_BY_KEY[key]).filter(Boolean)
  const groups = REGISTER_GROUPS
    .map((group) => {
      const cols = visibleCols.filter((col) => col.group === group.key)
      return {
        ...group,
        cols,
        stickyCols: cols.filter((col) => col.locked),
        scrollCols: cols.filter((col) => !col.locked),
      }
    })
    .filter((group) => group.cols.length > 0)
  const tableWidth = visibleCols.reduce((sum, col) => sum + col.width, 0) + 46
  const stickyMeta = useMemo(() => {
    const map = {}
    let left = 0
    visibleCols.filter((col) => col.locked).forEach((col) => {
      map[col.key] = { left, last: false }
      left += col.width
    })
    const lockedKeys = Object.keys(map)
    if (lockedKeys.length) map[lockedKeys[lockedKeys.length - 1]].last = true
    return map
  }, [visibleCols])

  return (
    <div className="reg-scroll">
      <table className={`reg-table ${density === 'compact' ? 'compact' : ''}`} style={{ width: tableWidth }}>
        <colgroup>
          {visibleCols.map((col) => <col key={col.key} style={{ width: col.width }} />)}
          <col style={{ width: 46 }} />
        </colgroup>
        <thead>
          <tr className="reg-group-row">
            {groups.map((group) => (
              <Fragment key={group.key}>
                {group.stickyCols.length > 0 && (
                  <th colSpan={group.stickyCols.length} className="reg-group-th reg-group-sticky"
                    data-group={group.key} style={groupVars(group)}>
                    <span className="reg-group-label">{group.label}</span>
                  </th>
                )}
                {group.scrollCols.length > 0 && (
                  <th colSpan={group.scrollCols.length}
                    className={`reg-group-th ${group.stickyCols.length ? 'reg-group-cont' : ''}`}
                    data-group={group.key} style={groupVars(group)}>
                    {group.stickyCols.length === 0 && <span className="reg-group-label">{group.label}</span>}
                  </th>
                )}
              </Fragment>
            ))}
            <th rowSpan={2} className="reg-actions-head" aria-label="Actions" />
          </tr>
          <tr className="reg-col-row">
            {visibleCols.map((col) => {
              const group = GROUP_BY_KEY[col.group]
              const active = sort.key === col.key
              const sticky = stickyMeta[col.key]
              const stickyClass = sticky ? `reg-sticky ${sticky.last ? 'reg-sticky-last' : ''}` : ''
              return (
                <th key={col.key} style={{ ...groupVars(group), ...(sticky ? { left: sticky.left } : {}) }}
                  className={`reg-col-th ${stickyClass} ${active ? 'sorted' : ''} reg-sortable`}
                  data-col={col.key}
                  onClick={() => onSort(col.key)} title={`Sort by ${col.label}`}>
                  <span className="reg-col-label">
                    {col.label}
                    {active
                      ? <ChevronUp size={11} className={sort.dir === 'asc' ? 'reg-sort-arrow asc' : 'reg-sort-arrow'} />
                      : <ArrowUpDown size={10} className="reg-sort-idle" />}
                  </span>
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {items.map(({ o, reg }) => (
            <tr key={o.id} className="reg-row" onClick={() => onOpen(o)}>
              {visibleCols.map((col) => {
                const text = formatRegisterValue(col.key, reg[col.key])
                const sticky = stickyMeta[col.key]
                const stickyClass = sticky ? `reg-sticky ${sticky.last ? 'reg-sticky-last' : ''}` : ''
                const classes = [
                  stickyClass,
                  col.align === 'right' ? 'reg-num' : '',
                  col.key === 'order_number' ? 'reg-cell-sl' : '',
                  col.key === 'asset_id' ? 'reg-mono' : '',
                  col.key === 'ccc' ? 'reg-wrap-ccc' : '',
                  col.key === 'subject' ? 'reg-wrap-sub' : '',
                ].filter(Boolean).join(' ')
                if (col.key === 'order_number') {
                  return (
                    <td key={col.key} className={classes}
                      style={sticky ? { left: sticky.left } : undefined}
                      title={text ? `${col.label}: ${text}` : `${col.label}: not recorded`}>
                      <span className="reg-order-cell">
                        {text ? <span className="reg-clip">{text}</span> : <span className="reg-empty">—</span>}
                        <MaterialStatusIcons status={o.material_status}
                          onOpenTab={(tab) => onMaterialTab?.(o, tab)} />
                      </span>
                    </td>
                  )
                }
                if (col.key === 'ccc') {
                  const plain = [reg.ccc_client, reg.ccc_division].map((v) => String(v || '').trim()).filter(Boolean).join(' \u00b7 ')
                  return (
                    <td key={col.key} className={classes}
                      style={sticky ? { left: sticky.left } : undefined}
                      title={plain ? `C.C.C. Name: ${plain}` : 'C.C.C. Name: not recorded'}>
                      <CccCell reg={reg} />
                    </td>
                  )
                }
                return (
                  <td key={col.key} className={classes}
                    style={sticky ? { left: sticky.left } : undefined}
                    title={text ? `${col.label}: ${text}` : `${col.label}: not recorded`}>
                    {text
                      ? <span className="reg-clip">{text}</span>
                      : <span className="reg-empty">—</span>}
                  </td>
                )
              })}
              <td className="reg-actions-cell" onClick={(e) => e.stopPropagation()}>
                <RowActionsMenu
                  onView={() => onOpen(o)}
                  onEdit={() => onEdit(o)}
                  onDelete={() => onDelete(o)}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SmartRegisterView({ items, expanded, onToggleExpand, onOpen, onEdit, onDelete, onMaterialTab }) {
  return (
    <div className="smart-list">
      {items.map(({ o, reg }) => {
        const isOpen = expanded.has(o.id)
        return (
          <div className={`smart-item ${isOpen ? 'expanded' : ''}`} key={o.id}>
            <div className="smart-row" onClick={() => onOpen(o)}>
              {SMART_KEYS.map((key) => {
                const col = COLUMN_BY_KEY[key]
                const text = formatRegisterValue(key, reg[key])
                const classes = [
                  'smart-value',
                  key === 'order_number' ? 'reg-cell-sl' : '',
                  col.align === 'right' ? 'reg-num' : '',
                  key === 'asset_id' ? 'reg-mono' : '',
                  (key === 'ccc' || key === 'subject') ? 'wrap' : '',
                  text ? '' : 'reg-empty',
                ].filter(Boolean).join(' ')
                return (
                  <div className="smart-cell" key={key}>
                    <span className="smart-label">{col.label}</span>
                    {key === 'ccc'
                      ? <CccCell reg={reg} />
                      : key === 'order_number'
                        ? (
                          <span className={`${classes} ms-order-inline`} title={text || 'Not recorded'}>
                            <span className="ms-order-text">{text || '—'}</span>
                            <MaterialStatusIcons status={o.material_status}
                              onOpenTab={(tab) => onMaterialTab?.(o, tab)} />
                          </span>
                        )
                        : <span className={classes} title={text || 'Not recorded'}>{text || '—'}</span>}
                    {key === 'ccc' && (
                      <small className="smart-sub">{o.order_date ? fmtDate(o.order_date) : 'No order date'}</small>
                    )}
                  </div>
                )
              })}
              <div className="smart-actions" onClick={(e) => e.stopPropagation()}>
                <button className="icon-btn" title={isOpen ? 'Hide 21 register fields' : 'Show all 21 register fields'}
                  onClick={() => onToggleExpand(o.id)} aria-expanded={isOpen}>
                  {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                </button>
                <button className="icon-btn" title="Edit" onClick={() => onEdit(o)}><Pencil size={15} /></button>
                <button className="icon-btn" title="Delete" onClick={() => onDelete(o)}><Trash2 size={15} /></button>
              </div>
            </div>
            {isOpen && (
              <div className="smart-detail">
                <div className="smart-detail-head">
                  <div className="smart-detail-id">
                    <strong>{o.order_number || 'Unnumbered order'}</strong>
                    <span>{fmtDate(o.order_date)}</span>
                  </div>
                  <div className="smart-detail-tags">
                    <Badge tone={statusTone(o.status)} dot>{o.status}</Badge>
                    {o.pdf && <span className="pdf-chip" title={o.pdf.original_name}><FileText size={10} /> PDF</span>}
                  </div>
                </div>
                <RegisterGroupCards reg={reg} />
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

const DRAWER_FIELD_BY_KEY = Object.fromEntries(REGISTER_COLUMNS.map((col) => [col.key, col]))

function drawerFormFromOrder(o) {
  return {
    order_date: o.order_date || '',
    company_client_id: o.company_client_id || '',
    division_id: o.division_id || '',
    supply_id: o.supply_id || '',
    substation_id: o.substation_id || '',
    scheme_value: o.scheme_value ?? '',
    po_number: o.po_number || '',
    subject: (o.description || o.project_name || '').trim(),
    eoffice: o.wbs_number || '',
    asset_id: o.asset_id || '',
    network: o.network_number || '',
    loi_no: o.loi_number || o.invoice_loi_number || '',
    loi_date: o.loi_date || o.invoice_loi_date || '',
    commencement: o.due_date || o.commencement_date || '',
    completion: o.completion_date || '',
    note_sheet_no: o.note_sheet_no || '',
    note_sheet_date: o.note_sheet_date || '',
    memo_number: o.memo_number || '',
    memo_date: o.memo_date || o.invoice_memo_date || '',
    req_no: o.req_no || '',
    labour: o.labour_value ?? '',
    bill_sent_company_memo: o.bill_sent_company_memo || '',
    bill_sent_memo_no: o.bill_sent_memo_no || '',
    division_memo_no: o.division_memo_no || '',
    mb_no: o.mb_no || '',
    br_no: o.br_no || '',
    remarks: o.remarks || '',
    status: o.status || 'Open',
  }
}

function pillTone(status) {
  const map = {
    Open: 'amber',
    'In Progress': 'indigo',
    'On Hold': 'amber',
    Completed: 'green',
    Cancelled: 'red',
    Closed: 'slate',
  }
  return map[status] || 'slate'
}

function RegSection({ title, tone = 'identity', children }) {
  const group = GROUP_BY_KEY[tone] || GROUP_BY_KEY.identity
  return (
    <section className="reg-view-section" style={groupVars(group)}>
      <h5>{title}</h5>
      {children}
    </section>
  )
}

function DrawerField({ label, children, wide = false }) {
  return (
    <label className={`reg-edit-field ${wide ? 'wide' : ''}`}>
      <span>{label}</span>
      {children}
    </label>
  )
}

function OrderRegisterDrawer({
  item, columns, divisions, clients, startEditing = false, recentSave = 0, onClose, onCopy, onView, onSaved,
}) {
  const { o, reg } = item
  const toast = useToast()
  const [editing, setEditing] = useState(!!startEditing)
  const [form, setForm] = useState(() => drawerFormFromOrder(o))
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [confirmDiscard, setConfirmDiscard] = useState(false)
  const [step, setStep] = useState('')
  const [savedAt, setSavedAt] = useState(null)
  const initial = useMemo(() => drawerFormFromOrder(o), [o])

  useEffect(() => {
    if (recentSave > 0) setSavedAt(Date.now())
  }, [recentSave])

  useEffect(() => {
    setEditing(!!startEditing)
    setForm(drawerFormFromOrder(o))
    setErrors({})
    setConfirmDiscard(false)
    setBusy(false)
    setStep('')
    setSavedAt(null)
  }, [o.id, startEditing]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!editing) return undefined
    const onKey = (e) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      e.stopPropagation()
      if (confirmDiscard) { setConfirmDiscard(false); return }
      requestClose()
    }
    document.addEventListener('keydown', onKey, true)
    return () => document.removeEventListener('keydown', onKey, true)
  }) // eslint-disable-line react-hooks/exhaustive-deps

  const client = (clients || []).find((c) => String(c.id) === String(form.company_client_id || o.company_client_id))
  const clientLabel = client?.short_name || (o.client_name || '').split(/\s+/).map((w) => w[0]).join('').toUpperCase()
  const cccDivision = form.division_id ? (divisions.find((d) => String(d.id) === String(form.division_id))?.name || '') : ''
  const units = unitsForDivision(divisions, form.division_id)

  const dirty = editing && Object.keys(initial).some((key) => String(form[key] ?? '') !== String(initial[key] ?? ''))
  const set = (key, value) => {
    setForm((f) => ({
      ...f,
      [key]: value,
      ...(key === 'division_id' ? { supply_id: '', substation_id: '' } : {}),
      ...(key === 'supply_id' && value ? { substation_id: '' } : {}),
      ...(key === 'substation_id' && value ? { supply_id: '' } : {}),
    }))
    setErrors((e) => (e[key] ? { ...e, [key]: undefined } : e))
  }

  const requestClose = () => {
    if (editing && dirty) { setConfirmDiscard(true); return }
    if (editing) { setEditing(false); setForm(drawerFormFromOrder(o)); setErrors({}) }
    onClose()
  }

  const cancelEdit = () => {
    setEditing(false)
    setForm(drawerFormFromOrder(o))
    setErrors({})
  }

  const validate = () => {
    const e = {}
    if (!form.order_date) e.order_date = 'Order date is required'
    if (!String(form.subject || '').trim()) e.subject = 'Sub is required'
    if (form.commencement && form.completion && form.completion < form.commencement) {
      e.completion = 'Completion must not be earlier than commencement'
    }
    const labour = form.labour === '' || form.labour == null ? 0 : Number(form.labour)
    if (!Number.isFinite(labour) || labour < 0) e.labour = 'Labour amount cannot be negative'
    const scheme = form.scheme_value === '' || form.scheme_value == null ? 0 : Number(form.scheme_value)
    if (!Number.isFinite(scheme) || scheme < 0) e.scheme_value = 'Scheme value cannot be negative'
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const save = async () => {
    if (!validate()) return
    setBusy(true)
    setStep('Saving...')
    try {
      const payload = {
        order_date: form.order_date || null,
        company_client_id: form.company_client_id || null,
        division_id: form.division_id || null,
        supply_id: form.supply_id || null,
        substation_id: form.substation_id || null,
        scheme_value: form.scheme_value === '' || form.scheme_value == null ? 0 : Number(form.scheme_value),
        po_number: form.po_number || '',
        description: form.subject || '',
        wbs_number: form.eoffice || '',
        asset_id: form.asset_id || '',
        network_number: form.network || '',
        loi_number: form.loi_no || '',
        loi_date: form.loi_date || '',
        due_date: form.commencement || '',
        completion_date: form.completion || '',
        note_sheet_no: form.note_sheet_no || '',
        note_sheet_date: form.note_sheet_date || '',
        memo_number: form.memo_number || '',
        memo_date: form.memo_date || '',
        req_no: form.req_no || '',
        labour_value: form.labour === '' || form.labour == null ? 0 : Number(form.labour),
        bill_sent_company_memo: form.bill_sent_company_memo || '',
        bill_sent_memo_no: form.bill_sent_memo_no || '',
        division_memo_no: form.division_memo_no || '',
        mb_no: form.mb_no || '',
        br_no: form.br_no || '',
        remarks: form.remarks || '',
        status: form.status || 'Open',
      }
      await api.put(`/orders/${o.id}`, payload)
      toast.success('Work order updated')
      setEditing(false)
      onSaved && onSaved()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
      setStep('')
    }
  }

  const editField = (key, opts = {}) => {
    const col = DRAWER_FIELD_BY_KEY[key]
    const label = opts.label || col?.label || key
    const value = form[key] ?? ''
    const err = errors[key]
    return (
      <DrawerField key={key} label={label} wide={opts.wide}>
        <input type={opts.type || 'text'} className={`input input-sm ${err ? 'invalid' : ''}`}
          value={value} onChange={(e) => set(key, e.target.value)}
          placeholder={opts.placeholder || ''} min={opts.min} step={opts.step}
          autoFocus={opts.autoFocus} />
        {err && <em className="reg-edit-error">{err}</em>}
      </DrawerField>
    )
  }

  return (
    <>
      <div className="reg-drawer-backdrop" onClick={requestClose} />
      <aside className={`reg-drawer ${editing ? 'is-editing' : ''}`} role="dialog"
        aria-label={`Register details for ${o.order_number || 'order'}`}>
        <div className="reg-drawer-head">
          <div className="reg-drawer-title">
            <span className="reg-eyebrow">Work Order Register</span>
            <div className="reg-title-line">
              <h3>{o.order_number || 'Unnumbered order'}</h3>
              {o.order_number && (
                <button type="button" className="reg-copy-btn" aria-label="Copy order number"
                  title="Copy order number"
                  onClick={async () => {
                    try { await copyTextToClipboard(o.order_number); toast.success('Order number copied') }
                    catch { toast.error('Unable to copy order number') }
                  }}>
                  <Copy size={14} />
                </button>
              )}
            </div>
            <p>{editing ? (form.subject || 'No sub entered') : (reg.subject || o.project_name || 'No project name')}</p>
            <div className="reg-drawer-tags">
              <span className={`reg-state-pill ${pillTone(editing ? form.status : o.status)}`}>
                <i /> {editing ? form.status : o.status}
              </span>
              {editing && <span className="reg-state-pill indigo"><i /> Editing</span>}
              <span className="reg-state-pill labour">Labour {inr2(editing ? form.labour : reg.labour)}</span>
              {o.pdf && <span className="pdf-chip" title={o.pdf.original_name}><FileText size={10} /> PDF</span>}
            </div>
          </div>
          <button className="icon-btn" onClick={requestClose} aria-label="Close register details"><X size={18} /></button>
        </div>
        <div className="reg-drawer-body">
          {editing ? (
            <>
              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.identity)}>
                <h4>Overview &amp; Assignment</h4>
                <div className="reg-edit-grid cols-3">
                  <DrawerField label="Order Date">
                    <DateInput className={`input input-sm ${errors.order_date ? 'invalid' : ''}`} value={form.order_date || ''}
                      onChange={(_v) => set('order_date', _v)} />
                    {errors.order_date && <em className="reg-edit-error">{errors.order_date}</em>}
                  </DrawerField>
                  <DrawerField label="Division">
                    <select className="select input-sm" value={form.division_id || ''}
                      onChange={(e) => set('division_id', e.target.value)}>
                      <option value="">No division</option>
                      {(divisions || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                    </select>
                  </DrawerField>
                  <DrawerField label="Supply / Substation">
                    <select className="select input-sm" value={form.supply_id || ''}
                      disabled={!form.division_id}
                      onChange={(e) => set('supply_id', e.target.value)}>
                      <option value="">Not Applicable</option>
                      {units.supplies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  </DrawerField>
                  <DrawerField label="Substation">
                    <select className="select input-sm" value={form.substation_id || ''}
                      disabled={!form.division_id}
                      onChange={(e) => set('substation_id', e.target.value)}>
                      <option value="">Not Applicable</option>
                      {units.substations.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  </DrawerField>
                  <DrawerField label="Scheme Value (₹)">
                    <input type="number" min="0" step="0.01" className={`input input-sm ${errors.scheme_value ? 'invalid' : ''}`}
                      value={form.scheme_value} onChange={(e) => set('scheme_value', e.target.value)} />
                    {errors.scheme_value && <em className="reg-edit-error">{errors.scheme_value}</em>}
                  </DrawerField>
                  <DrawerField label="Actual Cost">
                    <input type="text" className="input input-sm reg-readonly-input" value={inr(o.actual_cost)} readOnly
                      aria-label="Actual cost" />
                  </DrawerField>
                </div>
                <div className="reg-progress-field">
                  <div className="reg-progress-field-top">
                    <span>Progress</span>
                    <strong>{o.progress}% ({o.completed_count}/{o.assignment_count})</strong>
                  </div>
                  <div className="reg-mini-progress"><Progress value={o.progress || 0} tone="success" /></div>
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.identity)}>
                <h4>Identity &amp; Office</h4>
                <div className="reg-edit-grid cols-3">
                  <DrawerField label="Order ID">
                    <input type="text" className="input input-sm reg-readonly-input" value={o.order_number || '—'} readOnly
                      aria-label="Order ID" />
                  </DrawerField>
                  <DrawerField label="C.C.C. Name">
                    <select className="select input-sm" value={form.company_client_id || ''}
                      onChange={(e) => set('company_client_id', e.target.value)}>
                      <option value="">No company / client</option>
                      {(clients || []).filter((c) => c.active || String(c.id) === String(form.company_client_id)).map((c) => (
                        <option key={c.id} value={c.id}>{c.short_name || c.name}</option>
                      ))}
                    </select>
                    {clientLabel || cccDivision ? (
                      <em className="reg-edit-preview reg-ccc-stack">
                        {clientLabel && <span className="reg-ccc-primary">{clientLabel}</span>}
                        {cccDivision && <span className="reg-ccc-secondary">{cccDivision}</span>}
                      </em>
                    ) : (
                      <em className="reg-edit-preview">No C.C.C selected</em>
                    )}
                  </DrawerField>
                  {editField('po_number', { label: 'P.O. Number', placeholder: 'Enter P.O. Number' })}
                  <label className="reg-edit-field wide">
                    <span>Subject / Work Description</span>
                    <textarea className={`textarea input-sm ${errors.subject ? 'invalid' : ''}`} rows={2}
                      value={form.subject} onChange={(e) => set('subject', e.target.value)}
                      placeholder="Scope / subject of the work" />
                    {errors.subject && <em className="reg-edit-error">{errors.subject}</em>}
                  </label>
                  {editField('eoffice', { label: 'E-Office No.', placeholder: 'Enter E-Office No.' })}
                  {editField('asset_id', { label: 'Asset ID', placeholder: 'Enter Asset ID' })}
                  {editField('network', { label: 'Network No.', placeholder: 'Enter Network No.' })}
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.loi)}>
                <h4>LOI &amp; Schedule</h4>
                <div className="reg-edit-grid cols-2">
                  {editField('loi_no', { label: 'L.O.I. No.', placeholder: 'Enter L.O.I. No.' })}
                  {editField('loi_date', { label: 'L.O.I. Date', type: 'date' })}
                  {editField('commencement', { label: 'Commencement Date', type: 'date' })}
                  {editField('completion', { label: 'Completion Date', type: 'date' })}
                  {errors.completion && <em className="reg-edit-error wide">{errors.completion}</em>}
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.po)}>
                <h4>PO &amp; Work Info</h4>
                <div className="reg-edit-grid cols-2">
                  {editField('note_sheet_no', { placeholder: 'Note Sheet No' })}
                  {editField('note_sheet_date', { type: 'date' })}
                  {editField('memo_number', { placeholder: 'Memo No' })}
                  {editField('memo_date', { type: 'date' })}
                  {editField('req_no', { placeholder: 'REQ No.' })}
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.labour)}>
                <h4>Labour Value</h4>
                <div className="reg-edit-grid cols-2">
                  <label className="reg-edit-field">
                    <span>Labour Amount (₹)</span>
                    <input type="number" min="0" step="0.01" className={`input input-sm ${errors.labour ? 'invalid' : ''}`}
                      value={form.labour} onChange={(e) => set('labour', e.target.value)} />
                    {errors.labour && <em className="reg-edit-error">{errors.labour}</em>}
                  </label>
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.billing)}>
                <h4>Billing / MB / Remarks</h4>
                <div className="reg-edit-grid cols-2">
                  {editField('bill_sent_co_memo', { placeholder: 'Bill Sent Co. Memo' })}
                  {editField('bill_sent_memo_no', { placeholder: 'Bill Sent & Memo No' })}
                  {editField('division_memo_no', { placeholder: 'Division Memo No' })}
                  {editField('mb_no', { placeholder: 'M.B. No.' })}
                  {editField('br_no', { placeholder: 'BR No.' })}
                  <label className="reg-edit-field wide">
                    <span>Remarks</span>
                    <textarea className="textarea input-sm" rows={2} value={form.remarks}
                      onChange={(e) => set('remarks', e.target.value)} />
                  </label>
                </div>
              </div>

              <div className="reg-edit-section" style={groupVars(GROUP_BY_KEY.identity)}>
                <h4>Status</h4>
                <div className="reg-edit-grid cols-2">
                  <label className="reg-edit-field">
                    <span>Order status</span>
                    <select className="select input-sm" value={form.status}
                      onChange={(e) => set('status', e.target.value)}>
                      {STATUSES.map((s) => <option key={s}>{s}</option>)}
                    </select>
                  </label>
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="reg-view-overview" style={groupVars(GROUP_BY_KEY.identity)}>
                <h4>Overview &amp; Assignment</h4>
                <div className="reg-view-overview-grid">
                  <div><span>Order date</span><strong>{fmtDate(o.order_date)}</strong></div>
                  <div><span>Division</span><strong>{o.division_name || '—'}</strong></div>
                  <div><span>Supply / Substation</span><strong>{o.supply_name || siteLabel(o)}</strong></div>
                  <div><span>Substation</span><strong>{o.substation_name || 'Not Applicable'}</strong></div>
                  <div><span>Scheme value (₹)</span><strong>{inr(o.scheme_value)}</strong></div>
                  <div><span>Actual cost</span><strong>{inr(o.actual_cost)}</strong></div>
                </div>
                <div className="reg-progress-row">
                  <span>Progress</span>
                  <strong>{o.progress}% ({o.completed_count}/{o.assignment_count})</strong>
                  <div className="reg-mini-progress"><Progress value={o.progress || 0} tone="success" /></div>
                </div>
              </div>
              <div className="reg-view-sections">
                <RegSection title="Identity & Office" tone="identity">
                  <div className="reg-view-grid cols-3">
                    <div><span>Order ID</span><strong>{reg.order_number || '—'}</strong></div>
                    <div>
                      <span>C.C.C. Name</span>
                      <CccCell reg={reg} />
                    </div>
                    <div><span>P.O. Number</span><strong>{reg.po_number || '—'}</strong></div>
                    <div className="wide"><span>Subject / Work Description</span><strong>{reg.subject || '—'}</strong></div>
                    <div><span>E-Office No.</span><strong>{reg.eoffice || '—'}</strong></div>
                    <div><span>Asset ID</span><strong>{reg.asset_id || '—'}</strong></div>
                    <div><span>Network No.</span><strong>{reg.network || '—'}</strong></div>
                  </div>
                </RegSection>
                <RegSection title="LOI & Schedule" tone="loi">
                  <div className="reg-view-grid cols-2">
                    <div><span>L.O.I. No.</span><strong>{reg.loi_no || '—'}</strong></div>
                    <div><span>L.O.I. Date</span><strong>{reg.loi_date || '—'}</strong></div>
                    <div><span>Commencement Date</span><strong>{reg.commencement || '—'}</strong></div>
                    <div><span>Completion Date</span><strong>{reg.completion || '—'}</strong></div>
                  </div>
                </RegSection>
                {REGISTER_GROUPS.filter((g) => !['identity', 'loi'].includes(g.key)).map((group) => (
                  <RegSection key={group.key} title={group.label} tone={group.key}>
                    <div className="reg-view-grid">
                      {groupColumns(group.key).map((col) => {
                        const text = formatRegisterValue(col.key, reg[col.key])
                        return (
                          <div key={col.key} className={col.key === 'remarks' ? 'wide' : ''}>
                            <span>{col.label}</span>
                            <strong className={text ? '' : 'reg-empty'}>{text || '—'}</strong>
                          </div>
                        )
                      })}
                    </div>
                  </RegSection>
                ))}
              </div>
            </>
          )}
        </div>
        <div className="reg-drawer-foot">
          {editing ? (
            <>
              <span className="reg-edit-note">{step || (dirty ? 'Unsaved changes' : (savedAt ? 'Draft saved just now' : 'No changes yet'))}</span>
              <button className="btn btn-ghost btn-sm" onClick={cancelEdit} disabled={busy}>Cancel</button>
              <button className="btn btn-primary btn-sm" onClick={save} disabled={busy || !dirty}>
                {busy ? <Spinner size={14} /> : 'Save Changes'}
              </button>
            </>
          ) : (
            <>
              <button className="btn btn-ghost btn-sm" onClick={() => onCopy(item)}
                title={`Copy ${columns.length} visible column${columns.length === 1 ? '' : 's'}`}>
                <Copy size={14} /> Copy Row
              </button>
              <button className="btn btn-ghost btn-sm" onClick={() => onView(o)}><ExternalLink size={14} /> Open order</button>
              <button className="btn btn-primary btn-sm"
                onClick={() => { setErrors({}); setForm(drawerFormFromOrder(o)); setEditing(true) }}>
                <Pencil size={14} /> Edit Order
              </button>
            </>
          )}
        </div>
      </aside>
      <ConfirmDialog open={confirmDiscard} onClose={() => setConfirmDiscard(false)}
        onConfirm={() => { setConfirmDiscard(false); setEditing(false); onClose() }}
        title="Discard unsaved changes?"
        message="Your edits to this work order have not been saved. Closing now will discard them."
        confirmLabel="Discard changes" backdropClassName="reg-confirm-backdrop" />
    </>
  )
}

function copyTextToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text)
  return new Promise((resolve, reject) => {
    try {
      const area = document.createElement('textarea')
      area.value = text
      area.setAttribute('readonly', '')
      area.style.position = 'fixed'
      area.style.top = '-1000px'
      document.body.appendChild(area)
      area.select()
      const ok = document.execCommand('copy')
      area.remove()
      if (ok) resolve()
      else reject(new Error('Copy failed'))
    } catch (err) { reject(err) }
  })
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
  const [ccc, setCcc] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [orgFilters, setOrgFilters] = useState({ division_id: '', supply_id: '', substation_id: '' })
  const [filtersOpen, setFiltersOpenState] = useState(() => readStored(FILTERS_OPEN_STORAGE_KEY, false) === true)
  const [exportOpen, setExportOpen] = useState(false)
  const exportRef = useRef(null)
  const filterToggleRef = useRef(null)
  const filterPanelRef = useRef(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [sort, setSort] = useState({ key: 'order_number', dir: 'desc' })
  const [view, setViewState] = useState(() => (readStored(VIEW_STORAGE_KEY, 'smart') === 'excel' ? 'excel' : 'smart'))
  const [columns, setColumns] = useState(() => normalizeColumns(readStored(COLUMNS_STORAGE_KEY, ALL_COLUMN_KEYS)))
  const [density, setDensityState] = useState(() => (readStored(DENSITY_STORAGE_KEY, 'comfortable') === 'compact' ? 'compact' : 'comfortable'))
  const [exporting, setExporting] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const [drawerId, setDrawerId] = useState(null)
  const [drawerEdit, setDrawerEdit] = useState(false)
  const [drawerCount, setDrawerCount] = useState(0)
  const navigate = useNavigate()
  const toast = useToast()

  const setView = (next) => {
    setViewState(next)
    writeStored(VIEW_STORAGE_KEY, next)
  }

  const setDensity = (next) => {
    setDensityState(next)
    writeStored(DENSITY_STORAGE_KEY, next)
  }

  const setFiltersOpen = (next) => {
    setFiltersOpenState(next)
    writeStored(FILTERS_OPEN_STORAGE_KEY, next)
  }

  useEffect(() => {
    if (!exportOpen) return undefined
    const onDown = (e) => {
      if (exportRef.current && !exportRef.current.contains(e.target)) setExportOpen(false)
    }
    const onKey = (e) => { if (e.key === 'Escape') setExportOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [exportOpen])

  const applyColumns = (next) => {
    const normalized = normalizeColumns(next)
    setColumns(normalized)
    writeStored(COLUMNS_STORAGE_KEY, normalized)
  }

  const load = () => {
    setLoading(true)
    api.get('/orders').then(setRows).catch((e) => toast.error(e.message)).finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    api.get('/divisions').then(setDivisions).catch(() => {})
    api.get('/company-clients').then(setClients).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const editId = params.get('edit')
    if (!editId || !rows.length) return
    const target = rows.find((r) => String(r.id) === String(editId))
    if (target) {
      setEditing(target)
      setFormOpen(true)
      window.history.replaceState({}, '', '/orders')
    }
  }, [rows])

  const cccOptions = useMemo(() => (
    Array.from(new Set(rows.map((r) => (r.client_name || '').trim()).filter(Boolean)))
      .sort((a, b) => a.localeCompare(b))
  ), [rows])

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase()
    let out = rows.filter((o) => {
      if (status && o.status !== status) return false
      if (ccc && (o.client_name || '').trim() !== ccc) return false
      if (orgFilters.division_id && String(o.division_id || '') !== String(orgFilters.division_id)) return false
      if (orgFilters.supply_id && String(o.supply_id || '') !== String(orgFilters.supply_id)) return false
      if (orgFilters.substation_id && String(o.substation_id || '') !== String(orgFilters.substation_id)) return false
      if (fromDate && (!o.order_date || o.order_date < fromDate)) return false
      if (toDate && (!o.order_date || o.order_date > toDate)) return false
      if (term) {
        const reg = buildRegister(o)
        if (!orderSearchText(o, reg).includes(term)) return false
      }
      return true
    })
    out = out.map((o) => ({ o, reg: buildRegister(o) }))
    out.sort((a, b) => {
      const av = registerSortValue(a.o, a.reg, sort.key)
      const bv = registerSortValue(b.o, b.reg, sort.key)
      if (typeof av === 'string' || typeof bv === 'string') {
        const left = String(av || '')
        const right = String(bv || '')
        return sort.dir === 'asc' ? left.localeCompare(right) : right.localeCompare(left)
      }
      return sort.dir === 'asc' ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
    })
    return out
  }, [rows, search, status, ccc, fromDate, toDate, orgFilters, sort])

  useEffect(() => { setPage(1) }, [search, status, ccc, fromDate, toDate, orgFilters, pageSize])

  useEffect(() => {
    if (!drawerId) return undefined
    const onKey = (e) => { if (e.key === 'Escape' && !e.defaultPrevented) setDrawerId(null) }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [drawerId])

  useEffect(() => {
    if (drawerId && !filtered.some((item) => item.o.id === drawerId)) setDrawerId(null)
  }, [drawerId, filtered])

  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)
  const drawerItem = useMemo(() => (
    drawerId ? filtered.find((item) => item.o.id === drawerId) || null : null
  ), [drawerId, filtered])

  const toggleSort = (key) => setSort((s) => ({ key, dir: s.key === key && s.dir === 'desc' ? 'asc' : 'desc' }))

  const toggleExpand = (id) => setExpanded((prev) => {
    const next = new Set(prev)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    return next
  })

  const resetFilters = () => {
    setSearch('')
    setStatus('')
    setCcc('')
    setFromDate('')
    setToDate('')
    setOrgFilters({ division_id: '', supply_id: '', substation_id: '' })
  }

  const filtersActive = !!(search || status || ccc || fromDate || toDate
    || orgFilters.division_id || orgFilters.supply_id || orgFilters.substation_id)

  const exportFilters = () => ({
    search: search.trim(),
    status,
    client_name: ccc,
    division_id: orgFilters.division_id,
    supply_id: orgFilters.supply_id,
    substation_id: orgFilters.substation_id,
    from: fromDate,
    to: toDate,
  })

  const exportRegister = async (format) => {
    if (!filtered.length) {
      toast.info('No orders to export with the current filters')
      return
    }
    setExporting(format)
    try {
      await downloadOrdersRegister(exportFilters(), columns, format)
      toast.success(`${format === 'csv' ? 'CSV' : 'Excel'} register downloaded`)
    } catch (e) { toast.error(e.message) } finally { setExporting('') }
  }

  const copyRow = async (item) => {
    const text = columns
      .map((key) => formatRegisterValue(key, item.reg[key]))
      .map((value) => value || '')
      .join('\t')
    try {
      await copyTextToClipboard(text)
      toast.success(`Copied row (${columns.length} column${columns.length === 1 ? '' : 's'})`)
    } catch (e) { toast.error(e.message || 'Unable to copy row') }
  }

  const openEdit = (o) => {
    setDrawerId(o.id)
    setDrawerEdit(true)
  }

  const openDrawer = (o) => {
    setDrawerEdit(false)
    setDrawerId(o.id)
  }

  const remove = async () => {
    setBusy(true)
    try {
      await api.del(`/orders/${deleting.id}`)
      toast.success('Order deleted')
      if (drawerId === deleting.id) setDrawerId(null)
      setDeleting(null); load()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const counts = useMemo(() => Object.fromEntries(STATUSES.map((s) => [s, rows.filter((r) => r.status === s).length])), [rows])
  const totalLabour = filtered.reduce((s, item) => s + (item.o.labour_value || 0), 0)
  const totalScheme = filtered.reduce((s, item) => s + (item.o.scheme_value || 0), 0)
  const totalActual = filtered.reduce((s, item) => s + (item.o.actual_cost || 0), 0)
  const filterUnits = useMemo(
    () => unitsForDivision(divisions, orgFilters.division_id),
    [divisions, orgFilters.division_id],
  )
  const divisionName = useMemo(
    () => divisions.find((d) => String(d.id) === String(orgFilters.division_id))?.name || '',
    [divisions, orgFilters.division_id],
  )
  const supplyName = useMemo(
    () => filterUnits.supplies.find((s) => String(s.id) === String(orgFilters.supply_id))?.name || '',
    [filterUnits, orgFilters.supply_id],
  )
  const substationName = useMemo(
    () => filterUnits.substations.find((s) => String(s.id) === String(orgFilters.substation_id))?.name || '',
    [filterUnits, orgFilters.substation_id],
  )
  const activeChips = [
    fromDate && { key: 'from', label: 'From', value: fmtDate(fromDate), onClear: () => setFromDate('') },
    toDate && { key: 'to', label: 'To', value: fmtDate(toDate), onClear: () => setToDate('') },
    ccc && { key: 'ccc', label: 'C.C.C', value: ccc, onClear: () => setCcc('') },
    orgFilters.division_id && { key: 'division', label: 'Division', value: divisionName || 'Selected', onClear: () => setOrgFilters((f) => ({ ...f, division_id: '', supply_id: '', substation_id: '' })) },
    orgFilters.supply_id && { key: 'supply', label: 'Supply', value: supplyName || 'Selected', onClear: () => setOrgFilters((f) => ({ ...f, supply_id: '' })) },
    orgFilters.substation_id && { key: 'substation', label: 'Substation', value: substationName || 'Selected', onClear: () => setOrgFilters((f) => ({ ...f, substation_id: '' })) },
  ].filter(Boolean)
  const activeFilterCount = activeChips.length

  return (
    <>
      <div className="page-head ord-head">
        <div>
          <div className="ord-title-row">
            <h1>Work Orders</h1>
            <span className="ord-count-pill">{filtered.length} order{filtered.length === 1 ? '' : 's'}</span>
          </div>
          <p>Central register of client orders, labour and scheme values, and work progress.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-primary" onClick={() => { setEditing(null); setFormOpen(true) }}>
            <Plus size={16} /> New order
          </button>
        </div>
      </div>

      <div className="stats-grid ord-metrics">
        <div className="stat-card stat-primary">
          <div className="stat-top"><span className="stat-label">Total Orders</span><span className="stat-icon"><ClipboardList size={17} /></span></div>
          <div className="stat-value">{filtered.length}</div>
          <div className="stat-foot">
            <span className="stat-sub">{counts['In Progress']} In progress · {counts.Open} Open</span>
            <span className="stat-trend up">Live</span>
          </div>
        </div>
        <div className="stat-card stat-info">
          <div className="stat-top"><span className="stat-label">Scheme Value</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totalScheme)}</div>
          <div className="stat-foot">
            <span className="stat-sub">Labour {inr(totalLabour)}</span>
            <span className="stat-trend up">{rows.length ? Math.round((totalActual / (totalScheme || 1)) * 100) : 0}% used</span>
          </div>
        </div>
        <div className="stat-card stat-accent">
          <div className="stat-top"><span className="stat-label">Actual Cost</span><span className="stat-icon"><IndianRupee size={17} /></span></div>
          <div className="stat-value">{inr(totalActual)}</div>
          <div className="stat-foot"><span className="stat-sub">Across linked assignments</span></div>
        </div>
        <div className={`stat-card ${totalScheme - totalActual >= 0 ? 'stat-success' : 'stat-danger'}`}>
          <div className="stat-top"><span className="stat-label">Scheme Remaining</span><span className="stat-icon"><CheckCircle2 size={17} /></span></div>
          <div className="stat-value">{inr(totalScheme - totalActual)}</div>
          <div className="stat-foot"><span className="stat-sub">{totalScheme ? Math.round((totalActual / totalScheme) * 100) : 0}% of scheme used</span></div>
        </div>
      </div>

      <Card className="ord-register-card">
        <div className="ord-register-tabs">
          <Tabs active={status} onChange={setStatus}
            tabs={[{ key: '', label: 'All orders', count: rows.length },
              ...STATUSES.map((s) => ({ key: s, label: s, count: counts[s] }))]} />
        </div>

        <div className="reg-bar">
          <div className="reg-bar-left">
            <div className="reg-search-wrap">
              <SearchBox value={search} onChange={setSearch} placeholder="Search all register fields..." />
            </div>
            <button type="button" ref={filterToggleRef}
              className={`reg-filter-toggle ${filtersOpen ? 'is-open' : ''}`}
              aria-expanded={filtersOpen} aria-controls="orders-filter-panel"
              onClick={() => setFiltersOpen(!filtersOpen)}>
              <SlidersHorizontal size={14} />
              <span>Filters</span>
              {activeFilterCount > 0 && <span className="reg-filter-count">{activeFilterCount}</span>}
              <ChevronDown size={13} className="reg-filter-chev" />
            </button>
            {filtersActive && (
              <button type="button" className="btn-link reg-clear-link" onClick={resetFilters}>Clear</button>
            )}
            {view === 'excel' && (
              <span className="reg-grid-hint">Order ID, C.C.C. Name, P.O. No. and Sub stay frozen while scrolling.</span>
            )}
          </div>
          <div className="reg-bar-right">
            <div className="reg-seg" role="group" aria-label="View mode">
              <button type="button" className={view === 'smart' ? 'active' : ''} onClick={() => setView('smart')}>
                <LayoutList size={14} /> Smart
              </button>
              <button type="button" className={view === 'excel' ? 'active' : ''} onClick={() => setView('excel')}>
                <Table2 size={14} /> Excel Grid
              </button>
            </div>
            <div className="reg-seg reg-density" role="group" aria-label="Row density">
              <button type="button" className={density === 'comfortable' ? 'active' : ''} onClick={() => setDensity('comfortable')}>Comfortable</button>
              <button type="button" className={density === 'compact' ? 'active' : ''} onClick={() => setDensity('compact')}>Compact</button>
            </div>
            <div className="reg-cols-group-wrap">
              <ColumnsPicker columns={columns} onChange={applyColumns} />
            </div>
            <div className="reg-export-wrap" ref={exportRef}>
              <button type="button" className="btn btn-primary btn-sm" disabled={!!exporting}
                onClick={() => setExportOpen((v) => !v)} aria-expanded={exportOpen} aria-haspopup="menu">
                <Download size={14} /> {exporting ? 'Preparing...' : 'Export'} <ChevronDown size={13} />
              </button>
              {exportOpen && (
                <div className="reg-export-menu" role="menu" aria-label="Export register">
                  <button type="button" role="menuitem" disabled={!!exporting}
                    onClick={() => { setExportOpen(false); exportRegister('excel') }}>
                    <FileSpreadsheet size={14} /> Excel (.xlsx)
                  </button>
                  <button type="button" role="menuitem" disabled={!!exporting}
                    onClick={() => { setExportOpen(false); exportRegister('csv') }}>
                    <FileSpreadsheet size={14} /> CSV (.csv)
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        {!filtersOpen && activeChips.length > 0 && (
          <div className="reg-chips" aria-label="Active filters">
            {activeChips.map((chip) => (
              <span className="reg-chip" key={chip.key}>
                {chip.label}: <strong title={chip.value}>{chip.value}</strong>
                <button type="button" aria-label={`Remove ${chip.label} filter`} onClick={chip.onClear}>
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
        )}

        <div id="orders-filter-panel" ref={filterPanelRef} aria-hidden={!filtersOpen}
          className={`reg-filter-panel ${filtersOpen ? 'open' : ''}`}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              setFiltersOpen(false)
              filterToggleRef.current?.focus()
            }
          }}>
          <div className="reg-filter-inner">
            <div className="reg-filter-box">
              <div className="reg-filter-grid">
                <label className="reg-filter-field">
                  <span>From Date</span>
                  <DateInput className="input" value={fromDate} onChange={(_v) => setFromDate(_v)} />
                </label>
                <label className="reg-filter-field">
                  <span>To Date</span>
                  <DateInput className="input" value={toDate} onChange={(_v) => setToDate(_v)} />
                </label>
                <label className="reg-filter-field">
                  <span>C.C.C Office</span>
                  <select className="select" value={ccc} onChange={(e) => setCcc(e.target.value)}>
                    <option value="">All C.C.C offices</option>
                    {cccOptions.map((name) => <option key={name} value={name}>{name}</option>)}
                  </select>
                </label>
                <label className="reg-filter-field">
                  <span>Division</span>
                  <select className="select" value={orgFilters.division_id || ''}
                    onChange={(e) => setOrgFilters((f) => ({ ...f, division_id: e.target.value, supply_id: '', substation_id: '' }))}>
                    <option value="">All divisions</option>
                    {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </label>
                <label className="reg-filter-field">
                  <span>Supply</span>
                  <select className="select" value={orgFilters.supply_id || ''} disabled={!orgFilters.division_id}
                    onChange={(e) => setOrgFilters((f) => ({
                      ...f, supply_id: e.target.value,
                      substation_id: e.target.value ? '' : (f.substation_id || ''),
                    }))}>
                    <option value="">All supplies</option>
                    {filterUnits.supplies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </label>
                <label className="reg-filter-field">
                  <span>Substation</span>
                  <select className="select" value={orgFilters.substation_id || ''} disabled={!orgFilters.division_id}
                    onChange={(e) => setOrgFilters((f) => ({
                      ...f, substation_id: e.target.value,
                      supply_id: e.target.value ? '' : (f.supply_id || ''),
                    }))}>
                    <option value="">All substations</option>
                    {filterUnits.substations.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </label>
              </div>
              <div className="reg-filter-foot">
                <span className="reg-filter-result">Showing {filtered.length} matching order{filtered.length === 1 ? '' : 's'}</span>
                <div className="reg-filter-actions">
                  <button type="button" className="btn btn-ghost btn-sm" onClick={resetFilters}>
                    <RotateCcw size={13} /> Reset filters
                  </button>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => setFiltersOpen(false)}>Done</button>
                </div>
              </div>
            </div>
          </div>
        </div>

        {loading ? <Loading label="Loading orders..." /> : filtered.length === 0 ? (
          <Empty icon={ClipboardList} title="No orders found"
            message={filtersActive ? 'No work orders match the current search and filters.' : 'Create an order to group daily work under a client budget.'}
            action={filtersActive
              ? <button className="btn btn-ghost btn-sm" onClick={resetFilters}><RotateCcw size={14} /> Clear filters</button>
              : <button className="btn btn-primary btn-sm" onClick={() => { setEditing(null); setFormOpen(true) }}><Plus size={14} /> New order</button>} />
        ) : (
          <>
            {view === 'excel' ? (
              <RegisterGrid items={paged} columns={columns} density={density} sort={sort}
                onSort={toggleSort} onOpen={openDrawer} onEdit={openEdit}
                onDelete={setDeleting}
                onMaterialTab={(o, tab) => navigate(`/orders/${o.id}?tab=${tab}`)} />
            ) : (
              <SmartRegisterView items={paged} expanded={expanded} onToggleExpand={toggleExpand}
                onOpen={openDrawer} onEdit={openEdit} onDelete={setDeleting}
                onMaterialTab={(o, tab) => navigate(`/orders/${o.id}?tab=${tab}`)} />
            )}
            <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
          </>
        )}
      </Card>

      {drawerItem && (
        <OrderRegisterDrawer item={drawerItem} columns={columns}
          divisions={divisions} clients={clients} startEditing={drawerEdit} recentSave={drawerCount}
          onClose={() => { setDrawerId(null); setDrawerEdit(false) }}
          onCopy={copyRow} onView={(o) => navigate(`/orders/${o.id}`)}
          onSaved={() => { setDrawerEdit(false); setDrawerCount((c) => c + 1); load() }} />
      )}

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
