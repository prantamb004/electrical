import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft, Check, Plus, Trash2, AlertTriangle, FileText, Image as ImageIcon,
  Sparkles, UploadCloud, FileSpreadsheet,
} from 'lucide-react'
import { api, getToken } from '../api'
import { useToast } from '../components/Toast'
import {
  Badge, Card, Empty, Field, Loading, Modal, Pagination, Spinner, SearchBox,
} from '../components/ui'
import { fileSize, inr2, todayISO } from '../utils'

const FIELD_DEFS = [
  ['order_number', 'Work order number', false],
  ['order_date', 'Order date', false],
  ['po_number', 'PO number', false],
  ['po_date', 'PO date', false],
  ['memo_number', 'Memo number', false],
  ['memo_date', 'Memo date', false],
  ['due_date', 'Date of commencement', true],
  ['completion_date', 'Date of completion', true],
  ['division', 'Division', false],
  ['plant', 'Plant', false],
  ['store_name', 'Store / store name', false],
  ['contractor_name', 'Contractor name', false],
  ['client_name', 'Client / department', false],
  ['project_name', 'Project / scheme name', false],
  ['project_id', 'Project Id and Order Number', false],
  ['wbs_number', 'E Office Number', false],
  ['network_number', 'Network number', false],
  ['reservation_number', 'Reservation number', false],
  ['req_no', 'Req No', false],
  ['reference_number', 'Reference number', false],
  ['asset_id', 'Asset ID', false],
  ['loi_number', 'L.O.I. No', false],
  ['loi_date', 'L.O.I. Date', false],
  ['note_sheet_no', 'Note Sheet No', false],
  ['note_sheet_date', 'Note Sheet date', false],
  ['bill_sent_company_memo', 'Bill Sent Co. Memo', false],
  ['bill_sent_memo_no', 'Bill Sent & Memo No', false],
  ['division_memo_no', 'Division Memo No', false],
  ['mb_no', 'M.B. No.', false],
  ['br_no', 'BR No.', false],
  ['work_location', 'Work location', false],
  ['labour_value', 'Total labour value (₹)', false],
  ['scheme_value', 'Total scheme value (₹)', false],
  ['tax_amount', 'Applicable tax (₹)', false],
  ['document_total', 'Document total (₹)', false],
]

const MONEY_KEYS = new Set(['labour_value', 'scheme_value', 'tax_amount', 'document_total'])
const DATE_KEYS = new Set(['order_date', 'po_date', 'due_date', 'completion_date', 'memo_date', 'loi_date', 'note_sheet_date'])
export const blankRow = (kind = 'material_service') => ({
  table_index: 0, row_index: 0, serial_no: '', material_code: '',
  description: '', material_description: '', hsn_sac: '', unit: '',
  quantity: '', total_quantity: '', unit_rate: '', basic_amount: '', cgst: '', sgst: '', igst: '',
  other_charges: '', total_amount: '', remarks: '', source: 'Manual',
  confidence: 'high', flags: [], catalog_id: null, catalog_name: '',
  kind, extract_job_id: null, id: null, order_material_id: null,
  name: '', category: '', supplier_name: '', reorder_level: '', unit_price: '',
  approved_quantity: '', consumption: '', asset_ids: [], net_quantity: '',
})

export function flattenFields(extracted) {
  const out = {}
  const src = extracted?.fields || {}
  FIELD_DEFS.forEach(([key]) => {
    const info = src[key]
    const val = info && typeof info === 'object' ? info.value : info
    out[key] = val == null ? '' : val
  })
  out.description = (src.description && typeof src.description === 'object'
    ? src.description.value : src.description) || ''
  return out
}

function fieldMeta(extracted, key) {
  const info = extracted?.fields?.[key]
  if (!info || typeof info !== 'object') return { confidence: 'missing', source_label: '' }
  return info
}

function confTone(c) {
  if (c === 'high') return 'success'
  if (c === 'medium') return 'warn'
  if (c === 'low') return 'danger'
  return 'neutral'
}

export function lineCalc(row) {
  const qty = row.quantity === '' || row.quantity == null ? null : Number(row.quantity)
  const rate = row.unit_rate === '' || row.unit_rate == null ? null : Number(row.unit_rate)
  const basic = row.basic_amount === '' || row.basic_amount == null ? null : Number(row.basic_amount)
  let calc = null
  if (qty != null && !Number.isNaN(qty) && rate != null && !Number.isNaN(rate)) calc = qty * rate
  else if (basic != null && !Number.isNaN(basic)) calc = basic
  const extras = ['cgst', 'sgst', 'igst', 'other_charges'].reduce((s, k) => {
    const n = row[k] === '' || row[k] == null ? 0 : Number(row[k])
    return s + (Number.isNaN(n) ? 0 : n)
  }, 0)
  const taxSeen = ['cgst', 'sgst', 'igst'].some((k) => row[k] !== '' && row[k] != null)
  if (calc != null && (taxSeen || extras)) calc += extras
  return calc == null ? null : Math.round(calc * 100) / 100
}

export const GST_RATE = 0.18
export const DEFAULT_GST_PERCENT = 18

export function parseSheetAmount(v) {
  if (v == null || v === '') return null
  const n = Number(String(v).replace(/,/g, ''))
  return Number.isNaN(n) ? null : n
}

export function applyAmountCalcs(grid, opts = {}) {
  const mapping = grid?.mapping || {}
  const idx = (field) => {
    const key = Object.keys(mapping).find((k) => mapping[k] === field)
    return key == null ? -1 : Number(key)
  }
  const qtyIdx = idx('quantity')
  const rateIdx = idx('unit_rate')
  const amtIdx = idx('total_amount')
  const approvedIdx = idx('approved_quantity')
  const consumptionIdx = idx('consumption')
  const netQtyIdx = idx('net_quantity')
  const headers = grid?.headers || []
  const rows = (grid.rows || []).map((row) => {
    const next = headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
    const qty = qtyIdx >= 0 ? parseSheetAmount(next[qtyIdx]) : null
    const rate = rateIdx >= 0 ? parseSheetAmount(next[rateIdx]) : null
    if (amtIdx >= 0 && qty != null && rate != null) next[amtIdx] = (Math.round(qty * rate * 100) / 100).toFixed(2)
    if (netQtyIdx >= 0) {
      let approved = approvedIdx >= 0 ? parseSheetAmount(next[approvedIdx]) : null
      if (approved == null) approved = opts.kind === 'material_description' ? null : qty
      const consumption = consumptionIdx >= 0 ? (parseSheetAmount(next[consumptionIdx]) ?? 0) : 0
      if (approved == null) next[netQtyIdx] = ''
      else next[netQtyIdx] = Math.round((approved - consumption) * 10000) / 10000
    }
    return next
  })
  return { ...grid, rows }
}

export function gridAmountTotal(grid) {
  const applied = applyAmountCalcs(grid)
  const mapping = applied?.mapping || {}
  const key = Object.keys(mapping).find((k) => mapping[k] === 'total_amount')
  const amtIdx = key == null ? -1 : Number(key)
  if (amtIdx < 0) return 0
  return Math.round((applied.rows || []).reduce((s, row) => s + (parseSheetAmount(row?.[amtIdx]) || 0), 0) * 100) / 100
}

export function money2(n) {
  return Math.round((Number(n) || 0) * 100) / 100
}

export function orderValueCalcs(serviceGrid, descGrid, opts = {}) {
  const labour = gridAmountTotal(serviceGrid)
  const desc = gridAmountTotal(descGrid)
  const sundry = sundryChargesFromTotal(desc, opts.sundryPercent)
  const materialCost = sundry.totalCost
  const supervisionPct = parseSundryPercent(opts.supervisionPercent)
  const cessPct = parseSundryPercent(opts.cessPercent)
  const supervisionRate = supervisionPct == null ? 0 : supervisionPct
  const cessRate = cessPct == null ? 0 : cessPct
  const supervisionAmount = money2((materialCost + labour) * supervisionRate / 100)
  const cessAmount = money2((materialCost + labour + supervisionAmount) * cessRate / 100)
  const gstPct = parseSundryPercent(opts.gstPercent ?? DEFAULT_GST_PERCENT)
  const gstRate = gstPct == null ? 0 : gstPct
  const gst = money2(labour * gstRate / 100)
  return {
    labour_value: labour,
    tax_amount: gst,
    scheme_value: money2(materialCost + labour + supervisionAmount + cessAmount + gst),
    description_total: desc,
    sundry_amount: sundry.amount,
    material_cost: materialCost,
    supervision_amount: supervisionAmount,
    cess_amount: cessAmount,
    gst_percent: gstRate,
  }
}

export function parseSundryPercent(value) {
  if (value === '' || value == null) return 0
  const n = Number(value)
  if (Number.isNaN(n) || n < 0) return null
  return n
}

export function sundryChargesFromTotal(total, percent) {
  const base = Number(total) || 0
  const pct = parseSundryPercent(percent)
  const rate = pct == null ? 0 : pct
  const amount = Math.round(base * rate) / 100
  return {
    percent: pct,
    amount: Math.round(amount * 100) / 100,
    totalCost: Math.round((base + amount) * 100) / 100,
  }
}

export function SundryChargesFooter({ totalAmount, percent, onPercentChange, readOnly = false, error, inputId = 'sundry-charges-pct' }) {
  const calcs = sundryChargesFromTotal(totalAmount, percent)
  return (
    <div className="sundry-charges">
      <div className="sundry-charges-row">
        <span>Total Amount (₹)</span>
        <strong>{inr2(totalAmount)}</strong>
      </div>
      <div className="sundry-charges-row">
        <label htmlFor={inputId}>ADD: Sundry Charges @</label>
        <span className="sundry-charges-pct">
          <input
            id={inputId}
            className={`input input-sm num${error ? ' invalid' : ''}`}
            type="number"
            min="0"
            step="0.01"
            value={percent}
            readOnly={readOnly}
            onChange={(e) => onPercentChange?.(e.target.value)}
          />
          <span>%</span>
        </span>
      </div>
      <div className="sundry-charges-row">
        <span>Sundry Charges Amount (₹)</span>
        <strong>{inr2(calcs.amount)}</strong>
      </div>
      <div className="sundry-charges-row sundry-charges-total">
        <span>Total Cost (₹)</span>
        <strong>{inr2(calcs.totalCost)}</strong>
      </div>
      {error ? <div className="field-error">{error}</div> : null}
    </div>
  )
}

const KINDS = {
  material_service: {
    title: 'Review material / service extract',
    table: 'Material / service rows',
    empty: 'No material or service table was detected',
    confirmNew: (n, count) => `Create ${n || 'a new order'} with ${count} reviewed material / service row${count === 1 ? '' : 's'}.`,
    confirmExisting: (count) => `Update the order with ${count} reviewed material / service row${count === 1 ? '' : 's'}. Matching item codes are updated, not duplicated.`,
  },
  material_description: {
    title: 'Review description of material',
    table: 'Description of material',
    empty: 'No material descriptions were detected',
    confirmNew: (n, count) => `Create ${n || 'a new order'} with ${count} description row${count === 1 ? '' : 's'}. Rows without a matching item code stay flagged for review.`,
    confirmExisting: (count) => `Attach ${count} description${count === 1 ? '' : 's'} to matching item codes on this order. Unmatched rows stay flagged and are not assigned automatically.`,
  },
}

