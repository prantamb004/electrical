import { useEffect, useMemo, useRef, useState } from 'react'
import { FileSpreadsheet, FileText, Image as ImageIcon, Plus, Trash2, UploadCloud } from 'lucide-react'
import { Modal, Field, Spinner } from './ui'
import { api, downloadAttachment, openAttachmentPreview } from '../api'
import { inr, todayISO, addDays, initials, orgPayload, rateLabel, fileSize } from '../utils'
import { consolidateLots, findLot, lotValue, matchingLots, remainingOnLot, sourceDisplayName } from '../inventory'
import OrgSiteFields from './OrgSiteFields'

const FILE_EXTS = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf', 'xlsx', 'xls']
const FILE_ACCEPT = '.png,.jpg,.jpeg,.gif,.webp,.pdf,.xlsx,.xls'

function blankMaterial() {
  return {
    key: `${Date.now()}-${Math.random().toString(16).slice(2)}`, id: null, catalog_id: '', material_code: '', name: '',
    unit: 'NOS', qty_required: '', estimated_unit_price: '', category: 'Electrical',
    source_type: '', source_id: '', stock_item_id: '',
  }
}

function LabourPicker({ labourers, value, onChange }) {
  const [q, setQ] = useState('')

  const filtered = labourers.filter((l) =>
    !q || `${l.full_name} ${l.labour_code} ${l.category}`.toLowerCase().includes(q.toLowerCase()))

  const toggle = (id) => {
    onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id])
  }

  const allVisibleSelected = filtered.length > 0 && filtered.every((l) => value.includes(l.id))
  const toggleVisible = () => {
    if (allVisibleSelected) {
      const hide = new Set(filtered.map((l) => l.id))
      onChange(value.filter((id) => !hide.has(id)))
    } else {
      const next = new Set(value)
      filtered.forEach((l) => next.add(l.id))
      onChange([...next])
    }
  }

  return (
    <div className="labour-picker">
      <div className="labour-picker-toolbar">
        <input className="input" placeholder="Search available labourers..."
          value={q} onChange={(e) => setQ(e.target.value)} />
        {filtered.length > 0 && (
          <label className="labour-check-all">
            <input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible} />
            {allVisibleSelected ? 'Clear visible' : 'Select visible'}
          </label>
        )}
      </div>
      <div className="labour-check-list">
        {labourers.length === 0 && <div className="chip-empty">No active labourers. Add labourers first.</div>}
        {labourers.length > 0 && filtered.length === 0 && <div className="chip-empty">No labourers match this search</div>}
        {filtered.map((l) => {
          const checked = value.includes(l.id)
          return (
            <label key={l.id} className={`labour-check-row ${checked ? 'selected' : ''}`}>
              <input type="checkbox" checked={checked} onChange={() => toggle(l.id)} />
              <span className="mini-avatar" style={{ width: 28, height: 28, flexBasis: 28, fontSize: 10 }}>{initials(l.full_name)}</span>
              <span className="labour-check-meta">
                <strong>{l.full_name}</strong>
                <small>{l.labour_code} · {l.category} · {rateLabel(l)}</small>
              </span>
            </label>
          )
        })}
      </div>
    </div>
  )
}

