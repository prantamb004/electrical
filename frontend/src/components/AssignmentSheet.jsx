import { Zap } from 'lucide-react'
import { getToken } from '../api'
import { useSettings } from '../settings'
import { fmtDate, fmtDateTime, fileSize, assignmentType, inr } from '../utils'

const blank = (v) => {
  if (v === null || v === undefined) return true
  return String(v).trim() === ''
}

const text = (v) => {
  if (blank(v)) return ''
  return String(v).trim()
}

const qty = (v) => {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (Number.isNaN(n)) return String(v)
  return String(Math.round(n * 100) / 100)
}

function Meta({ label, value, mono = false }) {
  const shown = text(value)
  if (!shown) return null
  return (
    <div className="was-meta">
      <span>{label}</span>
      <strong className={mono ? 'mono' : ''}>{shown}</strong>
    </div>
  )
}

function Block({ title, children }) {
  if (!children) return null
  return (
    <section className="was-section">
      <h3>{title}</h3>
      {children}
    </section>
  )
}

export default function AssignmentSheet({ assignment, generatedAt }) {
  const { settings, companyName } = useSettings() || {}
  if (!assignment) return null

  const company = settings || {}
  const contact = [company.company_phone, company.company_email].filter(Boolean).join(' · ')
  const type = assignmentType(assignment)
  const adhoc = type === 'Adhoc' || !assignment.order_id
  const labourers = assignment.labour_allocations || assignment.labourers || []
  const materials = assignment.materials || []
  const files = assignment.attachments || []
  const images = files.filter((f) => f.kind === 'image' || (f.mime_type || '').startsWith('image/'))
  const otherFiles = files.filter((f) => !images.includes(f))
  const token = getToken() || ''
  const generated = generatedAt || new Date().toISOString()
  const description = text(assignment.project_description)
  const instructions = text(assignment.instructions)
  const remarks = text(assignment.remarks)
  const site = text(assignment.site_location)
  const supply = text(assignment.supply_name)
  const substation = text(assignment.substation_name)
  const division = text(assignment.division_name)

  return (
    <article className="was-sheet" id="assignment-sheet-print">
      <header className="was-head">
        <div className="was-brand">
          <div className="brand-mark was-logo"><Zap size={20} /></div>
          <div>
            <strong>{text(companyName || company.company_name) || 'Company'}</strong>
            {company.company_address ? <p>{company.company_address}</p> : null}
            {contact ? <p>{contact}</p> : null}
            {company.gst_number ? <p>GST {company.gst_number}</p> : null}
          </div>
        </div>
        <div className="was-title">
          <h2>WORK ASSIGNMENT SHEET</h2>
          <p>{text(assignment.assignment_code)}</p>
          {assignment.status ? <p>{assignment.status}</p> : null}
          <p>Generated {fmtDateTime(generated)}</p>
        </div>
      </header>

      <Block title="Assignment overview">
        <div className="was-grid">
          <Meta label="Assignment ID" value={assignment.assignment_code} mono />
          <Meta label="Work date" value={assignment.work_date ? fmtDate(assignment.work_date) : ''} />
          <Meta label="Start date" value={assignment.start_date ? fmtDate(assignment.start_date) : ''} />
          <Meta label="Expected completion" value={assignment.expected_completion ? fmtDate(assignment.expected_completion) : ''} />
          <Meta label="Actual completion" value={assignment.completed_at ? fmtDate(assignment.completed_at) : ''} />
          <Meta label="Assignment type" value={adhoc ? 'ADHOC WORK' : type} />
          <Meta label="Order number" value={adhoc ? 'ADHOC WORK' : assignment.order_number} mono />
          <Meta label="Division" value={division} />
          <Meta label="Supply" value={supply} />
          <Meta label="Substation" value={substation} />
          <Meta label="Site / work location" value={site} />
          <Meta label="Work status" value={assignment.status} />
          <Meta label="Priority" value={assignment.priority} />
        </div>
      </Block>

      {(description || instructions || remarks) && (
        <Block title="Work scope and instructions">
          {description ? (
            <div className="was-copy">
              <span>Description of work</span>
              <p>{description}</p>
            </div>
          ) : null}
          {instructions ? (
            <div className="was-copy">
              <span>Work instructions and scope</span>
              <p>{instructions}</p>
            </div>
          ) : null}
          {remarks ? (
            <div className="was-copy">
              <span>Remarks and special instructions</span>
              <p>{remarks}</p>
            </div>
          ) : null}
        </Block>
      )}

      <Block title="Assigned team">
        {labourers.length === 0 ? (
          <p className="was-empty">No labourers assigned to this work.</p>
        ) : (
          <table className="was-table">
            <thead>
              <tr>
                <th className="num">SN</th>
                <th>Labourer</th>
                <th>Labour ID</th>
                <th>Category / skill</th>
                <th>Qty / days</th>
                <th>Unit / rate</th>
                <th>Attendance</th>
              </tr>
            </thead>
            <tbody>
              {labourers.map((l, i) => (
                <tr key={l.labourer_id || l.id || i}>
                  <td className="num">{i + 1}</td>
                  <td>{text(l.full_name) || '—'}</td>
                  <td className="mono">{text(l.labour_code) || '—'}</td>
                  <td>{text(l.category) || '—'}</td>
                  <td>{l.salary_type === 'other' ? (qty(l.quantity) || '—') : (l.actual_days ?? l.days ?? '—')}</td>
                  <td>{l.salary_type === 'other' ? `${text(l.unit)} · ${inr(l.rate_per_unit)}` : (l.salary_type === 'monthly' ? 'Monthly salary' : `${inr(l.daily_wage)} / day`)}</td>
                  <td>{text(l.attendance_status) || 'Not Marked'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Block>

      <Block title="Materials required / issued">
        {materials.length === 0 ? (
          <p className="was-empty">No materials recorded for this assignment.</p>
        ) : (
          <table className="was-table">
            <thead>
              <tr>
                <th className="num">SN</th>
                <th>Code</th>
                <th>Material</th>
                <th>Unit</th>
                <th className="num">Required</th>
                <th className="num">Used</th>
                <th>Status</th>
                <th>Remarks</th>
              </tr>
            </thead>
            <tbody>
              {materials.map((m, i) => {
                const spec = text(m.specification)
                const required = qty(m.qty_required)
                const used = qty(m.qty_used)
                return (
                  <tr key={m.id || i}>
                    <td className="num">{i + 1}</td>
                    <td className="mono">{text(m.material_code) || '—'}</td>
                    <td className="wrap">
                      {text(m.name) || '—'}
                      {spec ? <small>{spec}</small> : null}
                      {text(m.category) ? <small>{m.category}</small> : null}
                    </td>
                    <td>{text(m.unit) || '—'}</td>
                    <td className="num">{required === '' ? '—' : required}</td>
                    <td className="num">{used === '' ? '—' : used}</td>
                    <td>{text(m.status) || '—'}</td>
                    <td className="wrap">{text(m.remarks) || (text(m.supplier_name) ? `Supplier: ${m.supplier_name}` : '—')}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </Block>

      {files.length > 0 && (
        <Block title="Supporting documents">
          <table className="was-table">
            <thead>
              <tr>
                <th className="num">SN</th>
                <th>File name</th>
                <th>Document type</th>
                <th>Uploaded</th>
              </tr>
            </thead>
            <tbody>
              {files.map((f, i) => (
                <tr key={f.id || i}>
                  <td className="num">{i + 1}</td>
                  <td className="wrap">{text(f.original_name) || '—'}</td>
                  <td>{text(f.category) || text(f.kind) || '—'}</td>
                  <td>{f.created_at ? fmtDate(String(f.created_at).slice(0, 10)) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {images.length > 0 && (
            <div className="was-photos">
              {images.map((f) => (
                <figure key={f.id}>
                  <img
                    src={`/api/attachments/${f.id}/preview?token=${encodeURIComponent(token)}`}
                    alt={f.original_name || 'Assignment photo'}
                  />
                  <figcaption>{text(f.original_name) || 'Photo'}</figcaption>
                </figure>
              ))}
            </div>
          )}
          {otherFiles.length > 0 && (
            <p className="was-note">
              Non-image files are listed above and can be opened from the assignment record.
              {otherFiles.map((f) => ` ${f.original_name}${f.size_bytes ? ` (${fileSize(f.size_bytes)})` : ''}.`).join('')}
            </p>
          )}
        </Block>
      )}

      <Block title="Work progress and completion">
        <div className="was-grid">
          <Meta label="Current work status" value={assignment.status} />
          <Meta label="Work started" value={assignment.start_date ? fmtDate(assignment.start_date) : ''} />
          <Meta label="Actual completion" value={assignment.completed_at ? fmtDate(assignment.completed_at) : ''} />
          <Meta label="Expected completion" value={assignment.expected_completion ? fmtDate(assignment.expected_completion) : ''} />
        </div>
        {remarks ? (
          <div className="was-copy">
            <span>Supervisor remarks / completion notes</span>
            <p>{remarks}</p>
          </div>
        ) : null}
      </Block>

      <section className="was-signs">
        <div>
          <span>Prepared by / authorized person</span>
          <em>Name and signature</em>
          <em>Date</em>
        </div>
        <div>
          <span>Assigned supervisor</span>
          <em>Name and signature</em>
          <em>Date</em>
        </div>
        <div>
          <span>Labourer / team representative</span>
          <em>Name and signature</em>
          <em>Date</em>
        </div>
        <div>
          <span>Work completion verification</span>
          <em>Name and signature</em>
          <em>Date</em>
        </div>
      </section>

      <footer className="was-foot">
        <span>{text(companyName || company.company_name)} · {text(assignment.assignment_code)}</span>
        <span className="was-page" />
      </footer>
    </article>
  )
}
