export const ORDER_MATERIAL_KIND = 'material_description'
export const ORDER_MATERIALS_URL = `/order-materials?kind=${ORDER_MATERIAL_KIND}`

export function isOrderMaterialLine(row) {
  if (!row || !row.order_id) return false
  if ((row.order_status || '') === 'Cancelled') return false
  return (row.kind || ORDER_MATERIAL_KIND) === ORDER_MATERIAL_KIND
}

export function matchesOrgFilters(row, orgFilters = {}) {
  if (orgFilters.division_id && String(row.division_id) !== String(orgFilters.division_id)) return false
  if (orgFilters.supply_id && String(row.supply_id) !== String(orgFilters.supply_id)) return false
  if (orgFilters.substation_id && String(row.substation_id) !== String(orgFilters.substation_id)) return false
  return true
}
