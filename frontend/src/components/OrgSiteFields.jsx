import { Field } from './ui'
import { unitsForDivision } from '../utils'

export default function OrgSiteFields({
  form, setForm, divisions, includeEmptyDivision = true, disabled = false, filterMode = false,
}) {
  const { supplies, substations } = unitsForDivision(divisions, form.division_id)
  const onDivision = (id) => {
    setForm((f) => ({ ...f, division_id: id, supply_id: '', substation_id: '' }))
  }
  const onSupply = (id) => {
    setForm((f) => ({ ...f, supply_id: id, substation_id: id ? '' : f.substation_id }))
  }
  const onSubstation = (id) => {
    setForm((f) => ({ ...f, substation_id: id, supply_id: id ? '' : f.supply_id }))
  }
  const noDivision = !form.division_id
  return (
    <>
      <Field label="Division">
        <select className="select" value={form.division_id || ''} disabled={disabled}
          onChange={(e) => onDivision(e.target.value)}>
          <option value="">{filterMode ? 'All divisions' : (includeEmptyDivision ? 'No division' : 'Select division')}</option>
          {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </Field>
      <Field label="Supply" hint={noDivision ? 'Select a division first' : (supplies.length ? 'Optional. Leave as Not Applicable for division-only work.' : 'No supplies in this division')}>
        <select className="select" value={form.supply_id || ''} disabled={disabled || noDivision}
          onChange={(e) => onSupply(e.target.value)}>
          <option value="">{filterMode ? 'All supplies' : 'Not Applicable'}</option>
          {supplies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </Field>
      <Field label="Substation" hint={noDivision ? 'Select a division first' : (substations.length ? 'Optional. Cannot be combined with a Supply.' : 'No substations in this division')}>
        <select className="select" value={form.substation_id || ''} disabled={disabled || noDivision}
          onChange={(e) => onSubstation(e.target.value)}>
          <option value="">{filterMode ? 'All substations' : 'Not Applicable'}</option>
          {substations.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </Field>
    </>
  )
}

export function OrgSiteFilters({ filters, setFilters, divisions }) {
  const { supplies, substations } = unitsForDivision(divisions, filters.division_id)
  const set = (patch) => setFilters((f) => ({ ...f, ...patch }))
  return (
    <>
      <select className="select" value={filters.division_id || ''}
        onChange={(e) => set({ division_id: e.target.value, supply_id: '', substation_id: '' })}>
        <option value="">All divisions</option>
        {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
      </select>
      <select className="select" value={filters.supply_id || ''} disabled={!filters.division_id}
        onChange={(e) => set({ supply_id: e.target.value, substation_id: e.target.value ? '' : (filters.substation_id || '') })}>
        <option value="">All supplies</option>
        {supplies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
      <select className="select" value={filters.substation_id || ''} disabled={!filters.division_id}
        onChange={(e) => set({ substation_id: e.target.value, supply_id: e.target.value ? '' : (filters.supply_id || '') })}>
        <option value="">All substations</option>
        {substations.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select>
    </>
  )
}