export function mergeDescriptions(baseRows, extraRows) {
  const merged = baseRows.map((r) => ({ ...r }))
  const unmatched = []
  const byCode = {}
  merged.forEach((r, i) => {
    const code = String(r.material_code || '').trim().toUpperCase()
    if (code) (byCode[code] ||= []).push(i)
  })
  extraRows.forEach((extra) => {
    const code = String(extra.material_code || '').trim().toUpperCase()
    const detail = extra.material_description || extra.description || ''
    if (!code) {
      unmatched.push({ ...extra, flags: [...(extra.flags || []), 'unmatched_description'], confidence: 'low', material_description: extra.material_description || detail })
      return
    }
    const hits = byCode[code] || []
    if (hits.length === 1) {
      const target = merged[hits[0]]
      const extraQty = extra.quantity === '' || extra.quantity == null ? null : Number(extra.quantity)
      const targetQty = target.quantity === '' || target.quantity == null ? null : Number(target.quantity)
      if (extraQty != null && targetQty != null && Math.abs(extraQty - targetQty) > 0.009) {
        target.flags = [...(target.flags || []), 'qty_conflict']
      }
      if (detail && !target.material_description) target.material_description = detail
      else if (detail && target.material_description && !valuesEqual(target.material_description, detail)
        && !String(target.material_description).includes(detail)) {
        target.flags = [...(target.flags || []), 'description_conflict']
        target.material_description = `${target.material_description}\n${detail}`
      }
      target.flags = (target.flags || []).filter((f) => f !== 'unmatched_description')
    } else {
      unmatched.push({
        ...extra,
        flags: [...(extra.flags || []), hits.length > 1 ? 'ambiguous_code' : 'unmatched_description'],
        confidence: 'low',
        material_description: extra.material_description || detail,
      })
    }
  })
  return [...merged, ...unmatched]
}

export function assignDescriptions(baseRows, extraRows) {
  const merged = (baseRows || []).map((r) => ({ ...r }))
  const unmatched = []
  const byCode = {}
  merged.forEach((r, i) => {
    const code = String(r.material_code || '').trim().toUpperCase()
    if (code) (byCode[code] ||= []).push(i)
  })
  ;(extraRows || []).forEach((extra) => {
    const code = String(extra.material_code || '').trim().toUpperCase()
    const detail = extra.material_description || extra.description || ''
    if (!code) {
      unmatched.push({ ...extra, flags: [...(extra.flags || []), 'unmatched_description'], confidence: 'low', material_description: extra.material_description || detail })
      return
    }
    const hits = byCode[code] || []
    if (hits.length === 1) {
      const target = merged[hits[0]]
      if (detail) target.material_description = detail
      target.flags = (target.flags || []).filter((f) => f !== 'unmatched_description')
    } else {
      unmatched.push({
        ...extra,
        flags: [...(extra.flags || []), hits.length > 1 ? 'ambiguous_code' : 'unmatched_description'],
        confidence: 'low',
        material_description: extra.material_description || detail,
      })
    }
  })
  return [...merged, ...unmatched]
}

export const FILE_ACCEPT = '.pdf,.png,.jpg,.jpeg,.xlsx,.xls,application/pdf,image/png,image/jpeg,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel'
export const DOC_ACCEPT = '.pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg'
export const EXCEL_ACCEPT = '.xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel'

export const SERVICE_SHEET_HEADERS = ['HSN/SAC', 'Description', 'UoM', 'Rate', 'Qnty', 'Total Qnty', 'Amount', 'Consumption', 'Net Quantity']
export const SERVICE_SHEET_KEYS = ['hsn_sac', 'description', 'unit', 'unit_rate', 'quantity', 'total_quantity', 'total_amount', 'consumption', 'net_quantity']
export const SERVICE_ORDER_HEADERS = ['HSN/SAC', 'Description', 'UoM', 'Rate', 'Qnty', 'Amount', 'Consumption', 'Net Quantity']
export const SERVICE_ORDER_KEYS = ['hsn_sac', 'description', 'unit', 'unit_rate', 'quantity', 'total_amount', 'consumption', 'net_quantity']
export const DESC_SHEET_HEADERS = ['Material Code', 'Description', 'Unit', 'Rate', 'Quantity', 'Total Quantity', 'Amount', 'Consumption', 'Asset IDs', 'Net Quantity']
export const DESC_SHEET_KEYS = ['material_code', 'material_description', 'unit', 'unit_rate', 'quantity', 'total_quantity', 'total_amount', 'consumption', 'asset_ids', 'net_quantity']
export const DESC_REF_HEADERS = ['Req No', 'Project Id', 'Order No', 'Network No', 'PO No', 'Reservation No']
export const DESC_REF_KEYS = ['req_no', 'project_id', 'order_no', 'network_number', 'po_number', 'reservation_number']
export const DESC_ORDER_HEADERS = ['Material Code', 'Description', 'Unit', 'Rate', 'Quantity', 'Amount', ...DESC_REF_HEADERS, 'Approved Quantity', 'Issue Qty', 'PENDING TO RECEIVE', 'Consumption', 'Asset IDs', 'Returned', 'Available Return Qty', 'Status']
export const DESC_ORDER_KEYS = ['material_code', 'material_description', 'unit', 'unit_rate', 'quantity', 'total_amount', ...DESC_REF_KEYS, 'approved_quantity', 'received_quantity', 'receive_pending', 'consumption', 'asset_ids', 'returned_quantity', 'available_return_quantity', 'receipt_status']
export const RECEIPT_SHEET_HEADERS = ['SIN / Ref', 'Date', 'Material Code', 'Description', 'Unit', 'Rate', 'Issue Qty', 'Amount', 'Recorded By', 'Remarks']
export const RECEIPT_SHEET_KEYS = ['receipt_number', 'receipt_date', 'material_code', 'description', 'unit', 'unit_rate', 'quantity', 'total_amount', 'recorded_by', 'note_remarks']
export const RETURN_SHEET_HEADERS = ['Sl No', 'SRN / Ref', 'Return Date', 'Material Code', 'Description', 'Unit', 'Returned Quantity', 'Total Quantity', 'Recorded By', 'Return Note']
export const RETURN_SHEET_KEYS = ['serial_no', 'return_number', 'return_date', 'material_code', 'description', 'unit', 'quantity', 'total_quantity', 'recorded_by', 'remarks']
export const RETURN_CREATE_HEADERS = ['Material Code', 'Description', 'Unit', 'Quantity', 'Total Quantity', 'Return Note']
export const RETURN_CREATE_KEYS = ['material_code', 'material_description', 'unit', 'quantity', 'total_quantity', 'remarks']
export const STOCK_SHEET_HEADERS = ['Material Code', 'Description', 'Unit', 'Rate', 'Quantity', 'Amount', 'Remarks']
export const STOCK_SHEET_KEYS = ['material_code', 'description', 'unit', 'unit_rate', 'quantity', 'total_amount', 'remarks']
export const DESC_DETAIL_HEADERS = ['Material Code', 'Description', 'Unit', 'Rate', 'Quantity', 'Total Quantity', 'Amount', 'Approved Quantity', 'Issue Qty', 'Consumption', 'Asset IDs', 'Returned', 'Available Return Qty', 'Status']
export const DESC_DETAIL_KEYS = ['material_code', 'material_description', 'unit', 'unit_rate', 'quantity', 'total_quantity', 'total_amount', 'approved_quantity', 'received_quantity', 'consumption', 'asset_ids', 'returned_quantity', 'available_return_quantity', 'receipt_status']
const SHEET_EMPTY_ROWS = 8
const SHEET_MODES = {
  description: { headers: DESC_SHEET_HEADERS, keys: DESC_SHEET_KEYS },
  description_detail: { headers: DESC_DETAIL_HEADERS, keys: DESC_DETAIL_KEYS },
  description_order: { headers: DESC_ORDER_HEADERS, keys: DESC_ORDER_KEYS },
  service: { headers: SERVICE_SHEET_HEADERS, keys: SERVICE_SHEET_KEYS },
  service_order: { headers: SERVICE_ORDER_HEADERS, keys: SERVICE_ORDER_KEYS },
  receipt: { headers: RECEIPT_SHEET_HEADERS, keys: RECEIPT_SHEET_KEYS },
  return: { headers: RETURN_SHEET_HEADERS, keys: RETURN_SHEET_KEYS },
  return_create: { headers: RETURN_CREATE_HEADERS, keys: RETURN_CREATE_KEYS },
  stock: { headers: STOCK_SHEET_HEADERS, keys: STOCK_SHEET_KEYS },
}

const HEADER_FIELD_ALIASES = [
  ['serial_no', ['sl', 'sl.', 'sl no', 'sl. no.', 's.no', 'sr no', 'item no', 'sno']],
  ['name', ['item', 'item name', 'stock item', 'material name', 'name']],
  ['category', ['category', 'type', 'group']],
  ['supplier_name', ['supplier', 'supplier name', 'vendor', 'vendor name']],
  ['reorder_level', ['reorder level', 'reorder', 'min qty', 'minimum', 'reorder qty']],
  ['unit_price', ['unit price', 'price', 'rate (₹)', 'unit rate']],
  ['material_code', ['item code', 'item code number', 'material code', 'mat code', 'code', 'sap code', 'material no', 'gl code', 'gl', 'g.l. code', 'glcode']],
  ['description', ['material / service description', 'material/service description', 'service description', 'description of services', 'particulars', 'description']],
  ['material_description', ['description of material', 'material description', 'item description', 'specification', 'detailed description']],
  ['hsn_sac', ['hsn', 'sac', 'hsn/sac', 'hsn code', 'sac code']],
  ['unit', ['unit', 'unit name', 'uom', 'u/m', 'uom.']],
  ['total_quantity', ['total quantity', 'total qty', 'tot qty', 'tot. qty', 'total qty.', 'total qnty', 'tot qnty', 'total qnty.']],
  ['quantity', ['qty', 'quantity', 'qty.', 'qnty', 'qnty.']],
  ['unit_rate', ['unit rate', 'rate', 'rate (rs)', 'unit price', 'rate (₹)']],
  ['basic_amount', ['basic amount', 'basic', 'taxable amount', 'basic (₹)']],
  ['total_amount', ['total', 'total amount', 'amount', 'amount (rs)', 'total (₹)', 'line total']],
  ['remarks', ['remarks', 'remark', 'notes', 'note', 'return note', 'return notes']],
  ['note_remarks', ['note remarks', 'receipt remarks']],
  ['receipt_number', ['sin', 'sin / ref', 'sin ref', 'receipt number', 'receipt no', 'reference']],
  ['receipt_date', ['date', 'receipt date']],
  ['return_number', ['srn', 'srn / ref', 'srn ref', 'return number', 'return no', 'return reference']],
  ['return_date', ['return date']],
  ['recorded_by', ['recorded by', 'user', 'entered by']],
  ['req_no', ['req no', 'req. no', 'req number', 'requisition no', 'requisition number']],
  ['project_id', ['project id', 'project id and order number']],
  ['order_no', ['order no', 'order number', 'wo no', 'work order no']],
  ['network_number', ['network no', 'network number', 'network']],
  ['po_number', ['po no', 'po number', 'p.o. no', 'purchase order no']],
  ['reservation_number', ['reservation no', 'reservation number', 'reservation']],
  ['approved_quantity', ['approved quantity', 'approved qty', 'approved qnty', 'approved']],
  ['consumption', ['consumption', 'consumed', 'consumed quantity', 'consumed qty']],
  ['asset_ids', ['asset id', 'asset ids', 'asset id(s)', 'asset ids (s)', 'asset']],
  ['net_quantity', ['net quantity', 'net qty']],
  ['available_return_quantity', ['available return qty', 'available return quantity', 'available qty']],
]

