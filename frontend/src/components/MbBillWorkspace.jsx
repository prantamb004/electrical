import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeft, Download, FileSpreadsheet, Loader2, Printer, RotateCcw, Save } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'
import { Spinner } from './ui'

const PAGE_LABELS = ['Page 1', 'Page 2', 'Page 3', 'Page 4']

function amountInWords(value) {
  const n = Math.round((Number(value) || 0) * 100) / 100
  if (!Number.isFinite(n) || Math.abs(n) < 0.005) return 'Zero Rupees Only.'
  const ones = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten',
    'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen']
  const tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
  const chunk = (num) => {
    let x = Math.floor(num)
    if (x <= 0) return ''
    if (x < 20) return ones[x]
    if (x < 100) return `${tens[Math.floor(x / 10)]} ${ones[x % 10]}`.trim()
    const rest = chunk(x % 100)
    return rest ? `${ones[Math.floor(x / 100)]} Hundred ${rest}` : `${ones[Math.floor(x / 100)]} Hundred`
  }
  const sign = n < 0 ? 'Minus ' : ''
  const totalPaise = Math.round(Math.abs(n) * 100)
  const rupees = Math.floor(totalPaise / 100)
  const paise = totalPaise % 100
  const parts = []
  const crore = Math.floor(rupees / 10000000)
  let rem = rupees % 10000000
  const lakh = Math.floor(rem / 100000)
  rem %= 100000
  const thousand = Math.floor(rem / 1000)
  rem %= 1000
  if (crore) parts.push(`${chunk(crore)} Crore`)
  if (lakh) parts.push(`${chunk(lakh)} Lakh`)
  if (thousand) parts.push(`${chunk(thousand)} Thousand`)
  if (rem) parts.push(chunk(rem))
  const rupeeWords = parts.join(' ').replace(/\s+/g, ' ').trim() || 'Zero'
  if (paise) return `${sign}${rupeeWords} Rupees and ${chunk(paise)} Paise Only.`
  return `${sign}${rupeeWords} Rupees Only.`
}

function inr(value) {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value)
  return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function formatCellValue(value, style) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number') {
    const fmt = style?.fmt || ''
    if (fmt.includes('#,##0')) return value.toLocaleString('en-IN', { maximumFractionDigits: 2 })
    return String(value)
  }
  return String(value)
}

function formatQty(value) {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value)
  if (Math.abs(n - Math.round(n)) < 1e-9) {
    const i = Math.round(n)
    return i >= 0 && i < 10 ? String(i).padStart(2, '0') : String(i)
  }
  return n.toFixed(3)
}

function splitAmount(value) {
  if (value === null || value === undefined || value === '') return ['', '']
  const n = Number(value)
  if (!Number.isFinite(n)) return ['', '']
  const total = Math.round(n * 100)
  const sign = total < 0 ? -1 : 1
  const abs = Math.abs(total)
  const rupees = Math.floor(abs / 100) * sign
  const paise = String(abs % 100).padStart(2, '0')
  return [String(rupees), paise]
}

function borderCss(side) {
  if (!side) return ''
  const [style, rgb] = side
  const color = Array.isArray(rgb) ? `rgb(${rgb[0]},${rgb[1]},${rgb[2]})` : '#000'
  if (style === 'dotted') return `1px dotted ${color}`
  if (style === 'medium') return `2px solid ${color}`
  if (style === 'thick') return `3px solid ${color}`
  if (style === 'double') return `3px double ${color}`
  if (style === 'hair') return `1px solid ${color}`
  return `1px solid ${color}`
}

