import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, Building2, CalendarClock, Check, ChevronDown, Copy, Download,
  Eye, FileSpreadsheet, FileText, Hash, Lock, MapPin, Pencil, Receipt, Search, User, X,
} from 'lucide-react'
import {
  api,
  fetchBillPdf,
  downloadMbBillPdf,
  downloadMcsPdf,
  downloadSmbPdf,
  downloadAbstractPdf,
  downloadDeclarationPdf,
  downloadCertificatePdf,
  downloadDetailsOfMeasurementPdf,
  downloadTaxInvoicePdf,
} from '../api'
import { useToast } from '../components/Toast'
import { Card, Field, Spinner, Empty, Modal } from '../components/ui'
import { fmtDate, inr2, todayISO } from '../utils'
import MbBillWorkspace from '../components/MbBillWorkspace'
import McsBillWorkspace from '../components/McsBillWorkspace'
import SmbEditorModal from '../components/SmbEditorModal'
import AbstractEditorModal from '../components/AbstractEditorModal'
import DeclarationEditorModal from '../components/DeclarationEditorModal'
import CertificateEditorModal from '../components/CertificateEditorModal'
import MeasurementEditorModal from '../components/MeasurementEditorModal'

const DOCUMENTS = [
  {
    key: 'mb',
    title: 'MB Bill',
    desc: 'Click to open the original MB Bill Excel, auto-fill & review, then preview or download PDF.',
    path: (id) => `/orders/${id}/mb-bill/download?format=pdf&paper=yellow`,
    run: downloadMbBillPdf,
  },
  {
    key: 'mcs',
    title: 'MCS Bill',
    desc: 'Click to review & edit the Material Consumption Statement, then preview or download PDF.',
    path: (id) => `/orders/${id}/download-mcs`,
    run: downloadMcsPdf,
  },
  {
    key: 'smb',
    title: 'SMB',
    desc: 'Standard Measurement Book with contract details and signature space.',
    path: (id) => `/orders/${id}/download-smb`,
    run: downloadSmbPdf,
  },
  {
    key: 'abstract',
    title: 'Abstract',
    desc: 'Work-schedule abstract with this-bill quantities, rates and GST.',
    path: (id) => `/orders/${id}/download-abstract`,
    run: downloadAbstractPdf,
  },
  {
    key: 'certificate',
    title: 'Certificate',
    desc: 'Completion certificate with SIRN / SRN notes and certifying signatures.',
    path: (id) => `/orders/${id}/download-certificate`,
    run: downloadCertificatePdf,
  },
  {
    key: 'details',
    title: 'Details of Measurement',
    desc: 'Official A4 measurement sheet with order metadata and editable signature blocks.',
    path: (id) => `/orders/${id}/download-details-of-measurement`,
    run: downloadDetailsOfMeasurementPdf,
  },
  {
    key: 'declaration',
    title: 'Declaration',
    desc: 'Supervisor declaration with order references, credentials and signature space.',
    path: (id) => `/orders/${id}/download-declaration`,
    run: downloadDeclarationPdf,
  },
]