function blankSheetRows(headers) {
  return Array.from({ length: SHEET_EMPTY_ROWS }, () => headers.map(() => ''))
}

function blankRowMeta(count = SHEET_EMPTY_ROWS) {
  return Array.from({ length: count }, () => ({}))
}

function rowMetaFrom(row) {
  if (!row) return {}
  const meta = {}
  ;['id', 'order_material_id', 'receipt_id', 'receipt_number', 'return_number', 'return_date', 'receipt_date',
    'remarks', 'note_remarks', 'recorded_by', 'extract_job_id', 'source', 'kind',
    'serial_no', 'total_quantity'].forEach((key) => {
    if (row[key] != null && row[key] !== '') meta[key] = row[key]
  })
  if (Array.isArray(row.asset_ids) && row.asset_ids.length) meta.asset_ids = [...row.asset_ids]
  return meta
}

export function assetIdsFromCell(value) {
  if (Array.isArray(value)) {
    return value.map((v) => String(v == null ? '' : v).trim()).filter(Boolean)
  }
  const text = String(value == null ? '' : value).trim()
  if (!text) return []
  return text.split(',').map((v) => v.trim()).filter(Boolean)
}

export function formatAssetIdsForCell(value) {
  const ids = assetIdsFromCell(value)
  return ids.join(', ')
}

export function requiredAssetCount(consumptionValue) {
  const value = Number(consumptionValue)
  if (!Number.isFinite(value) || value <= 0.0001) return 0
  if (Math.abs(value - Math.round(value)) <= 0.0001) return Math.round(value)
  return Math.ceil(value)
}

export function mergeAssetIds(existing, incoming) {
  const out = []
  const seen = new Set()
  ;[...assetIdsFromCell(existing), ...assetIdsFromCell(incoming)].forEach((id) => {
    const key = id.toLowerCase()
    if (seen.has(key)) return
    seen.add(key)
    out.push(id)
  })
  return out
}

export function assetIdsIssue(assetIds, consumptionValue, label = 'this material') {
  const ids = assetIdsFromCell(assetIds)
  const required = requiredAssetCount(consumptionValue)
  if (required === 0) {
    if (ids.length) return `Asset IDs cannot be recorded when consumption is zero for ${label}. Remove all Asset IDs before saving.`
    return ''
  }
  if (ids.length > required) {
    const excess = ids.length - required
    return `Consumption ${Number(consumptionValue)} allows only ${required} Asset ID${required === 1 ? '' : 's'} for ${label}; remove ${excess} excess Asset ID${excess === 1 ? '' : 's'} before saving`
  }
  return ''
}

function AssetIdsEditor({ ids, required, materialCode, onCommit, onInvalid }) {
  const [draft, setDraft] = useState('')
  const current = assetIdsFromCell(ids)
  const full = required > 0 && current.length >= required
  const add = () => {
    const parts = assetIdsFromCell(draft)
    if (!parts.length) return
    const duplicate = parts.find((p) => current.some((c) => c.toLowerCase() === p.toLowerCase()))
    if (duplicate) {
      onInvalid?.(`Duplicate Asset ID ${duplicate} is not allowed`)
      return
    }
    if (required <= 0) {
      onInvalid?.(`Set consumption above zero before adding Asset IDs for ${materialCode || 'this material'}`)
      return
    }
    if (current.length >= required) {
      onInvalid?.(`Consumption allows only ${required} Asset ID${required === 1 ? '' : 's'} for ${materialCode || 'this material'}; remove excess IDs first`)
      return
    }
    const allowed = parts.slice(0, required - current.length)
    onCommit(assetIdsFromCell(mergeAssetIds(current, allowed)))
    onInvalid?.('')
    setDraft('')
  }
  const remove = (value) => {
    onCommit(current.filter((c) => c.toLowerCase() !== value.toLowerCase()))
    onInvalid?.('')
  }
  if (required <= 0 && current.length === 0) {
    return <div className="asset-cell"><span className="muted small">—</span></div>
  }
  return (
    <div className="asset-cell">
      {(
        <>
          {required <= 0 && (
            <small className="asset-count asset-count-warn">Consumption is zero — remove Asset IDs</small>
          )}
          <div className="asset-chips">
            {current.map((id) => (
              <span key={id} className="chip asset-chip" title={id}>
                <span className="asset-chip-text">{id}</span>
                <button type="button" title={`Remove ${id}`} onClick={() => remove(id)}>×</button>
              </span>
            ))}
            {current.length === 0 && <span className="muted small">No Asset IDs</span>}
          </div>
          {required > 0 && (
            <>
              <div className="asset-add-row">
                <input
                  className="input input-sm asset-input"
                  value={draft}
                  placeholder={full ? 'Required count reached' : 'Scan or type Asset ID'}
                  disabled={full}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ',') {
                      e.preventDefault()
                      add()
                    }
                  }}
                  onBlur={() => { if (draft.trim()) add() }}
                />
                <button type="button" className="btn btn-ghost btn-sm" disabled={full || !draft.trim()} onClick={add}>
                  <Plus size={12} /> Add
                </button>
              </div>
              <small className={`asset-count${current.length === required ? ' ok' : ''}`}>
                {current.length} of {required} Asset ID{required === 1 ? '' : 's'} added
              </small>
            </>
          )}
        </>
      )}
    </div>
  )
}

export function emptySheet(mode) {
  const spec = SHEET_MODES[mode]
  if (spec) {
    return {
      headers: [...spec.headers],
      rows: blankSheetRows(spec.headers),
      rowMeta: blankRowMeta(),
      mapping: Object.fromEntries(spec.keys.map((k, i) => [String(i), k])),
      header_row: 1,
    }
  }
  return { headers: [], rows: [], rowMeta: [], mapping: {}, header_row: 1 }
}

export function gridFromMappedRows(rows, mode = 'service') {
  const spec = SHEET_MODES[mode] || SHEET_MODES.service
  const keys = spec.keys
  const headers = spec.headers
  const source = rows || []
  const mapped = source.map((r) => keys.map((k) => (
    k === 'asset_ids' ? formatAssetIdsForCell(r[k]) : (r[k] == null ? '' : String(r[k]))
  )))
  const rowMeta = source.map((r) => rowMetaFrom(r))
  if (!mapped.length) {
    for (let i = 0; i < SHEET_EMPTY_ROWS; i += 1) {
      mapped.push(headers.map(() => ''))
      rowMeta.push({})
    }
  }
  return {
    headers,
    rows: mapped,
    rowMeta,
    mapping: Object.fromEntries(keys.map((k, i) => [String(i), k])),
    header_row: 1,
  }
}

// Build Material / Service rows from a parsed PO result. Amounts are recomputed
// from Qty x Rate so the grid's own formulas stay authoritative.
export function poServiceRows(services) {
  return (services || []).map((s, i) => {
    const quantity = s.quantity == null || s.quantity === '' ? '' : Number(s.quantity)
    const unit_rate = s.unit_rate == null || s.unit_rate === '' ? '' : Number(s.unit_rate)
    const amount = s.total_amount != null && s.total_amount !== ''
      ? Number(s.total_amount)
      : (quantity !== '' && unit_rate !== '' ? Math.round(quantity * unit_rate * 100) / 100 : '')
    const row = {
      ...blankRow('material_service'),
      serial_no: s.serial_no || String(i + 1),
      hsn_sac: s.hsn_sac || '',
      description: s.description || '',
      unit: s.unit || '',
      quantity,
      unit_rate,
      total_amount: amount,
      source: 'PO PDF',
      confidence: 'medium',
    }
    return row
  })
}

// Build Description of Material rows from a parsed PO result.
export function poMaterialRows(materials) {
  return (materials || []).map((m, i) => ({
    ...blankRow('material_description'),
    serial_no: m.serial_no || String(i + 1),
    material_code: m.material_code || '',
    material_description: m.material_description || '',
    unit: m.unit || '',
    quantity: m.quantity == null || m.quantity === '' ? '' : Number(m.quantity),
    source: 'PO PDF',
    confidence: 'medium',
  }))
}

export function inferSheetMapping(headers) {
  const mapping = {}
  const used = new Set()
  ;(headers || []).forEach((label, idx) => {
    const key = String(label || '').toLowerCase().replace(/[^a-z0-9/&. ]+/g, ' ').replace(/\s+/g, ' ').trim()
    for (const [field, aliases] of HEADER_FIELD_ALIASES) {
      if (used.has(field)) continue
      if (aliases.some((a) => key === a || key.startsWith(`${a} `) || key.endsWith(` ${a}`))) {
        mapping[String(idx)] = field
        used.add(field)
        break
      }
    }
  })
  return mapping
}

export function gridFromJob(job, rows, mode = 'service') {
  if ((rows || []).some((r) => r && r.id)) {
    return gridFromMappedRows(rows, mode)
  }
  const src = job?.reviewed?.grid || job?.extracted?.grid
  if (src?.headers?.length) {
    const raw = {
      headers: src.headers,
      rows: (src.rows || []).map((r) => (src.headers || []).map((_, i) => (r?.[i] == null ? '' : String(r[i])))),
      rowMeta: src.rowMeta || [],
      mapping: src.mapping && Object.keys(src.mapping).length ? src.mapping : inferSheetMapping(src.headers),
      header_row: src.header_row || 1,
    }
    if (mode === 'description') {
      return gridFromMappedRows(rowsFromGrid(raw, 'material_description'), 'description')
    }
    if (mode === 'service') {
      return gridFromMappedRows(rowsFromGrid(raw, 'material_service'), 'service')
    }
    return raw
  }
  return gridFromMappedRows(rows || [], mode)
}

export function rowsFromGrid(grid, kind = 'material_service', extra = {}) {
  const headers = grid?.headers || []
  if (!headers.length) return []
  const mapping = grid?.mapping && Object.keys(grid.mapping).length ? grid.mapping : inferSheetMapping(headers)
  const source = extra.source || 'Excel'
  const metas = grid?.rowMeta || []
  return (grid.rows || []).map((cells, i) => {
    const meta = metas[i] || {}
    const row = {
      ...blankRow(kind),
      row_index: i,
      source: extra.source || meta.source || source,
      extract_job_id: extra.extract_job_id || meta.extract_job_id || null,
    }
      if (meta.id) row.id = meta.id
      if (meta.order_material_id) row.order_material_id = meta.order_material_id
      if (meta.receipt_id) row.receipt_id = meta.receipt_id
      if (meta.receipt_number) row.receipt_number = meta.receipt_number
      if (meta.receipt_date) row.receipt_date = meta.receipt_date
      if (meta.return_number) row.return_number = meta.return_number
      if (meta.return_date) row.return_date = meta.return_date
      if (meta.remarks) row.remarks = meta.remarks
      if (meta.note_remarks) row.note_remarks = meta.note_remarks
      if (meta.recorded_by) row.recorded_by = meta.recorded_by
      if (meta.serial_no) row.serial_no = meta.serial_no
      if (meta.total_quantity != null && meta.total_quantity !== '') row.total_quantity = meta.total_quantity
    headers.forEach((_, idx) => {
      const field = mapping[String(idx)] || mapping[idx]
      if (!field) return
      const val = cells?.[idx]
      row[field] = field === 'asset_ids'
        ? formatAssetIdsForCell(val)
        : (val == null ? '' : val)
    })
    if (kind === 'material_description' && !row.material_description && row.description) {
      row.material_description = row.description
    }
    return row
  }).filter((r) => String(r.material_code || '').trim() || String(r.description || '').trim() || String(r.material_description || '').trim() || String(r.name || '').trim())
}

