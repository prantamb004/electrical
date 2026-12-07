import { useEffect, useMemo, useRef, useState } from 'react'
import { FileText, Download, Search, FileSpreadsheet, Eye, Receipt } from 'lucide-react'
import {
  api,
  fetchBillPdf,
  downloadMbBillPdf,
  downloadMcsPdf,
  downloadSmbPdf,
  downloadAbstractPdf,
  downloadCertificatePdf,
  downloadDetailsOfMeasurementPdf,
  downloadTaxInvoicePdf,
} from '../api'
import { useToast } from '../components/Toast'
import { Card, Field, Spinner, Empty, Modal } from '../components/ui'
import { fmtDate, inr2, todayISO } from '../utils'

const DOCUMENTS = [
  {
    key: 'mb',
    title: 'MB Bill',
    desc: 'Fills the admin-uploaded original MB Bill form with this order’s data, keeping the exact layout.',
    path: (id) => `/orders/${id}/download-mb-bill`,
    run: downloadMbBillPdf,
  },
  {
    key: 'mcs',
    title: 'MCS Bill',
    desc: 'Material Consumption Statement from store issues and returns.',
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
    desc: 'PO item list with final PO quantity and measured quantity.',
    path: (id) => `/orders/${id}/download-details-of-measurement`,
    run: downloadDetailsOfMeasurementPdf,
  },
]