export default function GenerateBill() {
  const toast = useToast()
  const [orders, setOrders] = useState([])
  const [divisions, setDivisions] = useState([])
  const [billDivisionId, setBillDivisionId] = useState('')
  const [shipSupplyId, setShipSupplyId] = useState('')
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [comboOpen, setComboOpen] = useState(false)
  const [comboIndex, setComboIndex] = useState(-1)
  const [copiedKey, setCopiedKey] = useState('')
  const comboRef = useRef(null)
  const copiedTimerRef = useRef(null)
  const [order, setOrder] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState('')
  const [preview, setPreview] = useState(null)
  const [mbWorkspaceOpen, setMbWorkspaceOpen] = useState(false)
  const [mcsWorkspaceOpen, setMcsWorkspaceOpen] = useState(false)
  const [smbEditorOpen, setSmbEditorOpen] = useState(false)
  const [abstractEditorOpen, setAbstractEditorOpen] = useState(false)
  const [abstractFromPreview, setAbstractFromPreview] = useState(false)
  const [declarationEditorOpen, setDeclarationEditorOpen] = useState(false)
  const [declarationFromPreview, setDeclarationFromPreview] = useState(false)
  const [certificateEditorOpen, setCertificateEditorOpen] = useState(false)
  const [certificateFromPreview, setCertificateFromPreview] = useState(false)
  const [measurementEditorOpen, setMeasurementEditorOpen] = useState(false)
  const [measurementFromPreview, setMeasurementFromPreview] = useState(false)
  const previewUrlRef = useRef('')
  const [invoices, setInvoices] = useState([])
  const [invoiceForm, setInvoiceForm] = useState({
    invoice_date: todayISO(),
    subject: '',
    loi_number: '',
    loi_date: '',
    memo_date: '',
    bill_to_org: '',
    bill_to_address: '',
    bill_to_email: '',
    bill_to_phone: '',
    ship_to_org: '',
    ship_to_address: '',
    ship_to_email: '',
    ship_to_phone: '',
    way_bill_no: '',
    way_bill_date: '',
    challan_no: '',
    challan_date: '',
  })
  const [invoiceDraft, setInvoiceDraft] = useState(null)

  const setInv = (k, v) => setInvoiceForm((s) => ({ ...s, [k]: v }))

  const billDivision = useMemo(
    () => divisions.find((d) => String(d.id) === String(billDivisionId)) || null,
    [divisions, billDivisionId],
  )

  const applyBillDivision = (id) => {
    setBillDivisionId(id)
    const div = divisions.find((d) => String(d.id) === String(id)) || null
    setShipSupplyId('')
    setInvoiceForm((s) => ({
      ...s,
      bill_to_org: div ? (div.name || '') : '',
      bill_to_address: div ? (div.location || '') : '',
      bill_to_email: div ? (div.email || '') : '',
      bill_to_phone: div ? (div.phone || '') : '',
      ship_to_org: '',
      ship_to_address: '',
      ship_to_email: div ? (div.email || '') : '',
      ship_to_phone: div ? (div.phone || '') : '',
    }))
  }

  const applyShipSupply = (id) => {
    setShipSupplyId(id)
    const supply = (billDivision?.supplies || []).find((s) => String(s.id) === String(id))
    setInvoiceForm((s) => ({
      ...s,
      ship_to_org: supply ? (supply.name || '') : '',
      ship_to_address: supply ? (supply.address || '') : '',
      ship_to_email: supply?.email || billDivision?.email || '',
      ship_to_phone: supply?.phone || billDivision?.phone || '',
    }))
  }

  useEffect(() => {
    let cancelled = false
    Promise.all([api.get('/orders'), api.get('/divisions')])
      .then(async ([rows, divs]) => {
        if (cancelled) return
        setOrders(rows)
        setDivisions(divs)
        if (rows.length === 1) {
          const row = await api.get(`/orders/${rows[0].id}`)
          if (cancelled) return
          setOrder(row)
          setSelectedId(String(row.id))
          setQuery(row.order_number || '')
          fillInvoiceForm(row, divs)
          const invRows = await api.get(`/orders/${row.id}/invoices`)
          if (!cancelled) setInvoices(invRows)
        }
      })
      .catch((e) => { if (!cancelled) toast.error(e.message) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  const selectedOrder = useMemo(
    () => orders.find((o) => String(o.id) === String(selectedId)) || null,
    [orders, selectedId],
  )

  const suggestions = useMemo(() => {
    const term = query.trim().toLowerCase()
    const selectedNumber = String(selectedOrder?.order_number || '').toLowerCase()
    if (!term || (selectedNumber && term === selectedNumber)) return orders
    return orders.filter((o) => (
      String(o.order_number || '').toLowerCase().includes(term)
      || String(o.po_number || '').toLowerCase().includes(term)
    ))
  }, [orders, query, selectedOrder])

  useEffect(() => {
    if (!comboOpen) return undefined
    const onDown = (e) => {
      if (comboRef.current && !comboRef.current.contains(e.target)) setComboOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [comboOpen])

  useEffect(() => () => {
    if (copiedTimerRef.current) clearTimeout(copiedTimerRef.current)
  }, [])

  const comboDisplay = comboOpen
    ? query
    : (selectedOrder?.order_number || query)

  const pickOrder = (row) => {
    if (!row) return
    setQuery(row.order_number || '')
    setComboOpen(false)
    setComboIndex(-1)
    selectOrder(String(row.id))
  }

  const clearSelection = () => {
    setQuery('')
    setComboOpen(false)
    setComboIndex(-1)
    selectOrder('')
  }

  const onComboChange = (value) => {
    setQuery(value)
    setComboOpen(true)
    setComboIndex(-1)
    if (selectedId && selectedOrder && value === selectedOrder.order_number) return
    if (selectedId && value !== selectedOrder?.order_number) {
      setSelectedId('')
      clearOrder()
    }
  }

  const onComboKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      if (!comboOpen) { setComboOpen(true); return }
      setComboIndex((idx) => (suggestions.length ? (idx + 1) % suggestions.length : -1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      if (!comboOpen) { setComboOpen(true); return }
      setComboIndex((idx) => (suggestions.length ? (idx <= 0 ? suggestions.length - 1 : idx - 1) : -1))
    } else if (e.key === 'Enter') {
      if (comboOpen && comboIndex >= 0 && suggestions[comboIndex]) {
        e.preventDefault()
        pickOrder(suggestions[comboIndex])
      } else if (comboOpen && suggestions.length === 1) {
        e.preventDefault()
        pickOrder(suggestions[0])
      }
    } else if (e.key === 'Escape') {
      if (comboOpen) {
        e.preventDefault()
        setComboOpen(false)
        setComboIndex(-1)
      }
    }
  }

  const copyField = async (key, value) => {
    const text = String(value ?? '').trim()
    if (!text) return
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text)
      } else {
        const area = document.createElement('textarea')
        area.value = text
        area.style.position = 'fixed'
        area.style.top = '-1000px'
        document.body.appendChild(area)
        area.select()
        const ok = document.execCommand('copy')
        area.remove()
        if (!ok) throw new Error('Copy failed')
      }
      setCopiedKey(key)
      if (copiedTimerRef.current) clearTimeout(copiedTimerRef.current)
      copiedTimerRef.current = setTimeout(() => setCopiedKey(''), 1600)
    } catch {
      toast.error('Unable to copy')
    }
  }

  const durationDays = useMemo(() => {
    const start = order?.due_date || order?.commencement_date
    const end = order?.completion_date
    if (!start || !end) return null
    const a = new Date(`${start}T00:00:00`)
    const b = new Date(`${end}T00:00:00`)
    if (Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) return null
    const diff = Math.round(Math.abs(b.getTime() - a.getTime()) / 86400000)
    return diff
  }, [order])

  const fillInvoiceForm = (row, divs = divisions) => {
    const work = (row.description || row.project_name || '').trim()
    const subject = work && !/^(submission|supply)/i.test(work)
      ? `Submission of first and final bill for post facto formal order for ${work}`
      : work
    const divisionBits = [row.division_name, row.work_location].filter(Boolean).join(', ')
    const siteBits = [row.supply_name || row.substation_name, row.work_location, row.division_name].filter(Boolean).join(', ')
    const div = (divs || []).find((d) => String(d.id) === String(row.division_id)) || null
    const supply = div?.supplies?.find((s) => String(s.id) === String(row.supply_id)) || null
    const substation = div?.substations?.find((s) => String(s.id) === String(row.substation_id)) || null
    const site = supply || substation
    setBillDivisionId(row.division_id ? String(row.division_id) : '')
    setShipSupplyId(row.supply_id ? String(row.supply_id) : '')
    setInvoiceForm({
      invoice_date: todayISO(),
      subject,
      loi_number: '',
      loi_date: '',
      memo_date: '',
      bill_to_org: div ? (div.name || '') : (row.division_name || ''),
      bill_to_address: div ? (div.location || '') : divisionBits,
      bill_to_email: div ? (div.email || '') : '',
      bill_to_phone: div ? (div.phone || '') : '',
      ship_to_org: site ? (site.name || '') : (row.supply_name || row.substation_name || ''),
      ship_to_address: site ? (site.address || '') : siteBits,
      ship_to_email: site?.email || '',
      ship_to_phone: site?.phone || '',
      way_bill_no: '',
      way_bill_date: '',
      challan_no: '',
      challan_date: '',
    })
  }

  const loadInvoices = async (orderId) => {
    const rows = await api.get(`/orders/${orderId}/invoices`)
    setInvoices(rows)
  }

  const clearOrder = () => {
    setOrder(null)
    setInvoices([])
    setInvoiceDraft(null)
    setLoadError('')
  }

  const loadOrder = async (id) => {
    if (!id) {
      clearOrder()
      setLoadError('Select an existing order number. Order details cannot be typed here.')
      return
    }
    const match = orders.find((o) => String(o.id) === String(id))
    if (!match) {
      clearOrder()
      setLoadError('Choose an order from the list. New order numbers cannot be typed here.')
      return
    }
    setBusy('load')
    setLoadError('')
    try {
      const row = await api.get(`/orders/${id}`)
      setOrder(row)
      setSelectedId(String(row.id))
      fillInvoiceForm(row, divisions)
      await loadInvoices(row.id)
    } catch (e) {
      clearOrder()
      setLoadError(e.message || 'Order not found.')
    } finally {
      setBusy('')
    }
  }

  const selectOrder = (id) => {
    setSelectedId(id)
    if (id) loadOrder(id)
    else clearOrder()
  }

  const closePreview = () => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = ''
    }
    setPreview(null)
  }

  const previewDoc = async (doc) => {
    if (!order) return
    setBusy(`preview-${doc.key}`)
    try {
      const blob = await fetchBillPdf(doc.path(order.id))
      const url = URL.createObjectURL(blob)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = url
      setPreview({ title: doc.title, url, doc })
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  const downloadDoc = async (doc) => {
    if (!order) return
    setBusy(doc.key)
    try {
      if (doc.key === 'mb') {
        const res = await api.blob(`/orders/${order.id}/mb-bill/download?format=pdf&paper=yellow`)
        const blob = await res.blob()
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `MB_Bill_${(order.order_number || `order-${order.id}`).replace(/[^\w.-]+/g, '-')}.pdf`
        document.body.appendChild(a)
        a.click()
        a.remove()
        setTimeout(() => URL.revokeObjectURL(url), 4000)
      } else {
        await doc.run(order.id, order.order_number)
      }
      toast.success(`${doc.title} downloaded`)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  const previewInvoice = async () => {
    if (!order) return
    setBusy('preview-invoice')
    try {
      const blob = await fetchBillPdf(`/orders/${order.id}/invoices/preview?pdf=1`, {
        method: 'POST',
        body: invoiceForm,
      })
      const url = URL.createObjectURL(blob)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = url
      setPreview({ title: 'GST Tax Invoice draft', url, invoiceDraft: true })
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  const issueInvoice = async () => {
    if (!order) return
    setBusy('issue-invoice')
    try {
      const row = await api.post(`/orders/${order.id}/invoices`, invoiceForm)
      setInvoices((prev) => [row, ...prev])
      setInvoiceDraft(row)
      toast.success(`Invoice ${row.invoice_number} issued`)
      await downloadTaxInvoicePdf(row.id, row.invoice_number)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  const previewIssued = async (row) => {
    setBusy(`preview-inv-${row.id}`)
    try {
      const blob = await fetchBillPdf(`/invoices/${row.id}/download`)
      const url = URL.createObjectURL(blob)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = url
      setPreview({ title: row.invoice_number, url, invoiceRow: row })
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  const downloadIssued = async (row) => {
    setBusy(`inv-${row.id}`)
    try {
      await downloadTaxInvoicePdf(row.id, row.invoice_number)
      toast.success(`${row.invoice_number} downloaded`)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Generate Bill</h1>
          <p>Select an existing order and download official WBSEDCL bill documents.</p>
        </div>
      </div>

      <Card>
        <div className="card-head"><h3>Order selection</h3></div>
        <div className="card-body">
          <div className="ob-combo" ref={comboRef}>
            <label className="field-label" htmlFor="ob-order-search">Search existing order</label>
            <div className={`ob-combo-box ${comboOpen ? 'open' : ''}`}>
              <Search size={16} />
              <input
                id="ob-order-search"
                role="combobox"
                aria-expanded={comboOpen}
                aria-controls="ob-order-listbox"
                aria-autocomplete="list"
                aria-activedescendant={comboIndex >= 0 ? `ob-order-opt-${comboIndex}` : undefined}
                value={comboDisplay}
                onChange={(e) => onComboChange(e.target.value)}
                onFocus={(e) => {
                  if (selectedOrder && query === selectedOrder.order_number) e.target.select()
                  setComboOpen(true)
                }}
                onKeyDown={onComboKeyDown}
                placeholder="Search by Order No. or P.O. No."
                autoComplete="off"
                disabled={loading || busy === 'load'}
              />
              {(selectedId || query) ? (
                <button type="button" className="ob-combo-clear" onClick={clearSelection}
                  aria-label="Clear order selection" title="Clear">
                  <X size={15} />
                </button>
              ) : (
                <ChevronDown size={15} className="ob-combo-caret" />
              )}
            </div>
            {comboOpen && (
              <div className="ob-combo-list" id="ob-order-listbox" role="listbox">
                {loading ? (
                  <div className="ob-combo-empty"><Spinner size={14} /> Loading orders...</div>
                ) : suggestions.length === 0 ? (
                  <div className="ob-combo-empty">No matching order found.</div>
                ) : suggestions.map((o, idx) => (
                  <button
                    type="button"
                    key={o.id}
                    id={`ob-order-opt-${idx}`}
                    role="option"
                    aria-selected={String(o.id) === String(selectedId)}
                    className={`ob-combo-opt ${idx === comboIndex ? 'active' : ''} ${String(o.id) === String(selectedId) ? 'selected' : ''}`}
                    onMouseEnter={() => setComboIndex(idx)}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => pickOrder(o)}
                  >
                    <span className="ob-combo-opt-main">
                      <strong className="mono">{o.order_number}</strong>
                      {o.division_name ? <small>{o.division_name}</small> : null}
                    </span>
                    <span className="ob-combo-opt-po">
                      {o.po_number ? `PO: ${o.po_number}` : 'No P.O. No.'}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
          {loadError && <div className="alert alert-danger mt-16">{loadError}</div>}
          <p className="small muted" style={{ marginTop: 12 }}>
            Only orders already in the register can be selected. <Link className="btn-link" to="/orders">Go to Work Orders</Link>
          </p>
        </div>
      </Card>

      {!order && !loading && (
        <div className="mt-16">
          <Empty title="No order loaded" message={orders.length ? 'Search and select an order above to preview its summary.' : 'Create a work order first. Bills cannot be generated by typing order fields here.'} />
        </div>
      )}

      {order && (
        <>
          <Card className="mt-16">
            <div className="card-head os-head">
              <div className="os-head-id">
                <span className="os-orderno"><FileText size={15} /> {order.order_number || 'Unnumbered order'}</span>
                <span className="os-readonly"><Lock size={12} /> Read-only</span>
                {order.division_name ? <span className="os-divtag">{order.division_name}</span> : null}
              </div>
              <Link className="btn btn-ghost btn-sm" to={`/orders/${order.id}`}>
                View Order <ArrowRight size={14} />
              </Link>
            </div>
            <div className="card-body os-body">
              <div className="os-metrics">
                {[
                  { key: 'po_number', label: 'P.O. Number', value: order.po_number, icon: Hash, copy: true },
                  { key: 'project_id', label: 'Project ID', value: order.project_id, icon: Hash, copy: true },
                  { key: 'vendor_code', label: 'Vendor Code', value: order.vendor_code, icon: Building2, copy: true },
                  { key: 'division', label: 'Division', value: order.division_name, icon: Building2, copy: true },
                ].map((item) => (
                  <div className="os-metric" key={item.key}>
                    <span className="os-metric-icon"><item.icon size={15} /></span>
                    <div className="os-metric-text">
                      <span className="os-metric-label">{item.label}</span>
                      <span className="os-metric-value mono">{item.value || '—'}</span>
                    </div>
                    {item.copy && item.value ? (
                      <button
                        type="button"
                        className={`os-copy ${copiedKey === item.key ? 'copied' : ''}`}
                        onClick={() => copyField(item.key, item.value)}
                        aria-label={`Copy ${item.label}`}
                        title={copiedKey === item.key ? 'Copied' : `Copy ${item.label}`}
                      >
                        {copiedKey === item.key ? <Check size={14} /> : <Copy size={14} />}
                        {copiedKey === item.key ? <span>Copied</span> : null}
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>

              <div className="os-meta-row">
                <div className="os-timeline">
                  <div className="os-timeline-head">
                    <span><CalendarClock size={14} /> Commencement</span>
                    <span><CalendarClock size={14} /> Completion</span>
                  </div>
                  <div className="os-timeline-track">
                    <strong>{fmtDate(order.due_date || order.commencement_date)}</strong>
                    <ArrowRight size={15} />
                    <strong>{fmtDate(order.completion_date)}</strong>
                    {durationDays !== null ? (
                      <span className="os-duration">
                        {durationDays === 0 ? 'Same day' : `${durationDays} day${durationDays === 1 ? '' : 's'}`}
                      </span>
                    ) : null}
                  </div>
                </div>
                <div className="os-pairs">
                  <div className="os-pair">
                    <span><User size={14} /> Contractor / Vendor</span>
                    <strong>{order.contractor_name || '—'}</strong>
                  </div>
                  <div className="os-pair">
                    <span><MapPin size={14} /> Working Location</span>
                    <strong>{order.work_location || '—'}</strong>
                  </div>
                </div>
              </div>

              <div className="os-desc">
                <span>Work Description</span>
                <p>{order.description || order.project_name || '—'}</p>
              </div>
            </div>
          </Card>

          <Card className="mt-16">
            <div className="card-head">
              <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
                <Receipt size={17} style={{ color: 'var(--primary-2)' }} />
                <div>
                  <h3>GST Tax Invoice</h3>
                  <p>Sequential invoice number, GST-compliant A4, stored permanently after issue</p>
                </div>
              </div>
              {invoiceDraft?.id && invoiceDraft?.invoice_number ? (
                <span className="small muted">Last issued {invoiceDraft.invoice_number}</span>
              ) : null}
            </div>
            <div className="card-body">
              <p className="small muted" style={{ marginBottom: 12 }}>
                Receiver, PO, commencement and line items come from this order. Supplier and bank details come from Settings. Invoice numbers are allocated only when issued and are never reused.
              </p>
              <div className="form-grid">
                <Field label="Invoice date" required>
                  <input type="date" className="input" value={invoiceForm.invoice_date} onChange={(e) => setInv('invoice_date', e.target.value)} />
                </Field>
                <Field label="LOI No.">
                  <input className="input" value={invoiceForm.loi_number} onChange={(e) => setInv('loi_number', e.target.value)} />
                </Field>
                <Field label="LOI Date">
                  <input type="date" className="input" value={invoiceForm.loi_date} onChange={(e) => setInv('loi_date', e.target.value)} />
                </Field>
                <Field label="Memo Date">
                  <input type="date" className="input" value={invoiceForm.memo_date} onChange={(e) => setInv('memo_date', e.target.value)} />
                </Field>
                <Field label="Way Bill No.">
                  <input className="input" value={invoiceForm.way_bill_no} onChange={(e) => setInv('way_bill_no', e.target.value)} placeholder="Optional" />
                </Field>
                <Field label="Way Bill Date">
                  <input type="date" className="input" value={invoiceForm.way_bill_date} onChange={(e) => setInv('way_bill_date', e.target.value)} />
                </Field>
                <Field label="Challan No.">
                  <input className="input" value={invoiceForm.challan_no} onChange={(e) => setInv('challan_no', e.target.value)} placeholder="Optional" />
                </Field>
                <Field label="Challan Date">
                  <input type="date" className="input" value={invoiceForm.challan_date} onChange={(e) => setInv('challan_date', e.target.value)} />
                </Field>
                <Field label="Subject" className="span-2">
                  <textarea className="textarea" style={{ minHeight: 56 }} value={invoiceForm.subject} onChange={(e) => setInv('subject', e.target.value)} />
                </Field>
                <Field label="Bill to division" hint="Auto-fills Bill To address from the division's saved location">
                  <select className="select" value={billDivisionId}
                    onChange={(e) => applyBillDivision(e.target.value)}>
                    <option value="">Select division</option>
                    {divisions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </Field>
                <Field label="Ship to supply" hint="Auto-fills Ship To address from the supply's saved address">
                  <select className="select" value={shipSupplyId}
                    disabled={!billDivision || !(billDivision.supplies || []).length}
                    onChange={(e) => applyShipSupply(e.target.value)}>
                    <option value="">{(billDivision?.supplies || []).length ? 'Select supply' : 'Select a division with supplies'}</option>
                    {(billDivision?.supplies || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </Field>
              </div>
              <div className="bill-card-actions">
                <button type="button" className="btn btn-ghost" onClick={previewInvoice} disabled={!!busy}>
                  {busy === 'preview-invoice' ? <Spinner size={15} /> : <Eye size={15} />} Preview draft
                </button>
                <button type="button" className="btn btn-primary" onClick={issueInvoice} disabled={!!busy}>
                  {busy === 'issue-invoice' ? <Spinner size={15} /> : <Receipt size={15} />} Issue invoice
                </button>
              </div>
            </div>
          </Card>

          <Card className="mt-16 issued-invoices-card">
            <div className="card-head"><h3>Issued invoices</h3><span className="small muted">{invoices.length ? `${invoices.length} stored` : 'None yet'}</span></div>
            <div className="card-body" style={{ padding: invoices.length ? 0 : undefined }}>
              {invoices.length ? (
                <div className="table-wrap issued-invoices-scroll">
                  <table className="data compact">
                    <thead>
                      <tr>
                        <th>Invoice No.</th>
                        <th>Date</th>
                        <th className="num">Taxable</th>
                        <th className="num">GST</th>
                        <th className="num">Total</th>
                        <th>Status</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      {invoices.map((row) => (
                        <tr key={row.id}>
                          <td><strong className="mono">{row.invoice_number}</strong></td>
                          <td className="nowrap">{fmtDate(row.invoice_date)}</td>
                          <td className="num">{inr2(row.taxable_amount)}</td>
                          <td className="num">{inr2((row.cgst_amount || 0) + (row.sgst_amount || 0) + (row.igst_amount || 0))}</td>
                          <td className="num">{inr2(row.grand_total)}</td>
                          <td>{row.status || 'issued'}</td>
                          <td>
                            <div className="bill-card-actions" style={{ marginTop: 0 }}>
                              <button className="btn btn-ghost" onClick={() => previewIssued(row)} disabled={!!busy}>
                                {busy === `preview-inv-${row.id}` ? <Spinner size={15} /> : <Eye size={15} />}
                              </button>
                              <button className="btn btn-ghost" onClick={() => downloadIssued(row)} disabled={!!busy}>
                                {busy === `inv-${row.id}` ? <Spinner size={15} /> : <Download size={15} />}
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="issued-invoices-empty">
                  <span className="empty-icon-sm"><Receipt size={20} /></span>
                  <p><strong>No invoices issued</strong> <span className="muted"> — Preview a draft, then issue to allocate a permanent invoice number.</span></p>
                </div>
              )}
            </div>
          </Card>

          <div className="grid-3 mt-16">
            {DOCUMENTS.map((doc) => {
              const isMb = doc.key === 'mb'
              const isMcs = doc.key === 'mcs'
              const isWorkspace = isMb || isMcs
              const openWorkspace = () => {
                if (isMb) setMbWorkspaceOpen(true)
                else if (isMcs) setMcsWorkspaceOpen(true)
              }
              return (
                <Card
                  key={doc.key}
                  className={isWorkspace ? 'mb-bill-card' : ''}
                  role={isWorkspace ? 'button' : undefined}
                  tabIndex={isWorkspace ? 0 : undefined}
                  onClick={isWorkspace ? openWorkspace : undefined}
                  onKeyDown={isWorkspace ? (e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      openWorkspace()
                    }
                  } : undefined}
                >
                  <div className="card-body">
                    <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
                      <span className="stat-icon" style={{ width: 38, height: 38, flexBasis: 38 }}>
                        {doc.key === 'mcs' ? <FileSpreadsheet size={18} /> : <FileText size={18} />}
                      </span>
                      <div style={{ minWidth: 0 }}>
                        <h3 style={{ fontSize: 15 }}>{doc.title}</h3>
                        <p className="small muted" style={{ marginTop: 4, lineHeight: 1.45 }}>{doc.desc}</p>
                      </div>
                    </div>
                    <div
                      className="bill-card-actions"
                      onClick={isWorkspace ? (e) => e.stopPropagation() : undefined}
                      onKeyDown={isWorkspace ? (e) => e.stopPropagation() : undefined}
                    >
                      {isWorkspace ? (
                        <>
                          <button
                            className="btn btn-ghost"
                            onClick={async () => {
                              setBusy(`preview-${doc.key}`)
                              try {
                                const path = isMb
                                  ? `/orders/${order.id}/mb-bill/download?format=pdf&paper=yellow`
                                  : `/orders/${order.id}/download-mcs`
                                const blob = await fetchBillPdf(path)
                                const url = URL.createObjectURL(blob)
                                if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
                                previewUrlRef.current = url
                                setPreview({ title: doc.title, url, doc })
                              } catch (e) {
                                toast.error(e.message)
                              } finally {
                                setBusy('')
                              }
                            }}
                            disabled={!!busy}
                          >
                            {busy === `preview-${doc.key}` ? <Spinner size={15} /> : <Eye size={15} />} Preview
                          </button>
                          <button
                            className="btn btn-primary"
                            onClick={async () => {
                              setBusy(doc.key)
                              try {
                                const path = isMb
                                  ? `/orders/${order.id}/mb-bill/download?format=pdf&paper=yellow`
                                  : `/orders/${order.id}/download-mcs`
                                const res = await api.blob(path)
                                const blob = await res.blob()
                                const url = URL.createObjectURL(blob)
                                const a = document.createElement('a')
                                a.href = url
                                const prefix = isMb ? 'MB_Bill' : 'MCS'
                                a.download = `${prefix}_${(order.order_number || `order-${order.id}`).replace(/[^\w.-]+/g, '-')}.pdf`
                                document.body.appendChild(a)
                                a.click()
                                a.remove()
                                setTimeout(() => URL.revokeObjectURL(url), 4000)
                                toast.success(`${doc.title} downloaded`)
                              } catch (e) {
                                toast.error(e.message)
                              } finally {
                                setBusy('')
                              }
                            }}
                            disabled={!!busy}
                          >
                            {busy === doc.key ? <Spinner size={15} /> : <Download size={15} />} Download PDF
                          </button>
                        </>
                      ) : (
                        <>
                          <button className="btn btn-ghost" onClick={() => previewDoc(doc)} disabled={!!busy}>
                            {busy === `preview-${doc.key}` ? <Spinner size={15} /> : <Eye size={15} />} Preview
                          </button>
                          {doc.key === 'smb' ? (
                            <button className="btn btn-ghost" onClick={() => setSmbEditorOpen(true)} disabled={!!busy}>
                              <Pencil size={15} /> Edit
                            </button>
                          ) : null}
                          {doc.key === 'abstract' ? (
                            <button className="btn btn-ghost" onClick={() => { setAbstractFromPreview(false); setAbstractEditorOpen(true) }} disabled={!!busy}>
                              <Pencil size={15} /> Edit
                            </button>
                          ) : null}
                          {doc.key === 'declaration' ? (
                            <button className="btn btn-ghost" onClick={() => { setDeclarationFromPreview(false); setDeclarationEditorOpen(true) }} disabled={!!busy}>
                              <Pencil size={15} /> Edit
                            </button>
                          ) : null}
                          {doc.key === 'certificate' ? (
                            <button className="btn btn-ghost" onClick={() => { setCertificateFromPreview(false); setCertificateEditorOpen(true) }} disabled={!!busy}>
                              <Pencil size={15} /> Edit
                            </button>
                          ) : null}
                          {doc.key === 'details' ? (
                            <button className="btn btn-ghost" onClick={() => { setMeasurementFromPreview(false); setMeasurementEditorOpen(true) }} disabled={!!busy}>
                              <Pencil size={15} /> Edit signatures
                            </button>
                          ) : null}
                          <button className="btn btn-primary" onClick={() => downloadDoc(doc)} disabled={!!busy}>
                            {busy === doc.key ? <Spinner size={15} /> : <Download size={15} />} Download PDF
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </Card>
              )
            })}
          </div>


        </>
      )}

      <Modal
        open={!!preview}
        onClose={closePreview}
        title={preview ? `${preview.title} preview` : 'Preview'}
        subtitle={order?.order_number || ''}
        size="xl"
        className={`bill-preview-modal ${preview?.doc?.key === 'mcs' ? 'mcs-preview-modal' : ''} ${preview?.doc?.key === 'smb' ? 'smb-preview-modal' : ''} ${preview?.doc?.key === 'abstract' ? 'abstract-preview-modal' : ''} ${['declaration', 'certificate', 'details'].includes(preview?.doc?.key) ? 'smb-preview-modal' : ''}`.trim()}
        footer={preview ? (
          <>
            <button className="btn btn-ghost" onClick={closePreview}>Close</button>
            {preview.doc ? (
              <>
                {preview.doc.key === 'smb' ? (
                  <button className="btn btn-ghost" onClick={() => { closePreview(); setSmbEditorOpen(true) }} disabled={!!busy}>
                    <Pencil size={15} /> Edit
                  </button>
                ) : null}
                {preview.doc.key === 'abstract' ? (
                  <button className="btn btn-ghost" onClick={() => { setAbstractFromPreview(true); setAbstractEditorOpen(true) }} disabled={!!busy}>
                    <Pencil size={15} /> Edit
                  </button>
                ) : null}
                {preview.doc.key === 'declaration' ? (
                  <button className="btn btn-ghost" onClick={() => { setDeclarationFromPreview(true); setDeclarationEditorOpen(true) }} disabled={!!busy}>
                    <Pencil size={15} /> Edit
                  </button>
                ) : null}
                {preview.doc.key === 'certificate' ? (
                  <button className="btn btn-ghost" onClick={() => { setCertificateFromPreview(true); setCertificateEditorOpen(true) }} disabled={!!busy}>
                    <Pencil size={15} /> Edit
                  </button>
                ) : null}
                {preview.doc.key === 'details' ? (
                  <button className="btn btn-ghost" onClick={() => { setMeasurementFromPreview(true); setMeasurementEditorOpen(true) }} disabled={!!busy}>
                    <Pencil size={15} /> Edit signatures
                  </button>
                ) : null}
                <button className="btn btn-primary" onClick={() => downloadDoc(preview.doc)} disabled={!!busy}>
                  {busy === preview.doc.key ? <Spinner size={15} /> : <Download size={15} />} Download PDF
                </button>
              </>
            ) : preview.invoiceRow ? (
              <button type="button" className="btn btn-primary" onClick={() => downloadIssued(preview.invoiceRow)} disabled={!!busy}>
                {busy === `inv-${preview.invoiceRow.id}` ? <Spinner size={15} /> : <Download size={15} />} Download PDF
              </button>
            ) : preview.invoiceDraft ? (
              <span className="small muted">Draft only. Invoice number is allotted when you click Issue invoice.</span>
            ) : null}
          </>
        ) : null}
      >
        {preview?.url ? (
          <iframe className={`bill-preview-frame ${preview?.doc?.key === 'mcs' ? 'mcs-preview-frame' : ''} ${preview?.doc?.key === 'smb' ? 'smb-preview-frame' : ''} ${preview?.doc?.key === 'abstract' ? 'abstract-preview-frame' : ''} ${['declaration', 'certificate', 'details'].includes(preview?.doc?.key) ? 'smb-preview-frame' : ''}`.trim()} title={`${preview.title} preview`} src={preview.url} />
        ) : null}
      </Modal>

      {mbWorkspaceOpen && order ? (
        <MbBillWorkspace
          orderId={order.id}
          orderNumber={order.order_number}
          onClose={() => setMbWorkspaceOpen(false)}
        />
      ) : null}

      {mcsWorkspaceOpen && order ? (
        <McsBillWorkspace
          orderId={order.id}
          orderNumber={order.order_number}
          onClose={() => setMcsWorkspaceOpen(false)}
        />
      ) : null}

      {smbEditorOpen && order ? (
        <SmbEditorModal
          orderId={order.id}
          orderNumber={order.order_number}
          onClose={() => setSmbEditorOpen(false)}
        />
      ) : null}

      {abstractEditorOpen && order ? (
        <AbstractEditorModal
          orderId={order.id}
          orderNumber={order.order_number}
          resumePreview={abstractFromPreview}
          onSaved={async () => {
            if (!abstractFromPreview || !preview?.doc) return
            try {
              const blob = await fetchBillPdf(preview.doc.path(order.id))
              const url = URL.createObjectURL(blob)
              if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
              previewUrlRef.current = url
              setPreview((prev) => (prev ? { ...prev, url } : prev))
            } catch (e) {
              toast.error(e.message)
            }
          }}
          onClose={() => { setAbstractEditorOpen(false); setAbstractFromPreview(false) }}
        />
      ) : null}

      {declarationEditorOpen && order ? (
        <DeclarationEditorModal
          orderId={order.id}
          orderNumber={order.order_number}
          resumePreview={declarationFromPreview}
          onSaved={async () => {
            if (!declarationFromPreview || !preview?.doc) return
            try {
              const blob = await fetchBillPdf(preview.doc.path(order.id))
              const url = URL.createObjectURL(blob)
              if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
              previewUrlRef.current = url
              setPreview((prev) => (prev ? { ...prev, url } : prev))
            } catch (e) {
              toast.error(e.message)
            }
          }}
          onClose={() => { setDeclarationEditorOpen(false); setDeclarationFromPreview(false) }}
        />
      ) : null}

      {certificateEditorOpen && order ? (
        <CertificateEditorModal
          orderId={order.id}
          orderNumber={order.order_number}
          resumePreview={certificateFromPreview}
          onSaved={async () => {
            if (!certificateFromPreview || !preview?.doc) return
            try {
              const blob = await fetchBillPdf(preview.doc.path(order.id))
              const url = URL.createObjectURL(blob)
              if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
              previewUrlRef.current = url
              setPreview((prev) => (prev ? { ...prev, url } : prev))
            } catch (e) {
              toast.error(e.message)
            }
          }}
          onClose={() => { setCertificateEditorOpen(false); setCertificateFromPreview(false) }}
        />
      ) : null}

      {measurementEditorOpen && order ? (
        <MeasurementEditorModal
          orderId={order.id}
          orderNumber={order.order_number}
          resumePreview={measurementFromPreview}
          onSaved={async () => {
            if (!measurementFromPreview || !preview?.doc) return
            try {
              const blob = await fetchBillPdf(preview.doc.path(order.id))
              const url = URL.createObjectURL(blob)
              if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
              previewUrlRef.current = url
              setPreview((prev) => (prev ? { ...prev, url } : prev))
            } catch (e) {
              toast.error(e.message)
            }
          }}
          onClose={() => { setMeasurementEditorOpen(false); setMeasurementFromPreview(false) }}
        />
      ) : null}
    </>
  )
}