export function numericRowsFromGrid(grid, kind = 'material_service', extra = {}) {
  const num = (v) => {
    if (v === '' || v == null) return null
    const n = Number(String(v).replace(/,/g, ''))
    return Number.isNaN(n) ? null : n
  }
  const numStrict = (v) => {
    if (v === '' || v == null) return null
    const n = Number(String(v).replace(/,/g, ''))
    return Number.isNaN(n) ? NaN : n
  }
  return rowsFromGrid(grid, kind, extra).map((r, i) => ({
    ...r,
    kind,
    row_index: i,
    quantity: num(r.quantity),
    total_quantity: num(r.total_quantity),
    unit_rate: num(r.unit_rate),
    basic_amount: num(r.basic_amount),
    cgst: num(r.cgst),
    sgst: num(r.sgst),
    igst: num(r.igst),
    other_charges: num(r.other_charges),
    total_amount: num(r.total_amount),
    reorder_level: num(r.reorder_level),
    unit_price: num(r.unit_price),
    approved_quantity: num(r.approved_quantity),
    consumption: numStrict(r.consumption),
    asset_ids: assetIdsFromCell(r.asset_ids),
    net_quantity: num(r.net_quantity),
  }))
}

export function isExcelJob(job) {
  const method = (job?.method || '').toLowerCase()
  const name = (job?.original_name || '').toLowerCase()
  const mime = (job?.mime_type || '').toLowerCase()
  return method.startsWith('excel') || /\.xlsx?$/.test(name) || mime.includes('sheet') || mime.includes('excel')
}

export async function reparseSheet(jobId, sheet) {
  return api.post(`/extract-jobs/${jobId}/sheet`, { sheet })
}

export function validateExtractFile(file, { imagesOnly = false, excelOnly = false } = {}) {
  if (!file) return 'No file selected'
  const okType = excelOnly
    ? (/sheet|excel/i.test(file.type) || /\.xlsx?$/i.test(file.name))
    : imagesOnly
      ? (/pdf|png|jpe?g/i.test(file.type) || /\.(pdf|png|jpe?g)$/i.test(file.name))
      : (/pdf|png|jpe?g|sheet|excel/i.test(file.type) || /\.(pdf|png|jpe?g|xlsx|xls)$/i.test(file.name))
  if (!okType) {
    return excelOnly
      ? 'Upload an Excel file (.xlsx or .xls)'
      : imagesOnly
        ? 'Upload a PDF or image (JPG, JPEG, PNG)'
        : 'Upload a PDF, image (JPG, JPEG, PNG), or Excel file (.xlsx, .xls)'
  }
  if (file.size > 10 * 1024 * 1024) return 'File exceeds the 10 MB limit'
  return ''
}

export async function runExtract(file, { orderId, toast, kind = 'material_service', sheet, silent = false, imagesOnly = false, excelOnly = false } = {}) {
  const problem = validateExtractFile(file, { imagesOnly, excelOnly })
  if (problem) { toast.error(problem); return null }
  const fd = new FormData()
  fd.append('file', file)
  fd.append('kind', kind)
  if (orderId) fd.append('order_id', orderId)
  if (sheet) fd.append('sheet', sheet)
  if (!silent) toast.info('Reading document...')
  return api.upload('/extract-jobs', fd)
}

export function previewExtractJob(job) {
  if (!job?.id) return
  const token = encodeURIComponent(getToken() || '')
  window.open(`/api/extract-jobs/${job.id}/file?token=${token}`, '_blank', 'noopener')
}

export function previewLocalFile(file) {
  if (!file) return
  const url = URL.createObjectURL(file)
  window.open(url, '_blank', 'noopener')
  window.setTimeout(() => URL.revokeObjectURL(url), 60000)
}

export async function startExtract(file, { orderId, navigate, toast, kind = 'material_service' }) {
  const job = await runExtract(file, { orderId, toast, kind })
  if (!job) return null
  const q = new URLSearchParams()
  if (orderId) q.set('orderId', orderId)
  q.set('kind', kind)
  navigate(`/orders/extract/${job.id}?${q.toString()}`)
  return job
}

export const EXTRACT_FORM_FIELDS = [
  ['order_number', 'Work order number'],
  ['order_date', 'Order date'],
  ['client_name', 'Client / department'],
  ['project_name', 'Project name'],
  ['work_location', 'Work location'],
  ['description', 'Work description'],
  ['labour_value', 'Labour value'],
  ['scheme_value', 'Scheme value'],
  ['contractor_name', 'Contractor'],
  ['plant', 'Plant'],
  ['store_name', 'Store'],
  ['po_number', 'PO number'],
  ['memo_number', 'Memo number'],
  ['wbs_number', 'E Office Number'],
  ['project_id', 'Project Id and Order Number'],
  ['network_number', 'Network number'],
  ['reservation_number', 'Reservation number'],
  ['req_no', 'Req No'],
  ['reference_number', 'Reference number'],
  ['asset_id', 'Asset ID'],
  ['loi_number', 'L.O.I. No'],
  ['loi_date', 'L.O.I. Date'],
  ['note_sheet_no', 'Note Sheet No'],
  ['note_sheet_date', 'Note Sheet date'],
  ['bill_sent_company_memo', 'Bill Sent Co. Memo'],
  ['bill_sent_memo_no', 'Bill Sent & Memo No'],
  ['division_memo_no', 'Division Memo No'],
  ['mb_no', 'M.B. No.'],
  ['br_no', 'BR No.'],
  ['po_date', 'PO date'],
  ['memo_date', 'Memo date'],
  ['due_date', 'Date of commencement'],
  ['completion_date', 'Date of completion'],
  ['tax_amount', 'Tax amount'],
  ['document_total', 'Document total'],
]

export function mergeExtractedFields(primary, secondary) {
  const fields = { ...(primary || {}) }
  const conflicts = []
  Object.entries(secondary || {}).forEach(([key, incoming]) => {
    if (incoming == null || String(incoming).trim() === '') return
    const existing = fields[key]
    if (existing == null || String(existing).trim() === '') {
      fields[key] = incoming
      return
    }
    if (!valuesEqual(existing, incoming)) {
      conflicts.push({ key, current: existing, extracted: incoming })
    }
  })
  return { fields, conflicts }
}

export function valuesEqual(a, b) {
  const left = a == null ? '' : String(a).trim()
  const right = b == null ? '' : String(b).trim()
  if (left === right) return true
  const n1 = Number(left)
  const n2 = Number(right)
  if (left !== '' && right !== '' && !Number.isNaN(n1) && !Number.isNaN(n2)) return Math.abs(n1 - n2) < 0.009
  return false
}

export function mapExtractRows(list) {
  return (list || []).map((m, i) => ({
    ...blankRow(), ...m, row_index: m.row_index ?? i,
    quantity: m.quantity ?? '', total_quantity: m.total_quantity ?? '',
    unit_rate: m.unit_rate ?? '',
    basic_amount: m.basic_amount ?? '', cgst: m.cgst ?? '', sgst: m.sgst ?? '',
    igst: m.igst ?? '', other_charges: m.other_charges ?? '',
    total_amount: m.total_amount ?? '', flags: m.flags || [],
  }))
}

