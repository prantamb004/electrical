import { useEffect, useMemo, useState } from 'react'
import { FileSpreadsheet, Plus, Save, Search, Trash2, UploadCloud } from 'lucide-react'
import { api } from '../api'
import { useToast } from '../components/Toast'
import { Card, Badge, Loading, Empty, Tabs, Spinner } from '../components/ui'
import { fmtDateTime } from '../utils'

const EXCEL_ACCEPT = '.xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel'

function colLetter(n) {
  let s = ''
  do {
    s = String.fromCharCode(65 + (n % 26)) + s
    n = Math.floor(n / 26) - 1
  } while (n >= 0)
  return s
}

const CATALOG_KINDS = ['local', 'central']

function emptySheet(kind) {
  const central = kind === 'central'
  return {
    list_kind: kind,
    label: central ? 'Central Items' : 'Local Items',
    title: central
      ? 'WBSEDCL – Schedule Cost Data of Different Materials (Central Items)'
      : 'WBSEDCL – Schedule Cost Data of Different Materials (Local Items)',
    subtitle: central
      ? 'Central Purchase Items for Estimation Purpose Only – FY 2026-2027'
      : 'Local Purchase Items for Estimation Purpose Only – FY 2026-2027',
    headers: central
      ? ['Sl. No.', 'Material Code', 'Description of Material', 'Unit', 'Applied GST', 'Cost (₹) Incl. GST']
      : ['Sl. No.', 'Material Code', 'Material Description', 'Unit', 'Cost (₹) Incl. GST'],
    rows: [],
    item_count: 0,
    row_count: 0,
    file_name: '',
    last_import: '',
  }
}

function isSectionRow(row) {
  if (!row || !row.length) return false
  const first = String(row[0] || '').trim()
  if (!first) return false
  const rest = row.slice(1).some((cell) => String(cell || '').trim())
  return !rest
}

function countItems(rows) {
  return (rows || []).filter((row) => !isSectionRow(row) && row.some((cell) => String(cell || '').trim())).length
}

function padRow(row, width) {
  const next = Array.from({ length: width }, (_, i) => (row && row[i] != null ? row[i] : ''))
  return next
}

