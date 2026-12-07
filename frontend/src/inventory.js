export function sourceTone(source) {
  if (source === 'Order' || source === 'Order Material' || source === 'order') return 'info'
  if (source === 'Purchased' || source === 'Purchased Material' || source === 'purchased') return 'success'
  if (source === 'Stock' || source === 'stock') return 'violet'
  return 'neutral'
}

export function sourceDisplayName(source) {
  if (source === 'Order' || source === 'order') return 'Order Material'
  if (source === 'Purchased' || source === 'purchased') return 'Purchased Material'
  if (source === 'Stock' || source === 'stock') return 'Stock'
  return source || ''
}

export function lotValue(lot) {
  return lot && lot.source_type && lot.source_id != null && lot.source_id !== ''
    ? `${lot.source_type}:${lot.source_id}`
    : ''
}

export function findLot(lots, sourceType, sourceId) {
  if (!sourceType || sourceId == null || sourceId === '') return null
  return (lots || []).find((lot) => lot.source_type === sourceType && String(lot.source_id) === String(sourceId)) || null
}

export function materialGroupKey(row) {
  const code = (row?.material_code || '').trim().toUpperCase()
  const unit = (row?.unit || '').trim().toUpperCase()
  if (code) return `code:${code}|${unit}`
  const name = (row?.name || '').trim().toLowerCase()
  return `name:${name}|${unit}`
}

export function consolidateLots(lots) {
  const map = new Map()
  ;(lots || []).forEach((lot) => {
    const key = materialGroupKey(lot)
    if (!map.has(key)) {
      map.set(key, {
        key,
        material_code: lot.material_code || '',
        name: lot.name || '',
        unit: lot.unit || '',
        order_quantity: 0,
        purchased_quantity: 0,
        stock_quantity: 0,
        total_available: 0,
        total_amount: 0,
        sources: [],
        lots: [],
      })
    }
    const group = map.get(key)
    const available = Number(lot.available) || 0
    const amount = Number(lot.amount) || 0
    if (lot.source_type === 'order') group.order_quantity += available
    else if (lot.source_type === 'purchased') group.purchased_quantity += available
    else if (lot.source_type === 'stock') group.stock_quantity += available
    group.total_available += available
    group.total_amount += amount
    if (lot.source && !group.sources.includes(lot.source)) group.sources.push(lot.source)
    if (!group.name && lot.name) group.name = lot.name
    if (!group.material_code && lot.material_code) group.material_code = lot.material_code
    if (!group.unit && lot.unit) group.unit = lot.unit
    group.lots.push(lot)
  })
  return [...map.values()].map((group) => ({
    ...group,
    order_quantity: Math.round(group.order_quantity * 10000) / 10000,
    purchased_quantity: Math.round(group.purchased_quantity * 10000) / 10000,
    stock_quantity: Math.round(group.stock_quantity * 10000) / 10000,
    total_available: Math.round(group.total_available * 10000) / 10000,
    total_amount: Math.round(group.total_amount * 100) / 100,
  }))
}

export function matchingLots(lots, row) {
  const code = (row?.material_code || '').trim().toUpperCase()
  const name = (row?.name || '').trim().toLowerCase()
  const unit = (row?.unit || '').trim().toUpperCase()
  const matched = (lots || []).filter((lot) => {
    if (code) return (lot.material_code || '').trim().toUpperCase() === code
    if (name) {
      if ((lot.name || '').trim().toLowerCase() !== name) return false
      if (unit && (lot.unit || '').trim().toUpperCase() && (lot.unit || '').trim().toUpperCase() !== unit) return false
      return true
    }
    return false
  })
  const selected = findLot(lots, row?.source_type, row?.source_id)
  if (selected && !matched.some((lot) => lot.key === selected.key)) matched.unshift(selected)
  return matched
}

export function remainingOnLot(lot, rows, currentKey) {
  if (!lot) return 0
  const used = (rows || []).filter((r) => (
    r.key !== currentKey
    && r.source_type === lot.source_type
    && String(r.source_id) === String(lot.source_id)
  )).reduce((sum, r) => sum + (Number(r.qty_required) || 0), 0)
  return Math.max(0, Math.round(((Number(lot.available) || 0) - used) * 10000) / 10000)
}