export default function OrderExtract() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [job, setJob] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [fields, setFields] = useState({})
  const [meta, setMeta] = useState({})
  const [rows, setRows] = useState([])
  const [warnings, setWarnings] = useState([])
  const [divisions, setDivisions] = useState([])
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [previewUrl, setPreviewUrl] = useState('')
  const [fileKind, setFileKind] = useState('pdf')
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [existingRows, setExistingRows] = useState([])

  useEffect(() => {
    setLoading(true)
    Promise.all([
      api.get(`/extract-jobs/${id}`),
      api.get('/divisions').catch(() => []),
    ]).then(([j, d]) => {
      setJob(j)
      setDivisions(d)
      const extracted = j.reviewed || j.extracted || {}
      const flat = j.reviewed?.fields && !j.reviewed.fields.order_number?.value
        ? { ...flattenFields(j.extracted), ...j.reviewed.fields }
        : flattenFields(extracted.fields ? extracted : j.extracted)
      if (!(j.order_id || params.get('orderId'))) {
        flat.order_number = ''
      }
      setFields(flat)
      setMeta(j.extracted?.fields || {})
      const mats = (j.reviewed?.materials || j.extracted?.materials || []).map((m, i) => ({
        ...blankRow(), ...m, row_index: m.row_index ?? i,
        quantity: m.quantity ?? '', unit_rate: m.unit_rate ?? '',
        basic_amount: m.basic_amount ?? '', cgst: m.cgst ?? '', sgst: m.sgst ?? '',
        igst: m.igst ?? '', other_charges: m.other_charges ?? '',
        total_amount: m.total_amount ?? '',
      }))
      const orderId = j.order_id || params.get('orderId')
      const kind = j.kind || params.get('kind') || 'material_service'
      if (kind === 'material_description' && orderId) {
        api.get(`/orders/${orderId}/materials`).then((existing) => {
          const mapped = (existing || []).map((m, i) => ({ ...blankRow(), ...m, row_index: m.row_index ?? i }))
          setExistingRows(mapped)
          setRows(mergeDescriptions(mapped, mats))
        }).catch(() => setRows(mats))
      } else {
        setRows(mats)
      }
      setWarnings(j.warnings || j.extracted?.warnings || [])
      const mime = (j.mime_type || '').toLowerCase()
      const name = (j.original_name || '').toLowerCase()
      if (isExcelJob(j)) setFileKind('excel')
      else setFileKind(mime.includes('pdf') || name.endsWith('.pdf') ? 'pdf' : 'image')
    }).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!job) return
    const token = encodeURIComponent(getToken() || '')
    const url = `/api/extract-jobs/${job.id}/file?token=${token}`
    setPreviewUrl(url)
  }, [job])

  const setField = (k, v) => setFields((f) => ({ ...f, [k]: v }))
  const setRow = (idx, k, v) => setRows((list) => list.map((r, i) => (i === idx ? { ...r, [k]: v } : r)))

  const filtered = useMemo(() => {
    if (!search.trim()) return rows.map((r, i) => ({ ...r, _idx: i }))
    const t = search.toLowerCase()
    return rows.map((r, i) => ({ ...r, _idx: i })).filter((r) =>
      `${r.material_code} ${r.description} ${r.material_description} ${r.hsn_sac} ${r.unit}`.toLowerCase().includes(t))
  }, [rows, search])

  useEffect(() => { setPage(1) }, [search, pageSize])
  const paged = filtered.slice((page - 1) * pageSize, page * pageSize)

  const extraCols = useMemo(() => {
    const keys = []
    if (rows.some((r) => r.hsn_sac)) keys.push('hsn')
    if (rows.some((r) => r.cgst || r.sgst || r.igst)) keys.push('tax')
    if (rows.some((r) => r.other_charges)) keys.push('other')
    if (rows.some((r) => r.basic_amount)) keys.push('basic')
    return keys
  }, [rows])

  const totals = useMemo(() => {
    const printed = rows.reduce((s, r) => s + (Number(r.total_amount) || 0), 0)
    const calc = rows.reduce((s, r) => s + (lineCalc(r) || 0), 0)
    return { printed, calc, count: rows.length }
  }, [rows])

  const kind = job?.kind || params.get('kind') || 'material_service'
  const copy = KINDS[kind] || KINDS.material_service
  const hasOrder = !!(job?.order_id || params.get('orderId'))

  useEffect(() => {
    if (!job || hasOrder) return
    let cancelled = false
    const date = fields.order_date || todayISO()
    api.get(`/orders/next-number?order_date=${encodeURIComponent(date)}`)
      .then((d) => {
        if (cancelled) return
        setFields((f) => (f.order_number === d.order_number ? f : { ...f, order_number: d.order_number || '' }))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [job, hasOrder, fields.order_date])
  const descUnmatched = rows.filter((r) => (r.flags || []).includes('unmatched_description') || (r.flags || []).includes('ambiguous_code')).length
  const mismatch = fields.document_total !== '' && fields.document_total != null
    && Math.abs(Number(fields.document_total) - totals.calc) > 1

  const payload = () => ({
    order_id: job.order_id || (params.get('orderId') ? Number(params.get('orderId')) : null),
    create_order: !(job.order_id || params.get('orderId')),
    replace_extracted: kind !== 'material_description',
    fields: {
      ...fields,
      division_id: divisions.find((d) => d.name.toLowerCase() === String(fields.division || '').toLowerCase())?.id || null,
    },
    materials: rows.map((r, i) => ({
      ...r,
      row_index: i,
      quantity: r.quantity === '' ? null : Number(r.quantity),
      unit_rate: r.unit_rate === '' ? null : Number(r.unit_rate),
      basic_amount: r.basic_amount === '' ? null : Number(r.basic_amount),
      cgst: r.cgst === '' ? null : Number(r.cgst),
      sgst: r.sgst === '' ? null : Number(r.sgst),
      igst: r.igst === '' ? null : Number(r.igst),
      other_charges: r.other_charges === '' ? null : Number(r.other_charges),
      total_amount: r.total_amount === '' ? null : Number(r.total_amount),
    })),
  })

  const commit = async () => {
    setBusy(true)
    try {
      const res = await api.post(`/extract-jobs/${job.id}/commit`, payload())
      toast.success(`${res.order.order_number} saved with ${res.stats.total} material rows`)
      navigate(`/orders/${res.order.id}`)
    } catch (e) { toast.error(e.message) } finally { setBusy(false); setConfirmOpen(false) }
  }

  if (loading) return <Loading label="Reading work order document..." />
  if (error || !job) return <div className="alert alert-danger">{error || 'Extraction not found'}</div>

  return (
    <>
      <div className="breadcrumb">
        <Link to="/orders">Work Orders</Link><span>/</span><span>Document extraction</span>
      </div>
      <div className="page-head">
        <div>
          <h1>{copy.title}</h1>
          <p>{job.original_name} · {job.page_count} page{job.page_count === 1 ? '' : 's'} · {job.method === 'ocr' ? 'OCR' : 'Digital text'} · nothing is saved until you confirm</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={() => navigate(-1)}><ArrowLeft size={15} /> Back</button>
          <button className="btn btn-primary" onClick={() => setConfirmOpen(true)} disabled={busy}>
            {busy ? <Spinner size={15} /> : <Check size={15} />} Confirm and save
          </button>
        </div>
      </div>

      {job.status === 'failed' && (
        <div className="alert alert-danger mb-16"><AlertTriangle size={15} /> {job.error_message || 'The document could not be read.'}</div>
      )}
      {warnings.map((w) => (
        <div key={w} className="alert alert-warn mb-16"><AlertTriangle size={15} /> {w}</div>
      ))}
      {kind !== 'material_description' && mismatch && (
        <div className="alert alert-warn mb-16"><AlertTriangle size={15} />
          Printed document total {inr2(fields.document_total)} differs from calculated line totals {inr2(totals.calc)}.
        </div>
      )}

      <div className="extract-layout">
        <div className="extract-main">
          {kind !== 'material_description' && !isExcelJob(job) && (
          <Card>
            <div className="card-head">
              <h3>Order information</h3>
              <Badge tone="info">{Object.values(meta).filter((m) => m?.value).length} fields read</Badge>
            </div>
            <div className="card-body">
              <div className="form-grid cols-3">
                {FIELD_DEFS.map(([key, label, required]) => {
                  const info = fieldMeta({ fields: meta }, key)
                  const isOrderNumber = key === 'order_number'
                  const conf = isOrderNumber ? 'high' : (fields[key] ? (info.confidence || 'high') : 'missing')
                  const type = DATE_KEYS.has(key) ? 'date' : MONEY_KEYS.has(key) ? 'number' : 'text'
                  const hint = isOrderNumber
                    ? (hasOrder ? 'Assigned when the order was created' : 'Generated from the order date (Indian financial year)')
                    : (info.source_label ? `From “${info.source_label}”` : (conf === 'missing' ? 'Not found in the document' : ''))
                  return (
                    <Field key={key} label={label} required={required}
                      hint={hint}
                      className={!isOrderNumber && conf === 'missing' ? 'extract-missing' : ''}>
                      <div className="extract-field">
                        <input className={`input ${!isOrderNumber && conf === 'missing' ? 'is-missing' : conf === 'low' ? 'is-low' : ''}`}
                          type={type} min={type === 'number' ? '0' : undefined} step={type === 'number' ? '0.01' : undefined}
                          value={fields[key] ?? ''} onChange={(e) => setField(key, e.target.value)}
                          readOnly={isOrderNumber}
                          placeholder={isOrderNumber ? 'IS/26-27/001' : (conf === 'missing' ? 'Left blank — enter if known' : '')} />
                        {!isOrderNumber && <span className={`conf-dot conf-${conf}`} title={conf} />}
                      </div>
                    </Field>
                  )
                })}
                <Field label="Work / contract description" className="span-3"
                  hint={fieldMeta({ fields: meta }, 'description').source_label || ''}>
                  <textarea className="textarea" rows={3} value={fields.description || ''}
                    onChange={(e) => setField('description', e.target.value)}
                    placeholder="Scope of work as printed in the document" />
                </Field>
              </div>
            </div>
          </Card>
          )}

          <Card>
            <div className="card-head">
              <h3>{copy.table}</h3>
              <div className="page-actions">
                <Badge tone="neutral">{totals.count} rows</Badge>
                <button className="btn btn-ghost btn-sm" onClick={() => setRows((r) => [...r, blankRow()])}>
                  <Plus size={14} /> Add row
                </button>
              </div>
            </div>
            <div className="toolbar">
              <SearchBox value={search} onChange={setSearch} placeholder="Search code, description, HSN..." />
              <span className="small muted">
                {kind === 'material_description'
                  ? `${descUnmatched} unmatched · ${existingRows.length ? 'merged onto existing order rows by item code' : 'item codes used to match later'}`
                  : `Printed line totals ${inr2(totals.printed)} · Calculated ${inr2(totals.calc)}`}
              </span>
            </div>
            {rows.length === 0 ? (
              <Empty icon={Sparkles} title={copy.empty}
                message="Add rows manually, or go back and try a clearer scan of the pages that contain the table."
                action={<button className="btn btn-primary btn-sm" onClick={() => setRows([blankRow()])}><Plus size={14} /> Add row</button>} />
            ) : (
              <>
                <div className="table-wrap extract-table">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Sl.</th>
                        <th>Item code</th>
                        <th>Material / service description</th>
                        <th>Description of material</th>
                        {extraCols.includes('hsn') && <th>HSN/SAC</th>}
                        <th>Unit</th>
                        <th className="num">Qty</th>
                        <th className="num">Unit rate (₹)</th>
                        {extraCols.includes('basic') && <th className="num">Basic (₹)</th>}
                        {extraCols.includes('tax') && <th className="num">Tax (₹)</th>}
                        {extraCols.includes('other') && <th className="num">Other (₹)</th>}
                        <th className="num">Total (₹)</th>
                        <th className="num">Calculated</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {paged.map((r) => {
                        const calc = lineCalc(r)
                        const printed = r.total_amount === '' || r.total_amount == null ? null : Number(r.total_amount)
                        const off = calc != null && printed != null && Math.abs(calc - printed) > 1
                        return (
                          <tr key={r._idx} className={r.confidence === 'low' ? 'row-low' : ''}>
                            <td><input className="input input-sm" value={r.serial_no} onChange={(e) => setRow(r._idx, 'serial_no', e.target.value)} /></td>
                            <td><input className="input input-sm" value={r.material_code} onChange={(e) => setRow(r._idx, 'material_code', e.target.value)} /></td>
                            <td><textarea className="textarea input-sm" rows={2} value={r.description} onChange={(e) => setRow(r._idx, 'description', e.target.value)} /></td>
                            <td><textarea className="textarea input-sm" rows={2} value={r.material_description} onChange={(e) => setRow(r._idx, 'material_description', e.target.value)} /></td>
                            {extraCols.includes('hsn') && <td><input className="input input-sm" value={r.hsn_sac} onChange={(e) => setRow(r._idx, 'hsn_sac', e.target.value)} /></td>}
                            <td><input className="input input-sm" value={r.unit} onChange={(e) => setRow(r._idx, 'unit', e.target.value)} /></td>
                            <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.quantity} onChange={(e) => setRow(r._idx, 'quantity', e.target.value)} /></td>
                            <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.unit_rate} onChange={(e) => setRow(r._idx, 'unit_rate', e.target.value)} /></td>
                            {extraCols.includes('basic') && <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.basic_amount} onChange={(e) => setRow(r._idx, 'basic_amount', e.target.value)} /></td>}
                            {extraCols.includes('tax') && (
                              <td className="num small">{[r.cgst, r.sgst, r.igst].filter((v) => v !== '' && v != null).map((v) => inr2(v)).join(' / ') || '—'}</td>
                            )}
                            {extraCols.includes('other') && <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.other_charges} onChange={(e) => setRow(r._idx, 'other_charges', e.target.value)} /></td>}
                            <td className="num">
                              <input className={`input input-sm num ${off ? 'invalid' : ''}`} type="number" step="0.01" value={r.total_amount}
                                onChange={(e) => setRow(r._idx, 'total_amount', e.target.value)} />
                            </td>
                            <td className="num">
                              <span className={off ? 'calc-off' : 'calc-ok'}>{calc == null ? '—' : inr2(calc)}</span>
                              {r.catalog_name && <small className="muted" style={{ display: 'block' }}>Rate list: {r.catalog_name}</small>}
                              {r.flags?.length ? <small className="muted" style={{ display: 'block' }}>{r.flags.join(', ')}</small> : null}
                            </td>
                            <td>
                              <button className="icon-btn" title="Remove row" onClick={() => setRows((list) => list.filter((_, i) => i !== r._idx))}>
                                <Trash2 size={14} />
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
                <Pagination page={page} pageSize={pageSize} total={filtered.length} onPage={setPage} onPageSize={setPageSize} />
              </>
            )}
          </Card>
        </div>

        <aside className="extract-preview">
          <Card>
            <div className="card-head">
              <h3>Source document</h3>
              {fileKind === 'pdf' ? <FileText size={16} className="pdf-icon" /> : fileKind === 'excel' ? <FileText size={16} /> : <ImageIcon size={16} />}
            </div>
            <div className="card-body" style={{ padding: fileKind === 'excel' ? 16 : 0 }}>
              {previewUrl && fileKind === 'pdf' && (
                <iframe title="Work order document" className="extract-frame" src={previewUrl} />
              )}
              {previewUrl && fileKind === 'image' && (
                <img alt="Work order document" className="extract-image" src={previewUrl} />
              )}
              {fileKind === 'excel' && (
                <div className="pdf-meta">
                  <strong>{job.original_name}</strong>
                  <small>{job.extracted?.sheet ? `Worksheet ${job.extracted.sheet}` : 'Excel workbook'} · rows load into the table, not order fields</small>
                  {previewUrl && <a className="btn btn-ghost btn-sm" href={previewUrl} download={job.original_name} style={{ marginTop: 10, width: 'fit-content' }}>Download workbook</a>}
                </div>
              )}
            </div>
          </Card>
          <div className="legend">
            <span><i className="conf-dot conf-high" /> Read with confidence</span>
            <span><i className="conf-dot conf-medium" /> Needs a check</span>
            <span><i className="conf-dot conf-missing" /> Not found — left blank</span>
          </div>
        </aside>
      </div>

      <Modal open={confirmOpen} onClose={() => setConfirmOpen(false)} size="sm"
        title="Save extracted order?"
        subtitle="OCR data is not applied until you confirm. Existing assignment materials are not changed."
        footer={<>
          <button className="btn btn-ghost" onClick={() => setConfirmOpen(false)}>Keep reviewing</button>
          <button className="btn btn-primary" onClick={commit} disabled={busy}>
            {busy ? <Spinner size={15} /> : 'Confirm and save'}
          </button>
        </>}>
        <p className="confirm-text">
          {hasOrder
            ? copy.confirmExisting(rows.length)
            : copy.confirmNew(fields.order_number || 'a new order', rows.length)}
          {descUnmatched ? ` ${descUnmatched} row${descUnmatched === 1 ? '' : 's'} could not be matched by item code and will stay flagged.` : ''}
        </p>
      </Modal>
    </>
  )
}

function ExtractKindButton({ orderId, kind, label, busyKey, busy, setBusy }) {
  const navigate = useNavigate()
  const toast = useToast()
  const onFile = async (file) => {
    if (!file) return
    setBusy(busyKey)
    try {
      await startExtract(file, { orderId, navigate, toast, kind })
    } catch (e) { toast.error(e.message) } finally { setBusy('') }
  }
  const active = busy === busyKey
  return (
    <label className={`btn btn-ghost ${active ? 'is-busy' : ''}`}>
      {active ? <Spinner size={15} /> : <UploadCloud size={16} />} {active ? 'Reading document...' : label}
      <input type="file" accept={FILE_ACCEPT} hidden
        disabled={!!busy} onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = '' }} />
    </label>
  )
}