export default function Materials() {
  const [sheets, setSheets] = useState([emptySheet('local'), emptySheet('central')])
  const [tab, setTab] = useState('local')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [importing, setImporting] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [dirty, setDirty] = useState({ local: false, central: false })
  const [search, setSearch] = useState('')
  const toast = useToast()

  const applyPayload = (payload) => {
    const next = CATALOG_KINDS.map((kind) => {
      const found = (payload.sheets || []).find((s) => s.list_kind === kind)
      return found ? { ...emptySheet(kind), ...found, rows: found.rows || [] } : emptySheet(kind)
    })
    setSheets(next)
    setDirty({ local: false, central: false })
    return next
  }

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const payload = await api.get('/material-catalog/sheets')
      const next = applyPayload(payload)
      const missing = next.some((sheet) => !(sheet.item_count || countItems(sheet.rows)))
      if (missing) {
        await runImport({ silent: true })
        return
      }
    } catch (e) {
      setError(e.message)
      toast.error(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const current = sheets.find((s) => s.list_kind === tab) || emptySheet(tab)

  const updateSheet = (kind, patch) => {
    setSheets((prev) => prev.map((sheet) => (
      sheet.list_kind === kind ? { ...sheet, ...patch } : sheet
    )))
    setDirty((d) => ({ ...d, [kind]: true }))
  }

  const runImport = async ({ silent = false } = {}) => {
    setImporting(true)
    try {
      const result = await api.post('/material-catalog/import', {})
      const payload = await api.get('/material-catalog/sheets')
      applyPayload(payload)
      if (!silent) toast.success(result.message)
    } catch (e) {
      if (!silent) toast.error(e.message)
      else setError(e.message)
    } finally {
      setImporting(false)
    }
  }

  const uploadExcel = async (file) => {
    if (!file) return
    const okType = /sheet|excel/i.test(file.type) || /\.xlsx?$/i.test(file.name)
    if (!okType) { toast.error('Upload an Excel file (.xlsx or .xls)'); return }
    if (file.size > 10 * 1024 * 1024) { toast.error('File exceeds the 10 MB limit'); return }
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const result = await api.upload('/material-catalog/upload', fd)
      const payload = await api.get('/material-catalog/sheets')
      applyPayload(payload)
      toast.success(result.message)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setUploading(false)
    }
  }

  const saveSheet = async () => {
    setSaving(true)
    try {
      const result = await api.put(`/material-catalog/sheets/${tab}`, {
        title: current.title,
        subtitle: current.subtitle,
        headers: current.headers,
        rows: current.rows,
      })
      const payload = await api.get('/material-catalog/sheets')
      applyPayload(payload)
      toast.success(result.message)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setSaving(false)
    }
  }

  const visibleRows = useMemo(() => {
    const rows = current.rows || []
    const q = search.trim().toLowerCase()
    if (!q) return rows.map((row, index) => ({ row, index }))
    const out = []
    let lastSection = null
    rows.forEach((row, index) => {
      if (isSectionRow(row)) {
        lastSection = { row, index }
        return
      }
      const hay = row.join(' ').toLowerCase()
      if (hay.includes(q)) {
        if (lastSection) {
          out.push(lastSection)
          lastSection = null
        }
        out.push({ row, index })
      }
    })
    return out
  }, [current.rows, search])

  const itemCount = current.item_count || countItems(current.rows)
  const localCount = sheets[0]?.item_count || countItems(sheets[0]?.rows)
  const centralCount = sheets[1]?.item_count || countItems(sheets[1]?.rows)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Material rate list</h1>
          <p>WBSEDCL schedule cost data for Local Items and Central Items. Changes persist across refresh and login.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-ghost" onClick={() => runImport()} disabled={importing || uploading}>
            {importing ? <Spinner size={15} /> : <UploadCloud size={15} />} Import from Sheet
          </button>
          <label className={`btn btn-primary ${uploading ? 'disabled' : ''}`}>
            {uploading ? <Spinner size={15} /> : <FileSpreadsheet size={15} />} Upload Excel File
            <input type="file" accept={EXCEL_ACCEPT} hidden disabled={uploading}
              onChange={(e) => { uploadExcel(e.target.files?.[0]); e.target.value = '' }} />
          </label>
          <button className="btn btn-primary" onClick={saveSheet} disabled={saving || !dirty[tab]}>
            {saving ? <Spinner size={15} /> : <Save size={15} />} Save {current.label}
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger mb-16">{error}</div>}

      <Card>
        <Tabs active={tab} onChange={setTab} tabs={[
          { key: 'local', label: 'Local Items', count: localCount },
          { key: 'central', label: 'Central Items', count: centralCount },
        ]} />
        <div className="catalog-sheet-toolbar">
          <div className="search-box">
            <Search size={15} />
            <input value={search} onChange={(e) => setSearch(e.target.value)}
              placeholder={`Search ${current.label.toLowerCase()}...`} />
          </div>
          <div className="catalog-sheet-meta">
            {current.file_name && <Badge tone="neutral">{current.file_name}</Badge>}
            <Badge tone="info">{itemCount} item{itemCount === 1 ? '' : 's'}</Badge>
            {dirty[tab] && <Badge tone="warn">Unsaved</Badge>}
          </div>
        </div>

        {loading ? <Loading label="Loading materials..." /> : (
          <CatalogSheet
            sheet={current}
            visibleRows={visibleRows}
            search={search}
            onChange={(patch) => updateSheet(tab, patch)}
          />
        )}
      </Card>

      {current.last_import && (
        <p className="small muted" style={{ marginTop: 12 }}>
          Last import: {fmtDateTime(current.last_import)} · re-importing updates existing records instead of creating duplicates.
        </p>
      )}
    </>
  )
}