export default function GenerateBill() {
  const toast = useToast()
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [order, setOrder] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [busy, setBusy] = useState('')
  const [measureDate, setMeasureDate] = useState('')
  const [measuredBy, setMeasuredBy] = useState('')
  const [savingMeasure, setSavingMeasure] = useState(false)
  const [preview, setPreview] = useState(null)
  const previewUrlRef = useRef('')
  const [invoices, setInvoices] = useState([])
  const [invoiceForm, setInvoiceForm] = useState({
    invoice_date: todayISO(),
    subject: '',
    loi_number: '',
    loi_date: '',
    memo_date: '',
    bill_to_address: '',
    ship_to_address: '',
    ship_to_email: '',
    ship_to_phone: '',
  })
  const [invoiceDraft, setInvoiceDraft] = useState(null)

  const setInv = (k, v) => setInvoiceForm((s) => ({ ...s, [k]: v }))

  useEffect(() => {
    let cancelled = false
    api.get('/orders')
      .then(async (rows) => {
        if (cancelled) return
        setOrders(rows)
        if (rows.length === 1) {
          const row = await api.get(`/orders/${rows[0].id}`)
          if (cancelled) return
          setOrder(row)
          setSelectedId(String(row.id))
          setMeasureDate(row.measurement_date || '')
          setMeasuredBy(row.measured_by || '')
          fillInvoiceForm(row)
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

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase()
    const rows = !term
      ? orders
      : orders.filter((o) => `${o.order_number} ${o.contractor_name || ''} ${o.client_name || ''} ${o.vendor_code || ''} ${o.po_number || ''} ${o.project_id || ''}`.toLowerCase().includes(term))
    if (selectedId && !rows.some((o) => String(o.id) === String(selectedId))) {
      const current = orders.find((o) => String(o.id) === String(selectedId))
      if (current) return [current, ...rows]
    }
    return rows
  }, [orders, query, selectedId])

  const fillInvoiceForm = (row) => {
    const work = (row.description || row.project_name || '').trim()
    const subject = work && !/^(submission|supply)/i.test(work)
      ? `Submission of first and final bill for post facto formal order for ${work}`
      : work
    const divisionBits = [row.division_name, row.work_location].filter(Boolean).join(', ')
    const siteBits = [row.supply_name || row.substation_name, row.work_location, row.division_name].filter(Boolean).join(', ')
    setInvoiceForm({
      invoice_date: todayISO(),
      subject,
      loi_number: '',
      loi_date: '',
      memo_date: '',
      bill_to_address: divisionBits,
      ship_to_address: siteBits,
      ship_to_email: '',
      ship_to_phone: '',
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
    setMeasureDate('')
    setMeasuredBy('')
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
      setMeasureDate(row.measurement_date || '')
      setMeasuredBy(row.measured_by || '')
      fillInvoiceForm(row)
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

  const saveMeasurement = async () => {
    if (!order) return
    setSavingMeasure(true)
    try {
      const row = await api.put(`/orders/${order.id}`, {
        measurement_date: measureDate || '',
        measured_by: measuredBy,
      })
      setOrder({ ...order, measurement_date: row.measurement_date, measured_by: row.measured_by })
      toast.success('Measurement details saved')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setSavingMeasure(false)
    }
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
      await doc.run(order.id, order.order_number)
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
          <div className="form-grid">
            <Field label="Filter existing orders" className="span-2">
              <div className="search-box">
                <Search size={16} />
                <input value={query} onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter by order no., contractor, PO, project ID"
                  autoComplete="off" />
              </div>
            </Field>
            <Field label="Order No." required className="span-2" hint="Existing orders only. Details cannot be typed here.">
              <select className="select" value={selectedId} disabled={loading || busy === 'load'}
                onChange={(e) => selectOrder(e.target.value)}>
                <option value="">{loading ? 'Loading orders...' : orders.length ? 'Select order number' : 'No orders yet'}</option>
                {filtered.map((o) => (
                  <option key={o.id} value={o.id}>{o.order_number}</option>
                ))}
              </select>
            </Field>
          </div>
          {loadError && <div className="alert alert-danger mt-16">{loadError}</div>}
          <p className="small muted" style={{ marginTop: 12 }}>
            Bills can only be generated for an order already in the register. Create or edit orders under Work Orders.
          </p>
        </div>
      </Card>

      {!order && !loading && (
        <div className="mt-16">
          <Empty title="No order loaded" message={orders.length ? 'Choose an existing Order No. from the list. Order details cannot be typed here.' : 'Create a work order first. Bills cannot be generated by typing order fields here.'} />
        </div>
      )}

      {order && (
        <>
          <Card className="mt-16">
            <div className="card-head"><h3>Order summary</h3><span className="small muted">{order.order_number} · read-only</span></div>
            <div className="card-body">
              <div className="kv-grid">
                <div className="kv"><span className="kv-label">Order No.</span><span className="kv-value">{order.order_number || '—'}</span></div>
                <div className="kv"><span className="kv-label">Division</span><span className="kv-value">{order.division_name || '—'}</span></div>
                <div className="kv"><span className="kv-label">Project ID</span><span className="kv-value">{order.project_id || '—'}</span></div>
                <div className="kv"><span className="kv-label">PO Number</span><span className="kv-value">{order.po_number || '—'}</span></div>
                <div className="kv"><span className="kv-label">Contractor / Vendor</span><span className="kv-value">{order.contractor_name || '—'}</span></div>
                <div className="kv"><span className="kv-label">Vendor Code</span><span className="kv-value">{order.vendor_code || '—'}</span></div>
                <div className="kv"><span className="kv-label">Working Location</span><span className="kv-value">{order.work_location || '—'}</span></div>
                <div className="kv"><span className="kv-label">Commencement</span><span className="kv-value">{fmtDate(order.due_date || order.commencement_date)}</span></div>
                <div className="kv"><span className="kv-label">Completion</span><span className="kv-value">{fmtDate(order.completion_date)}</span></div>
                <div className="kv span-2"><span className="kv-label">Work Description</span><span className="kv-value">{order.description || order.project_name || '—'}</span></div>
              </div>
            </div>
          </Card>

          <Card className="mt-16">
            <div className="card-head"><h3>Measurement details for SMB</h3></div>
            <div className="card-body">
              <p className="small muted" style={{ marginBottom: 12 }}>Optional. Saved on this order and printed on the SMB. Leave blank if not recorded.</p>
              <div className="form-grid">
                <Field label="Date of Measurement">
                  <input type="date" className="input" value={measureDate} onChange={(e) => setMeasureDate(e.target.value)} />
                </Field>
                <Field label="Measurement Taken By">
                  <input className="input" value={measuredBy} onChange={(e) => setMeasuredBy(e.target.value)} placeholder="Name / designation" />
                </Field>
              </div>
              <button className="btn btn-ghost" style={{ marginTop: 12 }} onClick={saveMeasurement} disabled={savingMeasure}>
                {savingMeasure ? <Spinner size={15} /> : null} Save measurement details
              </button>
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
                <Field label="Subject" className="span-2">
                  <textarea className="textarea" style={{ minHeight: 56 }} value={invoiceForm.subject} onChange={(e) => setInv('subject', e.target.value)} />
                </Field>
                <Field label="Bill to address" className="span-2">
                  <textarea className="textarea" style={{ minHeight: 56 }} value={invoiceForm.bill_to_address} onChange={(e) => setInv('bill_to_address', e.target.value)} />
                </Field>
                <Field label="Ship to address" className="span-2">
                  <textarea className="textarea" style={{ minHeight: 56 }} value={invoiceForm.ship_to_address} onChange={(e) => setInv('ship_to_address', e.target.value)} />
                </Field>
                <Field label="Consignee email">
                  <input className="input" value={invoiceForm.ship_to_email} onChange={(e) => setInv('ship_to_email', e.target.value)} />
                </Field>
                <Field label="Consignee phone">
                  <input className="input" value={invoiceForm.ship_to_phone} onChange={(e) => setInv('ship_to_phone', e.target.value)} />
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

          <Card className="mt-16">
            <div className="card-head"><h3>Issued invoices</h3><span className="small muted">{invoices.length ? `${invoices.length} stored` : 'None yet'}</span></div>
            <div className="card-body" style={{ padding: invoices.length ? 0 : undefined }}>
              {invoices.length ? (
                <div className="table-wrap">
                  <table className="data">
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
                <Empty title="No invoices issued" message="Preview a draft, then issue to allocate a permanent invoice number." />
              )}
            </div>
          </Card>

          <div className="grid-3 mt-16">
            {DOCUMENTS.map((doc) => (
              <Card key={doc.key}>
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
                  <div className="bill-card-actions">
                    <button className="btn btn-ghost" onClick={() => previewDoc(doc)} disabled={!!busy}>
                      {busy === `preview-${doc.key}` ? <Spinner size={15} /> : <Eye size={15} />} Preview
                    </button>
                    <button className="btn btn-primary" onClick={() => downloadDoc(doc)} disabled={!!busy}>
                      {busy === doc.key ? <Spinner size={15} /> : <Download size={15} />} Download PDF
                    </button>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        </>
      )}

      <Modal
        open={!!preview}
        onClose={closePreview}
        title={preview ? `${preview.title} preview` : 'Preview'}
        subtitle={order?.order_number || ''}
        size="xl"
        className="bill-preview-modal"
        footer={preview ? (
          <>
            <button className="btn btn-ghost" onClick={closePreview}>Close</button>
            {preview.doc ? (
              <button className="btn btn-primary" onClick={() => downloadDoc(preview.doc)} disabled={!!busy}>
                {busy === preview.doc.key ? <Spinner size={15} /> : <Download size={15} />} Download PDF
              </button>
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
          <iframe className="bill-preview-frame" title={`${preview.title} preview`} src={preview.url} />
        ) : null}
      </Modal>
    </>
  )
}