export function mergeServiceRows(baseRows, extraRows) {
  const merged = (baseRows || []).map((r) => ({ ...r }))
  const unused = []
  const byCode = {}
  merged.forEach((r, i) => {
    const code = String(r.material_code || '').trim().toUpperCase()
    if (code) (byCode[code] ||= []).push(i)
  })
  ;(extraRows || []).forEach((extra) => {
    const code = String(extra.material_code || '').trim().toUpperCase()
    const hits = code ? (byCode[code] || []) : []
    if (hits.length === 1) {
      const target = merged[hits[0]]
      const extraQty = extra.quantity === '' || extra.quantity == null ? null : Number(extra.quantity)
      const targetQty = target.quantity === '' || target.quantity == null ? null : Number(target.quantity)
      if (extraQty != null && targetQty != null && Math.abs(extraQty - targetQty) > 0.009) {
        target.flags = [...(target.flags || []), 'qty_conflict']
      }
      ;['serial_no', 'description', 'hsn_sac', 'unit', 'quantity', 'unit_rate', 'basic_amount',
        'cgst', 'sgst', 'igst', 'other_charges', 'total_amount', 'remarks'].forEach((k) => {
        if (extra[k] === '' || extra[k] == null) return
        if (k === 'description' && target.description && !valuesEqual(target.description, extra.description)) {
          target.flags = [...(target.flags || []), 'description_conflict']
          return
        }
        if ((k === 'quantity' || k === 'unit_rate' || k === 'total_amount') && target[k] !== '' && target[k] != null && !valuesEqual(target[k], extra[k])) {
          return
        }
        if (target[k] === '' || target[k] == null) target[k] = extra[k]
      })
      if (extra.catalog_id && !target.catalog_id) {
        target.catalog_id = extra.catalog_id
        target.catalog_name = extra.catalog_name || target.catalog_name
      }
    } else if (hits.length > 1) {
      unused.push({ ...extra, flags: [...(extra.flags || []), 'ambiguous_code'], confidence: 'low' })
    } else {
      unused.push(extra)
    }
  })
  return [...merged, ...unused]
}

export function flagDuplicateCodes(rows) {
  const counts = {}
  ;(rows || []).forEach((r) => {
    const code = String(r.material_code || '').trim().toUpperCase()
    if (code) counts[code] = (counts[code] || 0) + 1
  })
  return (rows || []).map((r) => {
    const code = String(r.material_code || '').trim().toUpperCase()
    const flags = [...(r.flags || [])].filter((f) => f !== 'duplicate_code')
    if (code && counts[code] > 1) flags.push('duplicate_code')
    return { ...r, flags }
  })
}

function jobHint(job) {
  if (!job) return ''
  if (isExcelJob(job)) {
    const sheets = job.extracted?.sheets || job.sheets
    const sheet = job.extracted?.sheet || job.sheet
    const extra = sheet ? ` · ${sheet}` : ''
    const count = Array.isArray(sheets) ? sheets.length : job.page_count
    return `${count || 1} sheet${count === 1 ? '' : 's'}${extra}`
  }
  if (job.page_count) {
    return `${job.page_count} page${job.page_count === 1 ? '' : 's'} · ${job.method === 'ocr' ? 'OCR' : 'Digital text'}`
  }
  return ''
}

export function DocumentSlot({
  label, hint, job, file, busy, status, error, onFile, onClear, sheets, sheet, onSheet, accept,
}) {
  const name = file?.name || job?.original_name
  const size = file?.size || job?.size_bytes
  const excel = isExcelJob(job)
  const sheetOptions = sheets || job?.extracted?.sheets || job?.sheets || []
  const statusLabel = busy
    ? 'Reading document...'
    : (status === 'ready' ? 'Ready' : status === 'failed' ? 'Unreadable' : (name ? 'Selected' : ''))
  return (
    <div className="extract-slot">
      <span className="field-label">{label}</span>
      <label className={`pdf-drop ${name ? 'has-file' : ''} ${busy ? 'is-busy' : ''} ${status === 'failed' ? 'is-failed' : ''}`}>
        {busy ? <Spinner size={18} /> : <UploadCloud size={18} />}
        <div className="pdf-meta">
          <strong>{busy ? 'Reading document...' : (name || `Upload ${label}`)}</strong>
          <small>
            {busy
              ? 'Extracting text, tables and OCR where needed'
              : [name && size ? fileSize(size) : '', statusLabel, hint || 'PDF or image · max 10 MB'].filter(Boolean).join(' · ')}
          </small>
        </div>
        <input type="file" accept={accept || FILE_ACCEPT} hidden
          disabled={!!busy} onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = '' }} />
      </label>
      {(name || job) && (
        <div className="pdf-actions">
          <button type="button" className="btn btn-ghost btn-sm" disabled={busy}
            onClick={() => (job?.id ? previewExtractJob(job) : previewLocalFile(file))}>
            Preview
          </button>
          <label className="btn btn-ghost btn-sm">
            Replace
            <input type="file" accept={accept || FILE_ACCEPT} hidden disabled={!!busy}
              onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = '' }} />
          </label>
          {onClear && (
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={onClear}>Remove</button>
          )}
        </div>
      )}
      {excel && sheetOptions.length > 1 && onSheet && (
        <select className="select" value={sheet || job?.extracted?.sheet || ''}
          onChange={(e) => onSheet(e.target.value)} disabled={!!busy}>
          {sheetOptions.map((s) => (
            <option key={s.name || s} value={s.name || s}>
              {(s.name || s)}{s.rows != null ? ` · ${s.rows} row${s.rows === 1 ? '' : 's'}` : ''}
            </option>
          ))}
        </select>
      )}
      {(error || job?.status === 'failed') && (
        <span className="field-error">{error || job.error_message || 'The document could not be read.'}</span>
      )}
      {jobHint(job) ? <span className="field-hint">{jobHint(job)}</span> : null}
    </div>
  )
}