function styleToCss(style, opts = {}) {
  const s = style || {}
  const css = {
    fontFamily: `'${s.font || 'Arial'}', Arial, sans-serif`,
    fontSize: `${s.size || 10}pt`,
    fontWeight: s.bold ? 700 : 400,
    fontStyle: s.italic ? 'italic' : 'normal',
    textDecoration: s.underline ? 'underline' : 'none',
    textAlign: s.h || 'left',
    verticalAlign: s.v === 'top' ? 'top' : (s.v === 'center' ? 'middle' : 'bottom'),
    whiteSpace: s.wrap ? 'pre-wrap' : 'nowrap',
    overflowWrap: s.wrap ? 'anywhere' : 'normal',
    overflow: 'hidden',
    lineHeight: 1.12,
    padding: '0 2px',
  }
  if (s.color) css.color = `rgb(${s.color[0]},${s.color[1]},${s.color[2]})`
  if (s.fill && opts.fill !== false) css.background = `rgb(${s.fill[0]},${s.fill[1]},${s.fill[2]})`
  if (opts.borders !== false && s.border) {
    if (s.border.left) css.borderLeft = borderCss(s.border.left)
    if (s.border.right) css.borderRight = borderCss(s.border.right)
    if (s.border.top) css.borderTop = borderCss(s.border.top)
    if (s.border.bottom) css.borderBottom = borderCss(s.border.bottom)
  }
  if (opts.cue) {
    if (opts.cue.auto) {
      css.boxShadow = 'inset 0 0 0 999px rgba(13, 148, 136, 0.10)'
    } else if (opts.cue.blank) {
      css.outline = '1.5px dashed #d97706'
      css.outlineOffset = '-2px'
      css.background = 'rgba(254, 243, 199, 0.35)'
    } else if (opts.cue.edited) {
      css.outline = '1.5px solid #2563eb'
      css.outlineOffset = '-2px'
      css.boxShadow = 'inset 0 0 0 999px rgba(37, 99, 235, 0.08)'
    }
  }
  return css
}

function colPx(width) {
  return Math.max(14, Math.round((Number(width) || 8) * 7 + 5))
}

function rowPx(height) {
  return Math.max(10, Math.round(Number(height || 15) * 96 / 72))
}