function MaterialSuggest({ groups, row, onPick, field }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const q = field === 'code' ? row.material_code : row.name
  const filtered = useMemo(() => {
    const term = (q || '').trim().toLowerCase()
    if (term.length < 1) return groups.slice(0, 8)
    return groups.filter((g) => {
      const hay = `${g.material_code} ${g.name} ${g.unit}`.toLowerCase()
      return hay.includes(term)
    }).slice(0, 8)
  }, [groups, q])

  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  return (
    <div className="catalog-suggest" ref={ref}>
      <input className="input input-sm" value={field === 'code' ? row.material_code : row.name}
        placeholder={field === 'code' ? 'Code' : 'Material description'}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          onPick({ ...row, [field === 'code' ? 'material_code' : 'name']: e.target.value, __typed: field })
          setOpen(true)
        }} />
      {open && filtered.length > 0 && (
        <div className="chip-options catalog-options">
          {filtered.map((g) => (
            <div key={g.key} className="chip-option" onMouseDown={(e) => { e.preventDefault(); onPick(g); setOpen(false) }}>
              <span>
                {g.name || 'Untitled material'}
                <small>{g.material_code || 'No code'} · {g.unit || ''} · Available {g.total_available}</small>
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AssignmentForm({ open, onClose, initial, orders, divisions, labourers, onSaved }) {
  const blank = {
    work_date: todayISO(), order_id: '', division_id: '', supply_id: '', substation_id: '', project_description: '',
    site_location: '', instructions: '', labourer_ids: [], labour_days: {}, labour_qty: {}, labour_unit: {}, labour_rate: {}, labour_remarks: {},
    estimated_labour_cost: '', estimated_material_cost: '', other_estimated_expenses: '', actual_labour_cost: '',
    start_date: todayISO(), expected_completion: addDays(todayISO(), 3),
    status: 'Not Started', remarks: '',
  }
  const [form, setForm] = useState(blank)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [serverError, setServerError] = useState('')
  const [materials, setMaterials] = useState([blankMaterial()])
  const [lots, setLots] = useState([])
  const [meta, setMeta] = useState(null)
  const [attachments, setAttachments] = useState([])
  const [pendingFiles, setPendingFiles] = useState([])
  const [fileCategory, setFileCategory] = useState('Other')
  const [dragging, setDragging] = useState(false)
  const [ready, setReady] = useState(false)
  const [materialsLoaded, setMaterialsLoaded] = useState(false)
  const fileRef = useRef(null)
  const pendingUrls = useRef([])

  useEffect(() => {
    if (!open) return
    setErrors({})
    setServerError('')
    setPendingFiles([])
    const lotQuery = initial?.id ? `/inventory-lots?exclude_assignment_id=${initial.id}` : '/inventory-lots'
    api.get(lotQuery).then(setLots).catch(() => setLots([]))
    api.get('/meta').then((m) => {
      setMeta(m)
      setFileCategory((m.attachment_categories || ['Other'])[0] || 'Other')
    }).catch(() => {})

    const applyRecord = (rec) => {
      const days = {}
      const qty = {}
      const unit = {}
      const rate = {}
      const remarks = {}
      const alloc = rec.labour_allocations || []
      if (alloc.length) {
        alloc.forEach((row) => {
          days[row.labourer_id] = row.days ?? 1
          if (row.quantity != null && row.quantity !== '') qty[row.labourer_id] = row.quantity
          if (row.unit) unit[row.labourer_id] = row.unit
          if (row.rate_per_unit != null && row.rate_per_unit !== '') rate[row.labourer_id] = row.rate_per_unit
          if (row.alloc_remarks || row.remarks) remarks[row.labourer_id] = row.alloc_remarks || row.remarks
        })
      } else {
        (rec.labourer_ids || []).forEach((id) => { days[id] = 1 })
      }
      setForm({
        work_date: rec.work_date || todayISO(),
        order_id: rec.order_id || '',
        division_id: rec.division_id || '',
        supply_id: rec.supply_id || '',
        substation_id: rec.substation_id || '',
        project_description: rec.project_description || '',
        site_location: rec.site_location || '',
        instructions: rec.instructions || '',
        labourer_ids: rec.labourer_ids || alloc.map((r) => r.labourer_id) || [],
        labour_days: days,
        labour_qty: qty,
        labour_unit: unit,
        labour_rate: rate,
        labour_remarks: remarks,
        estimated_labour_cost: rec.estimated_labour_cost ?? '',
        estimated_material_cost: rec.estimated_material_cost ?? '',
        other_estimated_expenses: rec.other_estimated_expenses ?? '',
        actual_labour_cost: rec.actual_labour_cost ?? '',
        start_date: rec.start_date || todayISO(),
        expected_completion: rec.expected_completion || '',
        status: rec.status || 'Not Started',
        remarks: rec.remarks || '',
      })
      const mats = (rec.materials || []).map((m) => ({
        key: `m-${m.id}`,
        id: m.id,
        catalog_id: m.catalog_id || '',
        material_code: m.material_code || '',
        name: m.name || '',
        unit: m.unit || 'NOS',
        qty_required: m.qty_required ?? '',
        estimated_unit_price: m.estimated_unit_price ?? '',
        category: m.category || 'Electrical',
        specification: m.specification || '',
        qty_used: m.qty_used,
        actual_unit_price: m.actual_unit_price,
        supplier_name: m.supplier_name,
        status: m.status,
        remarks: m.remarks,
        stock_item_id: m.stock_item_id,
        source_type: m.source_type || '',
        source_id: m.source_id || '',
      }))
      setMaterials(mats.length ? mats : [blankMaterial()])
      setAttachments(rec.attachments || [])
      setMaterialsLoaded(Array.isArray(rec.materials))
    }

    if (initial?.id) {
      setReady(false)
      setMaterialsLoaded(Array.isArray(initial.materials))
      api.get(`/assignments/${initial.id}`)
        .then((rec) => { applyRecord(rec); setReady(true) })
        .catch(() => { applyRecord(initial); setReady(true) })
    } else {
      setForm({ ...blank, division_id: initial?.division_id || divisions[0]?.id || '', supply_id: initial?.supply_id || '', substation_id: initial?.substation_id || '' })
      setMaterials([blankMaterial()])
      setAttachments([])
      setMaterialsLoaded(true)
      setReady(true)
    }
    return () => {
      pendingUrls.current.forEach((u) => URL.revokeObjectURL(u))
      pendingUrls.current = []
    }
  }, [open, initial]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const onOrderChange = (id) => {
    const o = orders.find((x) => String(x.id) === String(id))
    setForm((f) => ({
      ...f, order_id: id,
      division_id: o?.division_id ? o.division_id : f.division_id,
      supply_id: o ? (o.supply_id || '') : f.supply_id,
      substation_id: o ? (o.substation_id || '') : f.substation_id,
      site_location: o?.work_location || f.site_location,
      project_description: f.project_description || (o ? `${o.project_name || o.order_number} - ` : f.project_description),
    }))
  }

  const onLabourersChange = (ids) => {
    setForm((f) => {
      const days = { ...f.labour_days }
      const qty = { ...f.labour_qty }
      const unit = { ...f.labour_unit }
      const rate = { ...f.labour_rate }
      const remarks = { ...f.labour_remarks }
      ids.forEach((id) => { if (!(id in days) || !Number(days[id])) days[id] = 1 })
      Object.keys(days).forEach((id) => { if (!ids.includes(Number(id))) delete days[id] })
      Object.keys(qty).forEach((id) => { if (!ids.includes(Number(id))) delete qty[id] })
      Object.keys(unit).forEach((id) => { if (!ids.includes(Number(id))) delete unit[id] })
      Object.keys(rate).forEach((id) => { if (!ids.includes(Number(id))) delete rate[id] })
      Object.keys(remarks).forEach((id) => { if (!ids.includes(Number(id))) delete remarks[id] })
      return { ...f, labourer_ids: ids, labour_days: days, labour_qty: qty, labour_unit: unit, labour_rate: rate, labour_remarks: remarks }
    })
  }

  const setDays = (id, value) => {
    setForm((f) => ({ ...f, labour_days: { ...f.labour_days, [id]: value } }))
  }

  const setLabourField = (bucket, id, value) => {
    setForm((f) => ({ ...f, [bucket]: { ...(f[bucket] || {}), [id]: value } }))
  }

  const labourBreakdown = useMemo(() => {
    return labourers.filter((l) => form.labourer_ids.includes(l.id)).map((l) => {
      const days = Number(form.labour_days[l.id])
      const other = l.salary_type === 'other'
      const monthly = l.salary_type === 'monthly'
      const quantity = Number(form.labour_qty?.[l.id])
      const unit = form.labour_unit?.[l.id] || ''
      const ratePerUnit = Number(form.labour_rate?.[l.id])
      const rate = monthly ? 0 : other ? (Number.isFinite(ratePerUnit) ? ratePerUnit : 0) : (Number(l.daily_wage) || 0)
      const validDays = Number.isFinite(days) && days > 0
      const validQty = Number.isFinite(quantity) && quantity >= 0
      const validRate = Number.isFinite(ratePerUnit) && ratePerUnit >= 0
      const cost = other
        ? (validQty && validRate ? quantity * ratePerUnit : 0)
        : (monthly || !validDays ? 0 : rate * days)
      return {
        ...l,
        days: form.labour_days[l.id] ?? '',
        monthly,
        other,
        quantity: form.labour_qty?.[l.id] ?? '',
        unit,
        rate_per_unit: form.labour_rate?.[l.id] ?? '',
        alloc_remarks: form.labour_remarks?.[l.id] || '',
        rate,
        cost,
      }
    })
  }, [form.labourer_ids, form.labour_days, form.labour_qty, form.labour_unit, form.labour_rate, form.labour_remarks, labourers])

  const estLabour = labourBreakdown.reduce((s, l) => s + l.cost, 0)
  const filledMaterials = materials.filter((m) => (m.name || '').trim() || (m.material_code || '').trim())
  const estMaterial = filledMaterials.reduce((s, m) => s + (Number(m.qty_required) || 0) * (Number(m.estimated_unit_price) || 0), 0)
  const estOther = Number(form.other_estimated_expenses) || 0
  const estTotal = estLabour + estMaterial + estOther
  const units = meta?.material_units || meta?.units || ['NOS', 'piece', 'metre']
  const groups = useMemo(() => consolidateLots(lots), [lots])

  const updateMaterial = (key, patch) => {
    setMaterials((rows) => rows.map((r) => r.key === key ? { ...r, ...patch } : r))
  }

  const applyGroup = (key, group) => {
    const options = group.lots || []
    const only = options.length === 1 ? options[0] : null
    updateMaterial(key, {
      catalog_id: '',
      material_code: group.material_code || '',
      name: group.name || '',
      unit: group.unit || 'NOS',
      estimated_unit_price: only?.rate ?? '',
      source_type: only?.source_type || '',
      source_id: only?.source_id || '',
      stock_item_id: only?.source_type === 'stock' ? only.source_id : '',
    })
  }

  const pickGroup = (key, item) => {
    if (item?.__typed === 'code' || item?.__typed === 'name') {
      const term = ((item.__typed === 'code' ? item.material_code : item.name) || '').trim()
      const patch = item.__typed === 'code'
        ? { material_code: item.material_code, catalog_id: '' }
        : { name: item.name, catalog_id: '' }
      const match = groups.find((g) => (
        item.__typed === 'code'
          ? (g.material_code || '').trim().toUpperCase() === term.toUpperCase()
          : (g.name || '').trim().toLowerCase() === term.toLowerCase()
      ))
      if (match) applyGroup(key, match)
      else updateMaterial(key, patch)
      return
    }
    applyGroup(key, item)
  }

  const pickSource = (key, value) => {
    if (!value) {
      updateMaterial(key, { source_type: '', source_id: '', stock_item_id: '' })
      return
    }
    const [sourceType, sourceId] = value.split(':')
    const lot = findLot(lots, sourceType, sourceId)
    const patch = { source_type: sourceType, source_id: sourceId ? Number(sourceId) : '', stock_item_id: sourceType === 'stock' ? Number(sourceId) : '' }
    if (lot) {
      if (lot.unit) patch.unit = lot.unit
      if (lot.rate != null && lot.rate !== '') patch.estimated_unit_price = lot.rate
      if (!materials.find((r) => r.key === key)?.name) patch.name = lot.name
      if (!materials.find((r) => r.key === key)?.material_code) patch.material_code = lot.material_code || ''
    }
    updateMaterial(key, patch)
  }

  const queueFiles = (list) => {
    const next = []
    Array.from(list || []).forEach((file) => {
      if (file.size > 10 * 1024 * 1024) {
        setServerError(`${file.name} exceeds the 10 MB limit`)
        return
      }
      const ext = file.name.split('.').pop()?.toLowerCase()
      if (!FILE_EXTS.includes(ext)) {
        setServerError(`${file.name}: only images, PDF and Excel (.xlsx, .xls) are allowed`)
        return
      }
      const url = URL.createObjectURL(file)
      pendingUrls.current.push(url)
      next.push({ file, category: fileCategory, preview: url, name: file.name, size: file.size, ext })
    })
    if (next.length) setPendingFiles((cur) => [...cur, ...next])
  }

  const uploadPending = async (assignmentId, extras = {}) => {
    for (const item of pendingFiles) {
      const fd = new FormData()
      fd.append('file', item.file)
      fd.append('category', item.category || fileCategory)
      fd.append('assignment_id', assignmentId)
      if (extras.orderId) fd.append('order_id', extras.orderId)
      if (extras.divisionId) fd.append('division_id', extras.divisionId)
      await api.upload('/attachments', fd)
    }
  }

  const removeAttachment = async (att) => {
    try {
      await api.del(`/attachments/${att.id}`)
      setAttachments((rows) => rows.filter((x) => x.id !== att.id))
    } catch (e) {
      setServerError(e.message)
    }
  }

  const validate = () => {
    const e = {}
    if (!form.work_date) e.work_date = 'Work date is required'
    if (!form.project_description.trim()) e.project_description = 'Describe the work to be done'
    if (form.expected_completion && form.start_date && form.expected_completion < form.start_date) {
      e.expected_completion = 'Completion cannot be before start date'
    }
    labourBreakdown.forEach((l) => {
      if (l.other) {
        const quantity = Number(l.quantity)
        const rate = Number(l.rate_per_unit)
        if (!Number.isFinite(quantity) || quantity < 0) e[`qty_${l.id}`] = 'Quantity cannot be negative'
        if (l.quantity === '' || l.quantity == null) e[`qty_${l.id}`] = 'Quantity is required'
        if (!(l.unit || '').trim()) e[`unit_${l.id}`] = 'Unit is required'
        if (!Number.isFinite(rate) || rate < 0) e[`rate_${l.id}`] = 'Rate cannot be negative'
        if (l.rate_per_unit === '' || l.rate_per_unit == null) e[`rate_${l.id}`] = 'Rate per unit is required'
      } else {
        const days = Number(l.days)
        if (!Number.isFinite(days) || days <= 0) e[`days_${l.id}`] = 'Working days must be greater than 0'
      }
    })
    filledMaterials.forEach((m) => {
      if (!(Number(m.qty_required) > 0)) e[`qty_${m.key}`] = 'Quantity must be greater than 0'
      if (!(m.name || '').trim()) e[`name_${m.key}`] = 'Description is required'
      const options = matchingLots(lots, m)
      if (options.length && !m.source_type) e[`source_${m.key}`] = 'Select a source'
      if (m.source_type && m.source_id) {
        const lot = findLot(lots, m.source_type, m.source_id)
        const left = remainingOnLot(lot, filledMaterials, m.key)
        if (lot && Number(m.qty_required) - left > 0.0001) {
          const unit = lot.unit || m.unit || ''
          e[`qty_${m.key}`] = `Insufficient stock. ${sourceDisplayName(lot.source)} available quantity: ${left}${unit ? ` ${unit}` : ''}. Requested quantity: ${m.qty_required}${unit ? ` ${unit}` : ''}.`
        }
      }
    })
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const save = async () => {
    if (!validate()) return
    setBusy(true)
    setServerError('')
    const payload = {
      ...form,
      order_id: form.order_id || null,
      ...orgPayload(form),
      labourer_ids: form.labourer_ids,
      labour_allocations: labourBreakdown.map((l) => (
        l.other
          ? {
              labourer_id: l.id,
              days: 1,
              quantity: Number(l.quantity),
              unit: (l.unit || '').trim(),
              rate_per_unit: Number(l.rate_per_unit),
              remarks: l.alloc_remarks || '',
            }
          : { labourer_id: l.id, days: Number(l.days) }
      )),
      estimated_labour_cost: estLabour,
      estimated_material_cost: estMaterial,
      other_estimated_expenses: estOther,
      actual_labour_cost: Number(form.actual_labour_cost) || 0,
    }
    if (materialsLoaded) {
      payload.materials = filledMaterials.map((m) => ({
        id: m.id || undefined,
        catalog_id: m.catalog_id || null,
        material_code: (m.material_code || '').trim(),
        name: (m.name || '').trim(),
        unit: m.unit || 'NOS',
        qty_required: Number(m.qty_required),
        estimated_unit_price: m.estimated_unit_price === '' || m.estimated_unit_price == null ? null : Number(m.estimated_unit_price),
        category: m.category || 'Electrical',
        specification: m.specification || '',
        qty_used: m.qty_used,
        actual_unit_price: m.actual_unit_price,
        supplier_name: m.supplier_name,
        status: m.status,
        remarks: m.remarks,
        stock_item_id: m.source_type === 'stock' ? m.source_id : null,
        source_type: m.source_type || '',
        source_id: m.source_id || null,
      }))
    }
    try {
      const saved = initial?.id
        ? await api.put(`/assignments/${initial.id}`, payload)
        : await api.post('/assignments', payload)
      if (pendingFiles.length) {
        await uploadPending(saved.id, { orderId: saved.order_id, divisionId: saved.division_id })
      }
      onSaved(saved)
    } catch (err) {
      setServerError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const fileIcon = (name, kind) => {
    const ext = (name || '').split('.').pop()?.toLowerCase()
    if (kind === 'excel' || ext === 'xlsx' || ext === 'xls') return <FileSpreadsheet size={18} />
    if (kind === 'pdf' || ext === 'pdf') return <FileText size={18} />
    return <ImageIcon size={18} />
  }

  return (
    <Modal open={open} onClose={onClose} size="xl"
      title={initial?.id ? `Edit ${initial.assignment_code}` : 'New daily work assignment'}
      subtitle="Assign labourers, list materials needed, and attach files. Daily labour cost uses wage × days. Other labourers use quantity × rate."
      footer={(
        <>
          <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={save} disabled={busy || !ready}>
            {busy ? <Spinner size={15} /> : initial?.id ? 'Save changes' : 'Create assignment'}
          </button>
        </>
      )}>
      {serverError && <div className="alert alert-danger mb-16">{serverError}</div>}
      <div className="form-section-title">Work details</div>
      <div className="form-grid cols-3">
        <Field label="Work date" required error={errors.work_date}>
          <input type="date" className={`input ${errors.work_date ? 'invalid' : ''}`} value={form.work_date}
            onChange={(e) => set('work_date', e.target.value)} />
        </Field>
        <Field label="Order number" hint="Leave empty for non-order work">
          <select className="select" value={form.order_id} onChange={(e) => onOrderChange(e.target.value)}>
            <option value="">No order / ad-hoc work</option>
            {orders.map((o) => <option key={o.id} value={o.id}>{o.order_number} — {o.project_name}</option>)}
          </select>
        </Field>
        <OrgSiteFields form={form} setForm={setForm} divisions={divisions} includeEmptyDivision />
        <Field label="Project / work description" required className="span-2" error={errors.project_description}>
          <input className={`input ${errors.project_description ? 'invalid' : ''}`} value={form.project_description}
            onChange={(e) => set('project_description', e.target.value)}
            placeholder="e.g. Tower B - 3rd floor conduit and wiring" />
        </Field>
        <Field label="Site location">
          <input className="input" value={form.site_location} onChange={(e) => set('site_location', e.target.value)}
            placeholder="Area, city" />
        </Field>
        <Field label="Work instructions / scope" className="span-3">
          <textarea className="textarea" value={form.instructions} onChange={(e) => set('instructions', e.target.value)}
            placeholder="Describe the scope, safety notes, materials to use and completion criteria..." />
        </Field>
      </div>

      <div className="form-section-title">Assigned labourers</div>
      <div className="form-grid cols-3">
        <Field label="Available labourers" className="span-3"
          hint={labourBreakdown.length ? `${labourBreakdown.length} selected` : 'Tick one or more labourers to assign'}>
          <LabourPicker labourers={labourers} value={form.labourer_ids} onChange={onLabourersChange} />
        </Field>
      </div>
      {labourBreakdown.length > 0 && (
        <div className="need-table-wrap">
          <table className="data need-table">
            <thead>
              <tr>
                <th>Labourer</th>
                <th>Type / rate</th>
                <th className="num">Qty / days</th>
                <th>Unit</th>
                <th className="num">Rate</th>
                <th className="num">Labour cost</th>
              </tr>
            </thead>
            <tbody>
              {labourBreakdown.map((l) => (
                <tr key={l.id}>
                  <td>
                    <div className="cell-main">
                      <strong>{l.full_name}</strong>
                      <small>{l.labour_code} · {l.category}</small>
                    </div>
                  </td>
                  <td>
                    {l.other
                      ? <span className="small">Other — quantity × rate</span>
                      : l.monthly
                        ? <span className="small">Monthly salary {inr(l.monthly_salary)} — not used as a daily rate</span>
                        : <span>{inr(l.daily_wage)} <span className="muted">/ day</span></span>}
                  </td>
                  {l.other ? (
                    <>
                      <td className="num">
                        <input type="number" min="0" step="0.01" className={`input input-sm num ${errors[`qty_${l.id}`] ? 'invalid' : ''}`}
                          value={l.quantity} onChange={(e) => setLabourField('labour_qty', l.id, e.target.value)} placeholder="0" />
                        {errors[`qty_${l.id}`] && <div className="field-error">{errors[`qty_${l.id}`]}</div>}
                      </td>
                      <td>
                        <input className={`input input-sm ${errors[`unit_${l.id}`] ? 'invalid' : ''}`}
                          value={l.unit} onChange={(e) => setLabourField('labour_unit', l.id, e.target.value)} placeholder="m / kg / nos" />
                        {errors[`unit_${l.id}`] && <div className="field-error">{errors[`unit_${l.id}`]}</div>}
                      </td>
                      <td className="num">
                        <input type="number" min="0" step="0.01" className={`input input-sm num ${errors[`rate_${l.id}`] ? 'invalid' : ''}`}
                          value={l.rate_per_unit} onChange={(e) => setLabourField('labour_rate', l.id, e.target.value)} placeholder="0" />
                        {errors[`rate_${l.id}`] && <div className="field-error">{errors[`rate_${l.id}`]}</div>}
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="num">
                        <input type="number" min="0.01" step="0.01" className={`input input-sm num ${errors[`days_${l.id}`] ? 'invalid' : ''}`}
                          value={l.days} onChange={(e) => setDays(l.id, e.target.value)} />
                        {errors[`days_${l.id}`] && <div className="field-error">{errors[`days_${l.id}`]}</div>}
                      </td>
                      <td className="muted small">day</td>
                      <td className="num muted">{l.monthly ? '—' : inr(l.daily_wage)}</td>
                    </>
                  )}
                  <td className="num"><strong>{l.monthly ? '—' : inr(l.cost)}</strong></td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td colSpan={5} style={{ fontWeight: 650 }}>Estimated labour cost</td>
                <td className="num"><strong>{inr(estLabour)}</strong></td>
              </tr>
            </tfoot>
          </table>
          <p className="field-hint" style={{ marginTop: 6 }}>Daily wage × working days, or quantity × rate for Other labourers. Monthly-salary labourers are excluded from this estimate.</p>
        </div>
      )}

      <div className="form-grid cols-3" style={{ marginTop: 14 }}>
        <Field label="Start date">
          <input type="date" className="input" value={form.start_date} onChange={(e) => set('start_date', e.target.value)} />
        </Field>
        <Field label="Expected completion" error={errors.expected_completion}>
          <input type="date" className={`input ${errors.expected_completion ? 'invalid' : ''}`} value={form.expected_completion}
            onChange={(e) => set('expected_completion', e.target.value)} />
        </Field>
        <Field label="Work status">
          <select className="select" value={form.status} onChange={(e) => set('status', e.target.value)}>
            {['Not Started', 'In Progress', 'On Hold', 'Completed', 'Cancelled'].map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <Field label="Estimated labour cost" hint="Read-only. Calculated from labourers above.">
          <input className="input" value={estLabour ? estLabour.toFixed(2) : ''} readOnly placeholder="0" />
        </Field>
        <Field label="Other estimated expenses">
          <input type="number" min="0" step="0.01" className="input" value={form.other_estimated_expenses}
            onChange={(e) => set('other_estimated_expenses', e.target.value)} placeholder="Transport, rental, misc." />
        </Field>
      </div>

      <div className="form-section-title">Materials needed</div>
      <p className="field-hint" style={{ marginBottom: 8 }}>Pick a material from Total Material, then choose the Order, Purchased or Stock source. Quantity is deducted from that source only.</p>
      <div className="need-table-wrap">
        <table className="data need-table">
          <thead>
            <tr>
              <th style={{ width: 120 }}>Code</th>
              <th>Description</th>
              <th style={{ width: 210 }}>Source</th>
              <th style={{ width: 110 }}>Unit</th>
              <th className="num" style={{ width: 110 }}>Qty</th>
              <th className="num" style={{ width: 130 }}>Est. rate</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {materials.map((m) => (
              <tr key={m.key}>
                <td>
                  <MaterialSuggest groups={groups} row={m} field="code" onPick={(item) => pickGroup(m.key, item)} />
                </td>
                <td>
                  <MaterialSuggest groups={groups} row={m} field="name" onPick={(item) => pickGroup(m.key, item)} />
                  {errors[`name_${m.key}`] && <div className="field-error">{errors[`name_${m.key}`]}</div>}
                </td>
                <td>
                  {(() => {
                    const options = matchingLots(lots, m)
                    return (
                      <>
                        <select className={`select input-sm ${errors[`source_${m.key}`] ? 'invalid' : ''}`}
                          value={lotValue(m)} onChange={(e) => pickSource(m.key, e.target.value)}>
                          <option value="">{options.length ? 'Select source' : 'No matching source'}</option>
                          {options.map((lot) => {
                            const left = remainingOnLot(lot, materials, m.key)
                            return (
                              <option key={lot.key} value={lotValue(lot)}>
                                {sourceDisplayName(lot.source)} — {left} {lot.unit || ''} available
                              </option>
                            )
                          })}
                        </select>
                        {errors[`source_${m.key}`] && <div className="field-error">{errors[`source_${m.key}`]}</div>}
                      </>
                    )
                  })()}
                </td>
                <td>
                  <input className="input input-sm" list="asg-units" value={m.unit}
                    onChange={(e) => updateMaterial(m.key, { unit: e.target.value })} />
                </td>
                <td className="num">
                  <input type="number" min="0.01" step="0.01" className={`input input-sm num ${errors[`qty_${m.key}`] ? 'invalid' : ''}`}
                    value={m.qty_required} onChange={(e) => updateMaterial(m.key, { qty_required: e.target.value })} />
                  {errors[`qty_${m.key}`] && <div className="field-error">{errors[`qty_${m.key}`]}</div>}
                </td>
                <td className="num">
                  <input type="number" min="0" step="0.01" className="input input-sm num"
                    value={m.estimated_unit_price ?? ''}
                    onChange={(e) => updateMaterial(m.key, { estimated_unit_price: e.target.value })} />
                </td>
                <td>
                  <button type="button" className="icon-btn" aria-label="Remove row" onClick={() => setMaterials((rows) => rows.length === 1 ? [blankMaterial()] : rows.filter((r) => r.key !== m.key))}>
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <datalist id="asg-units">
          {units.map((u) => <option key={u} value={u} />)}
        </datalist>
        <div className="flex-between" style={{ padding: '8px 0 0' }}>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setMaterials((rows) => [...rows, blankMaterial()])}>
            <Plus size={14} /> Add material
          </button>
          <strong style={{ fontSize: 13 }}>Estimated material {inr(estMaterial)}</strong>
        </div>
      </div>

      <div className="form-section-title">Attachments</div>
      <div className="flex-between" style={{ marginBottom: 8 }}>
        <div className="small muted">Images, PDF and Excel (.xlsx, .xls) · max 10 MB each. Files are stored with the assignment.</div>
        <select className="select" style={{ width: 200, height: 34 }} value={fileCategory} onChange={(e) => setFileCategory(e.target.value)}>
          {(meta?.attachment_categories || ['Other']).map((c) => <option key={c}>{c}</option>)}
        </select>
      </div>
      <div
        className={`dropzone ${dragging ? 'drag' : ''}`}
        onClick={() => fileRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); queueFiles(e.dataTransfer.files) }}
      >
        <UploadCloud size={22} />
        <p>Click to upload or drag and drop</p>
        <small>PNG, JPG, GIF, WEBP, PDF, XLSX, XLS</small>
      </div>
      <input ref={fileRef} type="file" multiple accept={FILE_ACCEPT} style={{ display: 'none' }}
        onChange={(e) => { queueFiles(e.target.files); e.target.value = '' }} />

      {(attachments.length > 0 || pendingFiles.length > 0) && (
        <div className="file-grid" style={{ marginTop: 12 }}>
          {attachments.map((f) => (
            <div key={f.id} className="file-card">
              <div className="file-thumb file-thumb-icon">
                {fileIcon(f.original_name, f.kind)}
                <span className="cat-tag">{f.category}</span>
              </div>
              <div className="file-info">
                <strong title={f.original_name}>{f.original_name}</strong>
                <small>{fileSize(f.size_bytes)}</small>
              </div>
              <div className="file-actions">
                <button type="button" className="icon-btn" title="Preview" onClick={() => openAttachmentPreview(f.id).catch((e) => setServerError(e.message))}>View</button>
                <button type="button" className="icon-btn" title="Download" onClick={() => downloadAttachment(f.id, f.original_name).catch((e) => setServerError(e.message))}>Get</button>
                <button type="button" className="icon-btn" title="Remove" onClick={() => removeAttachment(f)}><Trash2 size={13} /></button>
              </div>
            </div>
          ))}
          {pendingFiles.map((f, i) => (
            <div key={`${f.name}-${i}`} className="file-card">
              <div className="file-thumb file-thumb-icon">
                {fileIcon(f.name)}
                <span className="cat-tag">{f.category}</span>
              </div>
              <div className="file-info">
                <strong title={f.name}>{f.name}</strong>
                <small>Pending · {fileSize(f.size)}</small>
              </div>
              <div className="file-actions">
                <button type="button" className="icon-btn" title="Remove" onClick={() => setPendingFiles((rows) => rows.filter((_, idx) => idx !== i))}><Trash2 size={13} /></button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="form-section-title">Costs & remarks</div>
      <div className="form-grid cols-3">
        <div className="field span-3">
          <div className="alert alert-info" style={{ justifyContent: 'space-between' }}>
            <span>Total estimated cost (labour {inr(estLabour)} + material {inr(estMaterial)} + other {inr(estOther)})</span>
            <strong style={{ fontSize: 15 }}>{inr(estTotal)}</strong>
          </div>
        </div>
        {initial?.id && (
          <Field label="Actual labour cost (recorded)" className="span-3"
            hint="Labour paid for this assignment. Labour-category expenses are added automatically.">
            <input type="number" min="0" step="0.01" className="input" value={form.actual_labour_cost}
              onChange={(e) => set('actual_labour_cost', e.target.value)} placeholder="0" />
          </Field>
        )}
        <Field label="Remarks" className="span-3">
          <textarea className="textarea" style={{ minHeight: 60 }} value={form.remarks}
            onChange={(e) => set('remarks', e.target.value)} placeholder="Any notes for the supervisor..." />
        </Field>
      </div>
    </Modal>
  )
}