export function NewOrderUploadModal({ open, onClose, onExtracted, orderId }) {
  const toast = useToast()
  const [serviceFile, setServiceFile] = useState(null)
  const [descFile, setDescFile] = useState(null)
  const [serviceJob, setServiceJob] = useState(null)
  const [descJob, setDescJob] = useState(null)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState('')

  useEffect(() => {
    if (!open) return
    setServiceFile(null); setDescFile(null)
    setServiceJob(null); setDescJob(null)
    setErrors({}); setBusy(false); setProgress('')
  }, [open])

  const pick = (kind, file) => {
    if (!file) return
    const problem = validateExtractFile(file, { imagesOnly: true })
    if (problem) {
      setErrors((e) => ({ ...e, [kind]: problem }))
      toast.error(problem)
      return
    }
    if (kind === 'material_service') { setServiceFile(file); setServiceJob(null) }
    else { setDescFile(file); setDescJob(null) }
    setErrors((e) => ({ ...e, [kind]: '', form: '' }))
  }

  const clearFiles = () => {
    setServiceFile(null); setDescFile(null)
    setServiceJob(null); setDescJob(null)
    setErrors({}); setProgress('')
  }

  const extractBoth = async () => {
    const next = {}
    if (!serviceFile) next.material_service = 'Upload the Material / Service document'
    if (!descFile) next.material_description = 'Upload the Description of Material document'
    if (next.material_service || next.material_description) {
      setErrors(next)
      toast.error('Both documents are required before extraction')
      return
    }
    setBusy(true); setErrors({}); setProgress('Uploading Material / Service document...')
    try {
      const service = await runExtract(serviceFile, {
        orderId, toast, kind: 'material_service', silent: true, imagesOnly: true,
      })
      if (!service) throw new Error('The Material / Service document could not be uploaded')
      if (service.status === 'failed') {
        setServiceJob(service)
        throw new Error(service.error_message || 'The Material / Service document is unreadable')
      }
      setServiceJob(service)
      setProgress('Uploading Description of Material document...')
      const desc = await runExtract(descFile, {
        orderId, toast, kind: 'material_description', silent: true, imagesOnly: true,
      })
      if (!desc) throw new Error('The Description of Material document could not be uploaded')
      if (desc.status === 'failed') {
        setDescJob(desc)
        throw new Error(desc.error_message || 'The Description of Material document is unreadable')
      }
      setDescJob(desc)
      setProgress('Mapping extracted fields and tables...')
      onExtracted({ serviceJob: service, descJob: desc })
    } catch (e) {
      setErrors((cur) => ({ ...cur, form: e.message }))
      toast.error(e.message)
    } finally {
      setBusy(false); setProgress('')
    }
  }

  return (
    <Modal open={open} onClose={busy ? () => {} : onClose} size="lg"
      title="New order"
      subtitle="Upload both source documents. Extracted values populate the order form for review and are not saved until you confirm."
      footer={<>
        <button className="btn btn-ghost" onClick={onClose} disabled={busy}>Cancel</button>
        <button className="btn btn-ghost" onClick={clearFiles} disabled={busy || (!serviceFile && !descFile)}>Clear files</button>
        <button className="btn btn-ghost" disabled={busy} onClick={() => onExtracted({ serviceJob: null, descJob: null, manual: true })}>
          Enter without documents
        </button>
        <button className="btn btn-primary" onClick={extractBoth} disabled={busy}>
          {busy ? <Spinner size={15} /> : 'Extract data'}
        </button>
      </>}>
      {errors.form && <div className="alert alert-danger mb-16"><AlertTriangle size={15} /> {errors.form}</div>}
      {busy && progress && (
        <div className="alert alert-info mb-16"><Spinner size={15} /> {progress}</div>
      )}
      <div className="extract-slot-row">
        <DocumentSlot
          label="Upload Material / Service Document"
          hint="PDF or image of material/service descriptions, codes, quantities, units and rates · max 10 MB"
          file={serviceFile} job={serviceJob} busy={busy && !serviceJob}
          status={serviceJob?.status} error={errors.material_service}
          accept={DOC_ACCEPT} onFile={(f) => pick('material_service', f)}
          onClear={() => { setServiceFile(null); setServiceJob(null); setErrors((e) => ({ ...e, material_service: '' })) }} />
        <DocumentSlot
          label="Upload Description of Material"
          hint="PDF or image of order details, contractor, plant, store and material descriptions · max 10 MB"
          file={descFile} job={descJob} busy={busy && !!serviceJob && !descJob}
          status={descJob?.status} error={errors.material_description}
          accept={DOC_ACCEPT} onFile={(f) => pick('material_description', f)}
          onClear={() => { setDescFile(null); setDescJob(null); setErrors((e) => ({ ...e, material_description: '' })) }} />
      </div>
      <p className="field-hint" style={{ marginTop: 12 }}>
        Scanned pages, photographs and digitally generated PDFs are supported. The order is created only after you review the extracted form and click Save order.
      </p>
    </Modal>
  )
}