function GridPage({ grid, pageIndex, editableMap, onEditCell, onFocusCell, focusedKey, paper, hideCues, pageRef }) {
  const band = grid.bands[pageIndex]
  const firstRow = band.start
  const lastRow = band.end
  const rows = grid.rows
  const cols = grid.cols

  const merges = useMemo(() => {
    const starts = {}
    const covered = new Set()
    grid.merges.forEach(([r1, c1, r2, c2]) => {
      if (r2 < firstRow || r1 > lastRow) return
      const sr = Math.max(r1, firstRow)
      const er = Math.min(r2, lastRow)
      starts[`${sr},${c1}`] = [sr, c1, er, c2]
      for (let r = r1; r <= r2; r += 1) {
        for (let c = c1; c <= c2; c += 1) {
          if (r !== sr || c !== c1) covered.add(`${r},${c}`)
        }
      }
    })
    return { starts, covered }
  }, [grid.merges, firstRow, lastRow])

  // Rows rendered on this page are visible rows within the band. Hidden rows
  // collapse to zero height and are skipped.
  const visibleRows = []
  for (let r = firstRow; r <= lastRow; r += 1) {
    visibleRows.push(r)
  }

  const colWidths = cols.map(colPx)
  const rowHeights = rows.map((row) => (row.hidden ? 0 : rowPx(row.h)))

  const images = useMemo(() => {
    const list = grid.images || []
    const colX = []
    let accX = 0
    for (let c = 0; c < cols.length; c += 1) {
      colX.push(accX)
      accX += colWidths[c]
    }
    const rowY = []
    let accY = 0
    for (let r = firstRow; r <= lastRow; r += 1) {
      rowY[r] = accY
      accY += rowHeights[r - 1] || 0
    }
    return list
      .filter((img) => img.row >= firstRow && img.row <= lastRow)
      .map((img) => {
        const colIdx = Math.max(0, img.col - 1)
        const x = (colX[colIdx] || 0) + (img.colOff || 0) / 9525
        const y = (rowY[img.row] || 0) + (img.rowOff || 0) / 9525
        const w = (img.extW || img.w * 9525) / 9525
        const h = (img.extH || img.h * 9525) / 9525
        const fmt = String(img.format || 'png').toLowerCase()
        const mime = fmt === 'jpg' ? 'jpeg' : fmt
        return {
          id: img.id,
          src: `data:image/${mime};base64,${img.data}`,
          style: { left: x, top: y, width: w, height: h },
        }
      })
  }, [grid.images, cols.length, colWidths, firstRow, lastRow, rowHeights])

  const visibleCols = cols.map((_, i) => i + 1)

  return (
    <div
      className={`mb-page ${paper === 'yellow' ? 'mb-page-yellow' : 'mb-page-white'}`}
      ref={pageRef}
      data-page={pageIndex}
    >
      <div className="mb-page-label">{PAGE_LABELS[pageIndex] || `Page ${pageIndex + 1}`}</div>
      <div className="mb-sheet-wrap" style={{ position: 'relative' }}>
        <table className="mb-sheet" style={{ borderCollapse: 'collapse', tableLayout: 'fixed' }}>
          <colgroup>
            {visibleCols.map((c) => <col key={c} style={{ width: colWidths[c - 1] }} />)}
          </colgroup>
          <tbody>
            {visibleRows.map((r) => {
              const h = rowHeights[r - 1]
              if (rows[r - 1].hidden) return null
              return (
                <tr key={r} style={{ height: h }}>
                  {visibleCols.map((c) => {
                    if (merges.covered.has(`${r},${c}`)) return null
                    const anchor = merges.starts[`${r},${c}`]
                    const rec = grid.cells[`${r},${c}`] || {}
                    let rowSpan = 1
                    let colSpan = 1
                    if (anchor) {
                      const [, , er, ec] = anchor
                      colSpan = ec - c + 1
                      rowSpan = 0
                      for (let rr = r; rr <= er; rr += 1) {
                        if (!rows[rr - 1].hidden) rowSpan += 1
                      }
                    }
                    const edit = editableMap[`${r},${c}`]
                    const isFocused = focusedKey === `${r},${c}`
                    const isEditable = edit && edit.type !== 'readonly'
                    const cue = !hideCues && edit && edit.type !== 'readonly'
                      ? { auto: edit.auto && !edit.edited, blank: edit.blank && !edit.edited, edited: edit.edited }
                      : null
                    const text = formatCellValue(rec.v, rec.s)
                    const cellStyle = styleToCss(rec.s, { cue })
                    if (rowSpan === 0) return null
                    return (
                      <td
                        key={`${r},${c}`}
                        rowSpan={rowSpan > 1 ? rowSpan : undefined}
                        colSpan={colSpan > 1 ? colSpan : undefined}
                        style={cellStyle}
                        data-cell={`${r},${c}`}
                        className={`mb-cell ${isEditable ? 'mb-cell-edit' : ''} ${isFocused ? 'mb-cell-focus' : ''}`}
                        onClick={() => isEditable && onFocusCell?.(`${r},${c}`)}
                        title={edit ? edit.title : undefined}
                      >
                        {isEditable && isFocused ? (
                          <input
                            className="mb-cell-input"
                            autoFocus
                            value={edit.inputValue}
                            onChange={(e) => onEditCell(`${r},${c}`, e.target.value, edit)}
                            onBlur={() => onFocusCell?.(null)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === 'Escape') {
                                e.preventDefault()
                                onFocusCell?.(null)
                              }
                              if (e.key === 'Tab') {
                                onFocusCell?.(null)
                              }
                            }}
                            style={{
                              fontFamily: cellStyle.fontFamily,
                              fontSize: cellStyle.fontSize,
                              fontWeight: cellStyle.fontWeight,
                              textAlign: cellStyle.textAlign,
                            }}
                          />
                        ) : (
                          <span className="mb-cell-text">{text}</span>
                        )}
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
        {images.length ? (
          <div className="mb-sheet-images" aria-hidden="true">
            {images.map((img) => (
              <img key={img.id} src={img.src} alt="" style={img.style} draggable={false} />
            ))}
          </div>
        ) : null}
      </div>
    </div>
  )
}

export default function MbBillWorkspace({ orderId, orderNumber, onClose }) {
  const toast = useToast()
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [exporting, setExporting] = useState('')
  const [error, setError] = useState('')
  const [data, setData] = useState(null)
  const [fields, setFields] = useState({})
  const [items, setItems] = useState([])
  const [gst, setGst] = useState({ cgst_percent: 9, sgst_percent: 9, igst_percent: 0 })
  const [paper, setPaper] = useState('yellow')
  const [focusedKey, setFocusedKey] = useState(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [previewOpen, setPreviewOpen] = useState(false)
  const [previewPaper, setPreviewPaper] = useState('yellow')
  const previewUrlRef = useRef('')
  const pageRefs = useRef([])

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api.get(`/orders/${orderId}/mb-bill`)
      setData(res)
      const f = {}
      ;(res.fields || []).forEach((field) => { f[field.key] = field.value || '' })
      setFields(f)
      setItems((res.items || []).map((it) => ({ ...it })))
      setGst({
        cgst_percent: res.gst?.cgst_percent ?? 9,
        sgst_percent: res.gst?.sgst_percent ?? 9,
        igst_percent: res.gst?.igst_percent ?? 0,
      })
    } catch (e) {
      setError(e.message || 'Unable to load MB Bill workspace.')
    } finally {
      setLoading(false)
    }
  }, [orderId])

  useEffect(() => { load() }, [load])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  const orderNo = data?.order?.order_number || orderNumber || `order-${orderId}`
  const grid = data?.grid
  const metaByKey = useMemo(() => {
    const map = {}
    ;(data?.fields || []).forEach((f) => { map[f.key] = f })
    return map
  }, [data])

  const editedFields = useMemo(() => {
    const set = new Set()
    ;(data?.fields || []).forEach((f) => {
      if (String(fields[f.key] ?? '') !== String(f.auto_value ?? '')) set.add(f.key)
    })
    return set
  }, [data, fields])

  const blankFields = useMemo(() => {
    const set = new Set()
    ;(data?.fields || []).forEach((f) => {
      if (!String(fields[f.key] ?? '').trim()) set.add(f.key)
    })
    return set
  }, [data, fields])

  const stats = useMemo(() => {
    const auto = (data?.fields || []).filter((f) => String(f.auto_value ?? '').trim()).length
    const requiredBlank = new Set(data?.stats?.blank_keys || [])
    let blank = 0
    requiredBlank.forEach((key) => { if (!String(fields[key] ?? '').trim()) blank += 1 })
    return { auto, blank }
  }, [data, fields])

  // Map grid cell coordinates to editable form inputs so the sheet itself is
  // editable in place. Coordinates follow the expanded grid (items inserted).
  const slotRows = useMemo(() => {
    const base = [33, 39, 42, 45, 48, 51, 54, 57]
    const out = [...base]
    const extra = Math.max(0, (items.length || 0) - base.length)
    let cursor = base[base.length - 1] + 2
    for (let i = 0; i < extra; i += 1) { out.push(cursor); cursor += 2 }
    return out
  }, [items.length])

  const rowShift = useMemo(() => (items.length > 8 ? (items.length - 8) * 2 : 0), [items.length])

  const fieldCell = useMemo(() => {
    const defaults = {
      invoice_no: [1, 1, true],
      invoice_date: [1, 10, true],
      po_number: [1, 18, true],
      vendor_code: [1, 25, true],
      division: [9, 3, true],
      sub_division: [9, 18, true],
      contractor_name: [11, 11, true],
      name_of_work: [12, 8, true],
      bill_serial: [17, 9, true],
      memo_line: [19, 10, true],
      commencement_date: [20, 14, true],
      completion_date: [21, 14, true],
      voucher_no: [10, 9, true],
      voucher_date: [10, 19, true],
      purpose_of_supply: [15, 9, true],
      remarks: [286, 1, true],
    }
    const out = { ...defaults }
    Object.entries(data?.positions || {}).forEach(([key, pos]) => {
      if (Array.isArray(pos) && pos.length === 2) out[key] = [Number(pos[0]), Number(pos[1]), true]
    })
    return out
  }, [data])

  const editableMap = useMemo(() => {
    const map = {}
    ;(data?.fields || []).forEach((f) => {
      const spec = fieldCell[f.key]
      if (!spec) return
      const [r, c] = spec
      const current = fields[f.key] ?? ''
      const autoVal = f.auto_value ?? ''
      map[`${r},${c}`] = {
        type: 'field',
        key: f.key,
        inputValue: current,
        value: current,
        edited: String(current) !== String(autoVal),
        auto: Boolean(String(autoVal).trim()),
        blank: !String(current).trim(),
        title: `${f.label} - ${f.source}${String(current) !== String(autoVal) ? ' (edited)' : ''}`,
      }
    })
    items.forEach((it, idx) => {
      const slRow = slotRows[idx]
      if (!slRow) return
      const valRow = slRow + 1
      const baseIt = data?.auto_items?.[idx] || {}
      const edited = (key) => {
        const a = baseIt[key]
        const b = it[key]
        if (key === 'quantity' || key === 'rate' || key === 'amount') {
          if ((a === null || a === undefined || a === '') && (b === null || b === undefined || b === '')) return false
          return Math.abs(Number(a || 0) - Number(b || 0)) > 1e-9
        }
        return String(a ?? '').trim() !== String(b ?? '').trim()
      }
      const put = (r, c, field, inputValue, display, title) => {
        map[`${r},${c}`] = {
          type: 'item',
          index: idx,
          field,
          inputValue: String(inputValue ?? ''),
          value: String(inputValue ?? ''),
          edited: edited(field),
          auto: String(baseIt[field] ?? '').trim() !== '',
          blank: !String(it[field] ?? '').trim(),
          title: `${title}${edited(field) ? ' (edited)' : ''}`,
        }
      }
      put(valRow, 1, 'unit', it.unit ?? '', it.unit, 'Unit')
      put(valRow, 3, 'quantity', it.quantity === null || it.quantity === undefined ? '' : it.quantity, formatQty(it.quantity), 'Quantity')
      put(valRow, 7, 'description', it.description ?? '', it.description, 'Description')
      const [rateRs] = splitAmount(it.rate)
      put(valRow, 17, 'rate', it.rate === null || it.rate === undefined ? '' : it.rate, rateRs, 'Rate (Rs.)')
      map[`${valRow},19`] = {
        type: 'readonly',
        auto: true,
        value: splitAmount(it.rate)[1],
        title: 'Rate paise (auto from rate)',
      }
      const [amtRs, amtP] = splitAmount(it.amount)
      map[`${valRow},20`] = {
        type: 'readonly',
        auto: true,
        value: amtRs,
        title: 'Amount = Qty x Rate (auto)',
      }
      map[`${valRow},22`] = { type: 'readonly', auto: true, value: amtP, title: 'Amount paise (auto)' }
      put(valRow, 26, 'remarks', it.remarks ?? '', it.remarks, 'Remarks')
    })
    const totalsRow = 60 + rowShift
    const autoCgst = Number(data?.gst?.cgst_percent ?? 0)
    const autoSgst = Number(data?.gst?.sgst_percent ?? 0)
    map[`${totalsRow + 1},7`] = {
      type: 'gst', field: 'cgst_percent', inputValue: String(gst.cgst_percent ?? ''),
      value: String(gst.cgst_percent ?? ''), edited: Math.abs(Number(gst.cgst_percent ?? 0) - (Number(data?.gst?.cgst_percent ?? 0))) > 1e-9,
      auto: true, title: `CGST % (auto-fetched ${autoCgst}%)`,
    }
    map[`${totalsRow + 2},7`] = {
      type: 'gst', field: 'sgst_percent', inputValue: String(gst.sgst_percent ?? ''),
      value: String(gst.sgst_percent ?? ''), edited: Math.abs(Number(gst.sgst_percent ?? 0) - (Number(data?.gst?.sgst_percent ?? 0))) > 1e-9,
      auto: true, title: `SGST % (auto-fetched ${autoSgst}%)`,
    }
    return map
  }, [data, fields, items, gst, fieldCell, slotRows, rowShift])

  // Rebuild the displayed cell values for fields/items so edits show in the
  // sheet even before the server round-trips.
  const liveGrid = useMemo(() => {
    if (!grid) return grid
    const g = { ...grid, cells: { ...grid.cells } }
    const setVal = (r, c, v) => {
      const key = `${r},${c}`
      const rec = g.cells[key] ? { ...g.cells[key], s: { ...g.cells[key].s } } : { s: { font: 'Arial', size: 10, bold: false } }
      if (v === null || v === undefined || v === '') delete rec.v
      else rec.v = v
      g.cells[key] = rec
    }
    Object.entries(fieldCell).forEach(([key, [r, c]]) => {
      const raw = fields[key] ?? ''
      if (key === 'invoice_no' && raw && !/^Invoice/i.test(raw)) setVal(r, c, `Invoice No: ${raw}`)
      else setVal(r, c, raw)
    })
    items.forEach((it, idx) => {
      const slRow = slotRows[idx]
      if (!slRow) return
      const valRow = slRow + 1
      setVal(valRow, 1, it.unit ?? '')
      setVal(valRow, 3, it.quantity === null || it.quantity === undefined || it.quantity === '' ? '' : formatQty(it.quantity))
      setVal(valRow, 7, it.description ?? '')
      const [rateRs, rateP] = splitAmount(it.rate)
      setVal(valRow, 17, rateRs)
      setVal(valRow, 19, rateP)
      const amt = (Number(it.quantity) || 0) * (Number(it.rate) || 0)
      const [amtRs, amtP] = splitAmount(amt)
      setVal(valRow, 20, amtRs)
      setVal(valRow, 22, amtP)
      setVal(valRow, 26, it.remarks ?? '')
    })
    const totalsRow = 60 + rowShift
    const workTotal = items.reduce((sum, it) => sum + (Number(it.quantity) || 0) * (Number(it.rate) || 0), 0)
    const cgstAmt = workTotal * (Number(gst.cgst_percent) || 0) / 100
    const sgstAmt = workTotal * (Number(gst.sgst_percent) || 0) / 100
    const billTotal = workTotal + cgstAmt + sgstAmt
    setVal(totalsRow + 1, 7, `     Add:- CGST @ ${Number(gst.cgst_percent) || 0}% -`)
    setVal(totalsRow + 2, 7, `       SGST @ ${Number(gst.sgst_percent) || 0}% -`)
    const [wRs, wP] = splitAmount(workTotal)
    setVal(totalsRow, 20, wRs); setVal(totalsRow, 22, wP)
    const [cRs, cP] = splitAmount(cgstAmt)
    setVal(totalsRow + 1, 20, cRs); setVal(totalsRow + 1, 22, cP)
    const [sRs, sP] = splitAmount(sgstAmt)
    setVal(totalsRow + 2, 20, sRs); setVal(totalsRow + 2, 22, sP)
    const [bRs, bP] = splitAmount(billTotal)
    setVal(totalsRow + 3, 20, bRs); setVal(totalsRow + 3, 22, bP)
    setVal(totalsRow + 4, 7, amountInWords(billTotal))
    return g
  }, [grid, fields, items, gst, fieldCell, slotRows, rowShift])

  const totals = useMemo(() => {
    const work = items.reduce((sum, it) => sum + (Number(it.quantity) || 0) * (Number(it.rate) || 0), 0)
    const cgst = work * (Number(gst.cgst_percent) || 0) / 100
    const sgst = work * (Number(gst.sgst_percent) || 0) / 100
    const igst = work * (Number(gst.igst_percent) || 0) / 100
    return {
      work_total: Math.round(work * 100) / 100,
      cgst_amount: Math.round(cgst * 100) / 100,
      sgst_amount: Math.round(sgst * 100) / 100,
      igst_amount: Math.round(igst * 100) / 100,
      bill_total: Math.round((work + cgst + sgst + igst) * 100) / 100,
    }
  }, [items, gst])

  const handleCellEdit = (key, raw, edit) => {
    if (edit.type === 'field') {
      setFields((prev) => ({ ...prev, [edit.key]: raw }))
    } else if (edit.type === 'item') {
      setItems((prev) => {
        const next = prev.map((it) => ({ ...it }))
        const row = next[edit.index]
        if (!row) return prev
        if (edit.field === 'quantity' || edit.field === 'rate') {
          const cleaned = raw === '' ? null : Number(raw)
          row[edit.field] = cleaned === null || Number.isNaN(cleaned) ? null : cleaned
          const q = Number(row.quantity)
          const r = Number(row.rate)
          row.amount = row.quantity !== null && row.rate !== null && Number.isFinite(q) && Number.isFinite(r)
            ? Math.round(q * r * 100) / 100
            : null
        } else if (edit.field === 'description' || edit.field === 'unit' || edit.field === 'remarks') {
          row[edit.field] = raw
        }
        return next
      })
    } else if (edit.type === 'gst') {
      const val = raw === '' ? 0 : Number(raw)
      setGst((prev) => ({ ...prev, [edit.field]: Number.isNaN(val) ? 0 : val }))
    }
  }

  const payloadBody = useCallback((extra = {}) => ({
    fields: { ...fields },
    items: items.map((it) => ({ ...it })),
    cgst_percent: gst.cgst_percent,
    sgst_percent: gst.sgst_percent,
    igst_percent: gst.igst_percent,
    ...extra,
  }), [fields, items, gst])

  const save = async (extra = {}) => {
    setSaving(true)
    try {
      const res = await api.put(`/orders/${orderId}/mb-bill`, payloadBody(extra))
      setData(res)
      toast.success('MB Bill saved')
      return res
    } catch (e) {
      toast.error(e.message || 'Save failed')
      return null
    } finally {
      setSaving(false)
    }
  }

  const downloadFile = async (url, fallbackName) => {
    const res = await api.blob(url)
    const blob = await res.blob()
    const urlObj = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = urlObj
    a.download = fallbackName
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(urlObj), 4000)
  }

  const exportExcel = async () => {
    setExporting('xlsx')
    try {
      const saved = await save()
      if (!saved) return
      const safe = String(orderNo).replace(/[^\w.-]+/g, '-')
      await downloadFile(`/orders/${orderId}/mb-bill/download?format=xlsx`, `MB_Bill_${safe}.xlsx`)
      toast.success('Excel downloaded')
    } catch (e) {
      toast.error(e.message || 'Excel export failed')
    } finally {
      setExporting('')
    }
  }

  const previewPdf = async (tone = paper) => {
    setExporting('preview')
    try {
      const saved = await save()
      if (!saved) return
      const res = await api.blob(`/orders/${orderId}/mb-bill/download?format=pdf&paper=${tone}`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = url
      setPreviewUrl(url)
      setPreviewPaper(tone)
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
      await downloadFile(`/orders/${orderId}/mb-bill/download?format=pdf&paper=${paper}`, `MB_Bill_${safe}.pdf`)
      toast.success('PDF downloaded')
    } catch (e) {
      toast.error(e.message || 'PDF download failed')
    } finally {
      setExporting('')
    }
  }

  const resetAll = async () => {
    setSaving(true)
    try {
      const res = await api.del(`/orders/${orderId}/mb-bill`)
      setData(res)
      const f = {}
      ;(res.fields || []).forEach((field) => { f[field.key] = field.value || '' })
      setFields(f)
      setItems((res.items || []).map((it) => ({ ...it })))
      setGst({
        cgst_percent: res.gst?.cgst_percent ?? 9,
        sgst_percent: res.gst?.sgst_percent ?? 9,
        igst_percent: res.gst?.igst_percent ?? 0,
      })
      setFocusedKey(null)
      toast.success('Reset to auto-fetched values')
    } catch (e) {
      toast.error(e.message || 'Reset failed')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="mb-ws mb-ws-loading">
        <Spinner size={26} />
        <span>Loading MB Bill Excel…</span>
      </div>
    )
  }

  if (error || !liveGrid) {
    return (
      <div className="mb-ws mb-ws-loading">
        <p>{error || 'MB Bill workspace unavailable.'}</p>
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
          Auto-fetched {stats.auto} fields · {stats.blank} blank to review
        </span>
        {data?.saved ? <span className="mb-ws-pill mb-ws-pill-saved">Saved review</span> : null}
        <div className="mb-ws-toolbar-right">
          <button className="mb-tool-btn" onClick={resetAll} disabled={saving}>
            <RotateCcw size={15} /> Reset to auto-fetched
          </button>
          <button className="mb-tool-btn" onClick={() => save()} disabled={saving}>
            {saving ? <Loader2 className="spin" size={15} /> : <Save size={15} />} Save Changes
          </button>
          <button className="mb-tool-btn" onClick={exportExcel} disabled={!!exporting}>
            {exporting === 'xlsx' ? <Loader2 className="spin" size={15} /> : <FileSpreadsheet size={15} />} Download Excel (.xlsx)
          </button>
          <button className="mb-tool-btn" onClick={() => previewPdf(paper)} disabled={!!exporting}>
            {exporting === 'preview' ? <Loader2 className="spin" size={15} /> : <Printer size={15} />} Preview PDF
          </button>
          <button className="mb-tool-btn mb-tool-primary" onClick={downloadPdf} disabled={!!exporting}>
            {exporting === 'pdf' ? <Loader2 className="spin" size={15} /> : <Download size={15} />} Download PDF
          </button>
        </div>
      </div>

      <div className="mb-ws-subbar">
        <div className="mb-paper-toggle" role="group" aria-label="Paper tint">
          <button
            className={`mb-paper-btn ${paper === 'yellow' ? 'active' : ''}`}
            onClick={() => setPaper('yellow')}
          >Yellow Form Paper</button>
          <button
            className={`mb-paper-btn ${paper === 'white' ? 'active' : ''}`}
            onClick={() => setPaper('white')}
          >White Print</button>
        </div>
        <div className="mb-totals-strip">
          <span>Work <strong>{inr(totals.work_total)}</strong></span>
          <span>CGST {gst.cgst_percent}% <strong>{inr(totals.cgst_amount)}</strong></span>
          <span>SGST {gst.sgst_percent}% <strong>{inr(totals.sgst_amount)}</strong></span>
          <span>Total <strong>{inr(totals.bill_total)}</strong></span>
        </div>
        <div className="mb-legend">
          <span className="mb-legend-auto">Auto-fetched</span>
          <span className="mb-legend-blank">Blank to review</span>
          <span className="mb-legend-edit">Edited</span>
          {focusedKey && editableMap[focusedKey]?.edited ? (
            <button
              className="mb-reset-cell"
              onClick={() => {
                const edit = editableMap[focusedKey]
                if (edit.type === 'field') {
                  const autoVal = data?.fields?.find((f) => f.key === edit.key)?.auto_value ?? ''
                  setFields((prev) => ({ ...prev, [edit.key]: autoVal }))
                } else if (edit.type === 'gst') {
                  const autoVal = Number(data?.gst?.[edit.field] ?? 0) || 0
                  setGst((prev) => ({ ...prev, [edit.field]: autoVal }))
                } else if (edit.type === 'item') {
                  const baseIt = data?.auto_items?.[edit.index] || {}
                  setItems((prev) => prev.map((it, i) => {
                    if (i !== edit.index) return it
                    const next = { ...it, [edit.field]: baseIt[edit.field] ?? (edit.field === 'quantity' || edit.field === 'rate' || edit.field === 'amount' ? null : '') }
                    if (edit.field === 'quantity' || edit.field === 'rate') {
                      const q = Number(next.quantity)
                      const r = Number(next.rate)
                      next.amount = next.quantity !== null && next.rate !== null && Number.isFinite(q) && Number.isFinite(r)
                        ? Math.round(q * r * 100) / 100 : null
                    }
                    return next
                  }))
                }
                setFocusedKey(null)
              }}
            >
              Reset this cell to auto-fetched
            </button>
          ) : null}
        </div>
      </div>

      <div className="mb-ws-scroll">
        {[0, 1, 2, 3].map((pageIndex) => (
          <div key={pageIndex} className="mb-page-shell">
            <GridPage
              grid={liveGrid}
              pageIndex={pageIndex}
              editableMap={editableMap}
              onEditCell={handleCellEdit}
              onFocusCell={(k) => {
                if (k) {
                  const edit = editableMap[k]
                  if (edit && (edit.type === 'field' || edit.type === 'item' || edit.type === 'gst')) {
                    setFocusedKey(k)
                    return
                  }
                }
                setFocusedKey(null)
              }}
              focusedKey={focusedKey}
              paper={paper}
              pageRef={(el) => { pageRefs.current[pageIndex] = el }}
            />
          </div>
        ))}
      </div>

      {previewOpen && previewUrl ? (
        <div className="mb-preview-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) setPreviewOpen(false) }}>
          <div className="mb-preview-modal">
            <div className="mb-preview-head">
              <div>
                <h3>MB Bill preview</h3>
                <p>{orderNo} · {previewPaper === 'yellow' ? 'Yellow Form Paper' : 'White Print'}</p>
              </div>
              <div className="mb-preview-actions">
                <div className="mb-paper-toggle" role="group" aria-label="Preview paper tint">
                  <button
                    className={`mb-paper-btn ${previewPaper === 'yellow' ? 'active' : ''}`}
                    onClick={async () => {
                      setPreviewPaper('yellow')
                      try {
                        const res = await api.blob(`/orders/${orderId}/mb-bill/download?format=pdf&paper=yellow`)
                        const blob = await res.blob()
                        const url = URL.createObjectURL(blob)
                        if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
                        previewUrlRef.current = url
                        setPreviewUrl(url)
                      } catch (e) { toast.error(e.message) }
                    }}
                  >Yellow</button>
                  <button
                    className={`mb-paper-btn ${previewPaper === 'white' ? 'active' : ''}`}
                    onClick={async () => {
                      setPreviewPaper('white')
                      try {
                        const res = await api.blob(`/orders/${orderId}/mb-bill/download?format=pdf&paper=white`)
                        const blob = await res.blob()
                        const url = URL.createObjectURL(blob)
                        if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
                        previewUrlRef.current = url
                        setPreviewUrl(url)
                      } catch (e) { toast.error(e.message) }
                    }}
                  >White</button>
                </div>
                <button className="btn btn-ghost" onClick={() => setPreviewOpen(false)}>Close</button>
              </div>
            </div>
            <iframe className="mb-preview-frame" title="MB Bill PDF preview" src={previewUrl} />
          </div>
        </div>
      ) : null}
    </div>
  )
}