function CatalogSheet({ sheet, visibleRows, search, onChange }) {
  const headers = sheet.headers || []
  const rows = sheet.rows || []
  const width = headers.length

  const setCell = (index, col, value) => {
    onChange({
      rows: rows.map((row, i) => {
        const next = padRow(row, width)
        if (i === index) next[col] = value
        return next
      }),
    })
  }

  const addRow = () => onChange({ rows: [...rows.map((row) => padRow(row, width)), headers.map(() => '')] })
  const addSection = () => onChange({ rows: [...rows.map((row) => padRow(row, width)), ['NEW SECTION', ...headers.slice(1).map(() => '')]] })
  const removeRow = (index) => onChange({ rows: rows.filter((_, i) => i !== index) })

  if (!headers.length) {
    return <Empty icon={FileSpreadsheet} title="No worksheet yet" message="Import the schedule or upload an Excel file to load Local Items and Central Items." />
  }

  if (!rows.length) {
    return (
      <div className="sheet-empty">
        <FileSpreadsheet size={22} />
        <strong>No {sheet.label.toLowerCase()} yet</strong>
        <p>Import from the Google Sheet or upload an Excel workbook. Nothing is hardcoded here.</p>
        <button className="btn btn-ghost btn-sm" onClick={addRow}><Plus size={14} /> Add row</button>
      </div>
    )
  }

  return (
    <div className="catalog-sheet">
      <div className="catalog-sheet-banner">
        <input className="catalog-title-input" value={sheet.title || ''}
          onChange={(e) => onChange({ title: e.target.value })} />
        <input className="catalog-subtitle-input" value={sheet.subtitle || ''}
          onChange={(e) => onChange({ subtitle: e.target.value })} />
      </div>
      <div className="sheet-grid-wrap catalog-sheet-wrap">
        <table className="sheet-grid catalog-grid">
          <thead>
            <tr>
              <th className="sheet-corner" />
              {headers.map((h, i) => (
                <th key={`${h}-${i}`} title={h} className={i === 0 ? 'sheet-sl' : undefined}>
                  <span className="sheet-col-letter">{colLetter(i)}</span>
                  <span className="sheet-col-label">{h}</span>
                </th>
              ))}
              <th className="sheet-actions-col" />
            </tr>
          </thead>
          <tbody>
            {visibleRows.map(({ row, index }) => {
              const section = isSectionRow(row)
              const cells = padRow(row, width)
              return (
                <tr key={index} className={section ? 'sheet-section-row' : undefined}>
                  <th className="sheet-row-num">{index + 1}</th>
                  {cells.map((cell, c) => (
                    <td key={c} colSpan={section && c === 0 ? width : undefined}
                      style={section && c > 0 ? { display: 'none' } : undefined}>
                      <input
                        className={`sheet-cell${section ? ' sheet-section-cell' : ''}${c === width - 1 && !section ? ' sheet-num-cell' : ''}`}
                        value={cell}
                        onChange={(e) => setCell(index, c, e.target.value)}
                      />
                    </td>
                  ))}
                  <td className="sheet-actions-col">
                    <button type="button" className="icon-btn" title="Delete row" onClick={() => removeRow(index)}><Trash2 size={13} /></button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <div className="sheet-grid-foot">
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={addRow}><Plus size={14} /> Add row</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={addSection}><Plus size={14} /> Add section</button>
          </div>
          <span className="muted small">
            {search ? `${visibleRows.filter((r) => !isSectionRow(r.row)).length} matching · ` : ''}
            {rows.length} row{rows.length === 1 ? '' : 's'} · {headers.length} column{headers.length === 1 ? '' : 's'}
          </span>
        </div>
      </div>
    </div>
  )
}