export function ExtractTable({ title, rows, onChange, mode = 'service', emptyTitle, emptyMessage }) {
  const setRow = (idx, k, v) => onChange(rows.map((r, i) => (i === idx ? { ...r, [k]: v } : r)))
  const add = () => onChange([...rows, blankRow(mode === 'description' ? 'material_description' : 'material_service')])
  const remove = (idx) => onChange(rows.filter((_, i) => i !== idx))
  const descMode = mode === 'description'
  return (
    <div className="extract-section">
      <div className="extract-section-head">
        <h4>{title}</h4>
        <div className="page-actions">
          <Badge tone="neutral">{rows.length} row{rows.length === 1 ? '' : 's'}</Badge>
          <button type="button" className="btn btn-ghost btn-sm" onClick={add}><Plus size={14} /> Add row</button>
        </div>
      </div>
      {rows.length === 0 ? (
        <Empty icon={Sparkles} title={emptyTitle} message={emptyMessage}
          action={<button type="button" className="btn btn-ghost btn-sm" onClick={add}><Plus size={14} /> Add row</button>} />
      ) : (
        <div className="table-wrap extract-table">
          <table className="data">
            <thead>
              <tr>
                <th>Sl.</th>
                <th>Item code</th>
                {descMode ? <>
                  <th>Description of material</th>
                  <th>Unit</th>
                  <th className="num">Qty</th>
                  <th>Remarks</th>
                </> : <>
                  <th>Material / service description</th>
                  <th>HSN/SAC</th>
                  <th>Unit</th>
                  <th className="num">Qty</th>
                  <th className="num">Rate (₹)</th>
                  <th className="num">Basic (₹)</th>
                  <th className="num">Total (₹)</th>
                  <th className="num">Calculated</th>
                  <th>Remarks</th>
                </>}
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const calc = lineCalc(r)
                const printed = r.total_amount === '' || r.total_amount == null ? null : Number(r.total_amount)
                const off = calc != null && printed != null && Math.abs(calc - printed) > 1
                const flags = r.flags || []
                return (
                  <tr key={r.id || `${r.material_code}-${i}`} className={flags.length ? 'row-low' : ''}>
                    <td><input className="input input-sm" value={r.serial_no} onChange={(e) => setRow(i, 'serial_no', e.target.value)} /></td>
                    <td><input className="input input-sm" value={r.material_code} onChange={(e) => setRow(i, 'material_code', e.target.value)} /></td>
                    {descMode ? (
                      <>
                        <td><textarea className="textarea input-sm cell-wrap" rows={2} value={r.material_description}
                          onChange={(e) => setRow(i, 'material_description', e.target.value)} /></td>
                        <td><input className="input input-sm" value={r.unit} onChange={(e) => setRow(i, 'unit', e.target.value)} /></td>
                        <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.quantity} onChange={(e) => setRow(i, 'quantity', e.target.value)} /></td>
                        <td><input className="input input-sm" value={r.remarks} onChange={(e) => setRow(i, 'remarks', e.target.value)} /></td>
                      </>
                    ) : (
                      <>
                        <td><textarea className="textarea input-sm cell-wrap" rows={2} value={r.description}
                          onChange={(e) => setRow(i, 'description', e.target.value)} /></td>
                        <td><input className="input input-sm" value={r.hsn_sac} onChange={(e) => setRow(i, 'hsn_sac', e.target.value)} /></td>
                        <td><input className="input input-sm" value={r.unit} onChange={(e) => setRow(i, 'unit', e.target.value)} /></td>
                        <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.quantity} onChange={(e) => setRow(i, 'quantity', e.target.value)} /></td>
                        <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.unit_rate} onChange={(e) => setRow(i, 'unit_rate', e.target.value)} /></td>
                        <td className="num"><input className="input input-sm num" type="number" step="0.01" value={r.basic_amount} onChange={(e) => setRow(i, 'basic_amount', e.target.value)} /></td>
                        <td className="num"><input className={`input input-sm num ${off ? 'invalid' : ''}`} type="number" step="0.01" value={r.total_amount} onChange={(e) => setRow(i, 'total_amount', e.target.value)} /></td>
                        <td className="num"><span className={off ? 'calc-off' : 'calc-ok'}>{calc == null ? '—' : inr2(calc)}</span></td>
                        <td><input className="input input-sm" value={r.remarks} onChange={(e) => setRow(i, 'remarks', e.target.value)} /></td>
                      </>
                    )}
                    <td>
                      <button type="button" className="icon-btn" title="Remove row" onClick={() => remove(i)}><Trash2 size={14} /></button>
                      {flags.length ? <small className="muted" style={{ display: 'block' }}>{flags.join(', ')}</small> : null}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function colLetter(index) {
  let n = index
  let s = ''
  do {
    s = String.fromCharCode(65 + (n % 26)) + s
    n = Math.floor(n / 26) - 1
  } while (n >= 0)
  return s
}

const NUM_SHEET_HEADERS = new Set(['Rate', 'Quantity', 'Total Quantity', 'Amount', 'Qty', 'Qnty', 'Total Qnty', 'Rate (₹)', 'Basic (₹)', 'Total (₹)', 'Issue Qty', 'PENDING TO RECEIVE', 'Returned Quantity', 'Returned', 'Available', 'Reorder Level', 'Unit Price', 'Approved Quantity', 'Consumption', 'Net Quantity', 'Net'])

function parseClipboardText(text) {
  const normalized = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  if (!normalized) return []
  return normalized.replace(/\n$/, '').split('\n').map((line) => line.split('\t'))
}

function parseClipboardHtml(html) {
  if (!html || !/<table/i.test(html)) return []
  try {
    const doc = new DOMParser().parseFromString(html, 'text/html')
    const table = doc.querySelector('table')
    if (!table) return []
    return [...table.querySelectorAll('tr')].map((tr) => (
      [...tr.querySelectorAll('td,th')].map((cell) => cell.innerText.replace(/\r?\n/g, ' ').trim())
    )).filter((row) => row.some((cell) => String(cell || '').trim()))
  } catch {
    return []
  }
}

function parseClipboard(event) {
  const htmlRows = parseClipboardHtml(event.clipboardData?.getData('text/html') || '')
  if (htmlRows.length) return htmlRows
  return parseClipboardText(event.clipboardData?.getData('text/plain') || '')
}

function headerKey(value) {
  return String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, '')
}

function looksLikeHeaderRow(row, headers) {
  if (!row?.length || !headers?.length) return false
  let hits = 0
  const limit = Math.min(row.length, headers.length)
  for (let i = 0; i < limit; i += 1) {
    const cell = headerKey(row[i])
    if (cell && cell === headerKey(headers[i])) hits += 1
  }
  return hits >= Math.min(3, headers.length)
}

function pasteIntoGrid(grid, startRow, startCol, block, lockedCols = []) {
  const headers = grid?.headers || []
  if (!headers.length || !block.length) return grid
  const locked = new Set(lockedCols)
  let rows = block
  if (startRow === 0 && startCol === 0 && looksLikeHeaderRow(block[0], headers)) {
    rows = block.slice(1)
    if (!rows.length) return grid
  } else if (
    rows.length > 1
    && (rows[0] || []).length <= 1
    && headerKey(rows[0]?.[0]) === headerKey(headers[startCol])
  ) {
    rows = rows.slice(1)
    if (!rows.length) return grid
  }
  const width = headers.length
  const next = (grid.rows || []).map((row) => headers.map((_, i) => (row && row[i] != null ? row[i] : '')))
  const nextMeta = [...(grid.rowMeta || [])]
  rows.forEach((line, dr) => {
    const r = startRow + dr
    while (next.length <= r) next.push(headers.map(() => ''))
    while (nextMeta.length <= r) nextMeta.push({})
    ;(line || []).forEach((value, dc) => {
      const c = startCol + dc
      if (c < 0 || c >= width || locked.has(c)) return
      next[r][c] = value == null ? '' : String(value)
    })
  })
  return { ...grid, rows: next, rowMeta: nextMeta }
}

function cellName(r, c) {
  return `sheet-${r}-${c}`
}

function focusSheetCell(r, c) {
  const el = document.querySelector(`[data-sheet-cell="${cellName(r, c)}"]`)
  if (el) el.focus()
}

export function SheetGrid({ grid, onChange, emptyTitle, emptyMessage, readOnlyCols = [], cellErrors = {}, hideAdd = false, showSundry = false, sundryPercent = 0, onSundryPercentChange, sundryReadOnly = false, sundryError, onCellInvalid }) {
  const headers = grid?.headers || []
  const rows = grid?.rows || []
  const locked = new Set(readOnlyCols)
  if (!headers.length) {
    return <Empty icon={FileSpreadsheet} title={emptyTitle} message={emptyMessage} />
  }
  const pad = (row) => headers.map((_, i) => (row && row[i] != null ? row[i] : ''))
  const mapping = grid?.mapping && Object.keys(grid.mapping).length ? grid.mapping : inferSheetMapping(headers)
  const fieldAt = (c) => mapping[String(c)] || mapping[c] || ''
  const colOf = (field) => {
    const found = Object.keys(mapping).find((k) => mapping[k] === field)
    return found == null ? -1 : Number(found)
  }
  const consumptionCol = colOf('consumption')
  const assetCol = colOf('asset_ids')
  const pendingCol = colOf('receive_pending')
  if (pendingCol >= 0) locked.add(pendingCol)
  const patchCell = (r, c, value) => {
    onChange({
      ...grid,
      rows: rows.map((row, i) => {
        const next = pad(row)
        if (i === r) next[c] = value
        return next
      }),
    })
  }
  const setCell = (r, c, value) => {
    if (locked.has(c)) return
    patchCell(r, c, value)
  }
  const onPaste = (r, c, event) => {
    if (locked.has(c)) return
    const block = parseClipboard(event)
    if (!block.length) return
    if (block.length === 1 && (block[0] || []).length <= 1) return
    event.preventDefault()
    onChange(pasteIntoGrid(grid, r, c, block, [...locked]))
  }
  const onKey = (r, c, event) => {
    const lastCol = headers.length - 1
    const lastRow = rows.length - 1
    if (event.key === 'Tab') {
      event.preventDefault()
      if (event.shiftKey) {
        if (c > 0) focusSheetCell(r, c - 1)
        else if (r > 0) focusSheetCell(r - 1, lastCol)
      } else if (c < lastCol) {
        focusSheetCell(r, c + 1)
      } else if (r < lastRow) {
        focusSheetCell(r + 1, 0)
      } else if (!hideAdd) {
        onChange({
          ...grid,
          rows: [...rows.map(pad), headers.map(() => '')],
          rowMeta: [...(grid.rowMeta || []), {}],
        })
        setTimeout(() => focusSheetCell(r + 1, 0), 0)
      }
      return
    }
    if (event.key === 'Enter') {
      event.preventDefault()
      if (event.shiftKey) {
        if (r > 0) focusSheetCell(r - 1, c)
      } else if (r < lastRow) {
        focusSheetCell(r + 1, c)
      } else if (!hideAdd) {
        onChange({
          ...grid,
          rows: [...rows.map(pad), headers.map(() => '')],
          rowMeta: [...(grid.rowMeta || []), {}],
        })
        setTimeout(() => focusSheetCell(r + 1, c), 0)
      }
    }
  }
  const add = () => onChange({
    ...grid,
    rows: [...rows.map(pad), headers.map(() => '')],
    rowMeta: [...(grid.rowMeta || []), {}],
  })
  const remove = (idx) => onChange({
    ...grid,
    rows: rows.filter((_, i) => i !== idx),
    rowMeta: (grid.rowMeta || []).filter((_, i) => i !== idx),
  })
  return (
    <div className="sheet-grid-wrap">
      <table className="sheet-grid">
        <thead>
          <tr>
            <th className="sheet-corner" />
            {headers.map((h, i) => (
              <th key={`${h}-${i}`} title={h}>
                <span className="sheet-col-letter">{colLetter(i)}</span>
                <span className="sheet-col-label">{h}</span>
              </th>
            ))}
            <th className="sheet-actions-col" />
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>
              <th className="sheet-row-num">{r + 1}</th>
              {headers.map((h, c) => {
                const err = cellErrors[`${r}-${c}`] || cellErrors[r]
                if (fieldAt(c) === 'asset_ids') {
                  const consumptionValue = consumptionCol >= 0 ? (Number(String(row[consumptionCol] ?? '').replace(/,/g, '')) || 0) : 0
                  const required = requiredAssetCount(consumptionValue)
                  if (locked.has(c)) {
                    const shown = assetIdsFromCell(row[c])
                    return (
                      <td key={c} className={err ? 'sheet-cell-error' : undefined} title={typeof err === 'string' ? err : undefined}>
                        <div className="sheet-cell-readonly asset-cell-readonly">
                          {shown.length ? shown.map((id) => <span key={id} className="chip asset-chip">{id}</span>) : '—'}
                        </div>
                      </td>
                    )
                  }
                  return (
                    <td key={c} className={`asset-grid-cell${err ? ' sheet-cell-error' : ''}`} title={typeof err === 'string' ? err : undefined}>
                      <AssetIdsEditor
                        ids={row[c]}
                        required={required}
                        materialCode={row[colOf('material_code')] || row[colOf('material_description')] || row[colOf('description')] || ''}
                        onCommit={(ids) => patchCell(r, c, ids.join(', '))}
                        onInvalid={(msg) => onCellInvalid?.(msg)}
                      />
                    </td>
                  )
                }
                const isPending = fieldAt(c) === 'receive_pending'
                const pendingText = String(row[c] ?? '').replace(/,/g, '')
                const pendingNum = isPending && pendingText !== '' ? Number(pendingText) : NaN
                const pendingTone = isPending && !Number.isNaN(pendingNum)
                  ? (pendingNum === 0 ? 'receive-pending-zero' : (pendingNum > 0 ? 'receive-pending-positive' : 'receive-pending-negative'))
                  : ''
                return (
                <td key={c} className={err ? 'sheet-cell-error' : undefined} title={typeof err === 'string' ? err : undefined}>
                  <input
                    className={`sheet-cell${NUM_SHEET_HEADERS.has(h) ? ' sheet-num-cell' : ''}${err ? ' sheet-cell-invalid' : ''}${locked.has(c) ? ' sheet-cell-readonly' : ''}${pendingTone ? ` ${pendingTone}` : ''}`}
                    value={row[c] ?? ''}
                    readOnly={locked.has(c)}
                    data-sheet-cell={cellName(r, c)}
                    onChange={(e) => setCell(r, c, e.target.value)}
                    onPaste={(e) => onPaste(r, c, e)}
                    onKeyDown={(e) => onKey(r, c, e)}
                  />
                </td>
                )
              })}
              <td className="sheet-actions-col">
                <button type="button" className="icon-btn" title="Delete row" onClick={() => remove(r)}><Trash2 size={13} /></button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="sheet-grid-foot">
        <div className="page-actions">
          {!hideAdd && <button type="button" className="btn btn-ghost btn-sm" onClick={add}><Plus size={14} /> Add row</button>}
          <span className="muted small">{rows.length} row{rows.length === 1 ? '' : 's'} · {headers.length} column{headers.length === 1 ? '' : 's'} · paste from Excel</span>
        </div>
        {Object.values(grid?.mapping || {}).includes('total_amount') ? (
          showSundry ? (
            <SundryChargesFooter
              totalAmount={gridAmountTotal(grid)}
              percent={sundryPercent}
              onPercentChange={onSundryPercentChange}
              readOnly={sundryReadOnly}
              error={sundryError}
            />
          ) : (
            <strong className="sheet-grid-total">Total Amount (₹) {inr2(gridAmountTotal(grid))}</strong>
          )
        ) : null}
      </div>
    </div>
  )
}

export function ExcelSheetSection({
  title, description, job, grid, busy, error, onFile, onClear, onSheet, onGridChange, emptyTitle, emptyMessage, mode = 'service',
  readOnlyCols, footerNote, showSundry = false, sundryPercent = 0, onSundryPercentChange, sundryReadOnly = false, sundryError, onCellInvalid,
}) {
  const sheets = job?.extracted?.sheets || job?.sheets || []
  const currentSheet = job?.extracted?.sheet || job?.sheet || ''
  const name = job?.original_name
  return (
    <section className="order-sheet-section">
      <div className="order-sheet-head">
        <div>
          <h4>{title}</h4>
          <p>{description}</p>
        </div>
        <div className="page-actions">
          {name && <Badge tone="neutral">{name}</Badge>}
          {grid?.rows?.length ? <Badge tone="info">{grid.rows.length} row{grid.rows.length === 1 ? '' : 's'}</Badge> : null}
          <label className="btn btn-ghost btn-sm">
            {busy ? <Spinner size={14} /> : <FileSpreadsheet size={14} />}
            {name ? 'Replace Excel file' : 'Upload Excel File'}
            <input type="file" accept={EXCEL_ACCEPT} hidden disabled={!!busy}
              onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = '' }} />
          </label>
          {name && onClear && (
            <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy} onClick={onClear}>Remove</button>
          )}
        </div>
      </div>
      {busy && <div className="alert alert-info mb-16"><Spinner size={15} /> Reading spreadsheet...</div>}
      {error && <div className="alert alert-danger mb-16">{error}</div>}
      {job?.status === 'failed' && <div className="alert alert-danger mb-16">{job.error_message || 'The spreadsheet could not be read.'}</div>}
      {sheets.length > 1 && onSheet && (
        <div className="sheet-toolbar">
          <span className="field-label">Worksheet</span>
          <select className="select" value={currentSheet} onChange={(e) => onSheet(e.target.value)} disabled={!!busy}>
            {sheets.map((s) => (
              <option key={s.name || s} value={s.name || s}>
                {(s.name || s)}{s.rows != null ? ` · ${s.rows} row${s.rows === 1 ? '' : 's'}` : ''}
              </option>
            ))}
          </select>
        </div>
      )}
      {(!grid?.headers?.length && mode !== 'description' && mode !== 'service')
        ? (
          <div className="sheet-empty">
            <FileSpreadsheet size={28} />
            <strong>{emptyTitle}</strong>
            <p>{emptyMessage}</p>
            <div className="page-actions">
              <label className="btn btn-primary btn-sm">
                <FileSpreadsheet size={14} /> Upload Excel File
                <input type="file" accept={EXCEL_ACCEPT} hidden disabled={!!busy}
                  onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = '' }} />
              </label>
              {onGridChange && (
                <button type="button" className="btn btn-ghost btn-sm" disabled={!!busy}
                  onClick={() => onGridChange(gridFromMappedRows([], mode))}>
                  <Plus size={14} /> Add rows by hand
                </button>
              )}
            </div>
          </div>
        )
        : (
          <>
            <SheetGrid
              grid={grid?.headers?.length ? grid : gridFromMappedRows([], mode)}
              onChange={onGridChange}
              emptyTitle={emptyTitle}
              emptyMessage={emptyMessage}
              readOnlyCols={readOnlyCols}
              showSundry={showSundry}
              sundryPercent={sundryPercent}
              onSundryPercentChange={onSundryPercentChange}
              sundryReadOnly={sundryReadOnly}
              sundryError={sundryError}
              onCellInvalid={onCellInvalid}
            />
            {footerNote ? <div className="small muted" style={{ marginTop: 8 }}>{footerNote}</div> : null}
          </>
        )}
    </section>
  )
}

export function ExtractUploadButton({ orderId }) {
  const [busy, setBusy] = useState('')
  return (
    <div className="extract-upload-pair">
      <ExtractKindButton orderId={orderId} kind="material_service" label="Upload Material / Service"
        busyKey="material_service" busy={busy} setBusy={setBusy} />
      <ExtractKindButton orderId={orderId} kind="material_description" label="Upload Description of Material"
        busyKey="material_description" busy={busy} setBusy={setBusy} />
    </div>
  )
}
