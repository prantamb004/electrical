export const TOKEN_KEY = 'sep_token'
export const DEFAULT_TIMEOUT_MS = 30000

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

async function request(path, { method = 'GET', body, headers = {}, raw = false, timeout = DEFAULT_TIMEOUT_MS, signal } = {}) {
  const token = getToken()
  const opts = { method, headers: { ...headers } }
  let clearTimer = null
  if (signal) {
    opts.signal = signal
  } else if (typeof AbortController !== 'undefined') {
    const controller = new AbortController()
    opts.signal = controller.signal
    if (timeout > 0) {
      const timer = setTimeout(() => controller.abort(), timeout)
      clearTimer = () => clearTimeout(timer)
    }
  }
  if (token) opts.headers.Authorization = `Bearer ${token}`
  if (body instanceof FormData) {
    opts.body = body
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(`/api${path}`, opts)
  } catch (err) {
    if (clearTimer) clearTimer()
    if (err && err.name === 'AbortError') {
      throw new ApiError('The request timed out. Please check the server and try again.', 0)
    }
    throw new ApiError('Unable to reach the server. Please check your connection.', 0)
  }
  if (clearTimer) clearTimer()
  if (res.status === 401 && !path.startsWith('/auth/login')) {
    clearToken()
    if (window.location.pathname !== '/login') {
      window.dispatchEvent(new CustomEvent('sep:session-expired'))
    }
    throw new ApiError('Your session has expired. Please sign in again.', 401)
  }
  if (raw) {
    if (!res.ok) {
      let msg = 'Request failed'
      try { msg = (await res.json()).error || msg } catch { /* ignore */ }
      throw new ApiError(msg, res.status)
    }
    return res
  }
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) {
    throw new ApiError((data && data.error) || `Request failed (${res.status})`, res.status)
  }
  return data
}

export const api = {
  get: (p, opts) => request(p, opts),
  post: (p, b, opts) => request(p, { method: 'POST', body: b, ...(opts || {}) }),
  put: (p, b, opts) => request(p, { method: 'PUT', body: b, ...(opts || {}) }),
  del: (p, opts) => request(p, { method: 'DELETE', ...(opts || {}) }),
  upload: (p, formData, opts) => request(p, { method: 'POST', body: formData, ...(opts || {}) }),
  blob: (p, opts = {}) => request(p, { raw: true, ...opts }),
}

export function fetchAuthedBlobUrl(path) {
  return api.blob(path).then((res) => res.blob()).then((blob) => URL.createObjectURL(blob))
}

export function downloadAttachment(id, filename) {
  return api.blob(`/attachments/${id}/download`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename || 'attachment'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function downloadReport(type, format, filters) {
  const params = new URLSearchParams({ type, format, ...filters })
  return api.blob(`/reports/export?${params}`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const stamp = new Date().toISOString().slice(0, 10)
    const ext = format === 'excel' ? 'xlsx' : 'pdf'
    if (type === 'consolidated-payroll') {
      const from = filters?.from_date || 'period'
      const to = filters?.to_date || 'period'
      a.download = `Consolidated_Payroll_Register_${from}_to_${to}.${ext}`
    } else {
      a.download = `${type}-${stamp}.${ext}`
    }
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function openAttachmentPreview(id) {
  return api.blob(`/attachments/${id}/preview`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    window.open(url, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  })
}

export function openReturnSlipPdf(orderId, returnId, downloadName) {
  return api.blob(`/orders/${orderId}/returns/${returnId}/pdf`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    if (downloadName) {
      const a = document.createElement('a')
      a.href = url
      a.download = downloadName
      document.body.appendChild(a)
      a.click()
      a.remove()
    } else {
      window.open(url, '_blank', 'noopener')
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  })
}

export function openOrderPdf(orderId) {
  return api.blob(`/orders/${orderId}/pdf`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    window.open(url, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  })
}

export function downloadAssignmentExport(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v) params.set(k, v) })
  const qs = params.toString()
  return api.blob(`/assignments/export${qs ? `?${qs}` : ''}`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const stamp = new Date().toISOString().slice(0, 10)
    const kind = (filters?.assignment_type || 'assignments').toLowerCase().replace(/\s+/g, '-')
    a.download = `${kind}-assignments-${stamp}.xlsx`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function downloadPayrollStatement(id, format) {
  return api.blob(`/payroll/settlements/${id}/statement?format=${format}`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `payroll.${format === 'excel' ? 'xlsx' : 'pdf'}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function downloadPayrollExport(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v) params.set(k, v) })
  const qs = params.toString()
  const format = filters?.format === 'pdf' ? 'pdf' : 'excel'
  return api.blob(`/payroll/export${qs ? `?${qs}` : ''}`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const from = filters?.from_date || filters?.month || 'period'
    const to = filters?.to_date || filters?.month || 'period'
    a.download = format === 'pdf'
      ? `Consolidated_Payroll_Register_${from}_to_${to}.pdf`
      : `Consolidated_Payroll_Register_${from}_to_${to}.xlsx`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function downloadPurchaseExport(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v) params.set(k, v) })
  const qs = params.toString()
  return api.blob(`/material-purchases/export${qs ? `?${qs}` : ''}`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const stamp = new Date().toISOString().slice(0, 10)
    a.download = `purchased-material-${stamp}.xlsx`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

export function downloadOrderPdf(orderId, filename) {
  return api.blob(`/orders/${orderId}/pdf`).then((res) => res.blob()).then((blob) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename || 'order-document.pdf'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}

function filenameFromDisposition(header, fallback) {
  if (!header) return fallback
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (star) {
    try { return decodeURIComponent(star[1].trim()) } catch { /* ignore */ }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header)
  if (plain) return plain[1].trim()
  return fallback
}

export function downloadOrdersRegister(filters, columns, format = 'excel') {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v) params.set(k, v) })
  if (columns && columns.length) params.set('columns', columns.join(','))
  params.set('format', format)
  const stamp = new Date().toISOString().slice(0, 10)
  const engine = format === 'csv' ? 'csv' : 'xlsx'
  const fallback = `Work_Orders_Register_${stamp}.${engine}`
  return api.blob(`/orders/export?${params.toString()}`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function downloadMaterialMovementReport(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v) params.set(k, v) })
  const qs = params.toString()
  const stamp = new Date().toISOString().slice(0, 10)
  const fallback = `Material_Movement_Report_${stamp}.xlsx`
  return api.blob(`/inventory-lots/export${qs ? `?${qs}` : ''}`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function downloadOrderMaterialExcel(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => { if (v !== '' && v != null) params.set(k, v) })
  const qs = params.toString()
  const stamp = new Date().toISOString().slice(0, 10)
  const fallback = `Order_Material_${stamp}.xlsx`
  return api.blob(`/order-materials/export${qs ? `?${qs}` : ''}`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function downloadMcsPdf(orderId, orderNumber) {
  const fallback = `MCS_${(orderNumber || `order-${orderId}`).replace(/[^\w.-]+/g, '-')}.pdf`
  return api.blob(`/orders/${orderId}/download-mcs`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function downloadMbBillPdf(orderId, orderNumber) {
  const fallback = `MB_Bill_${(orderNumber || `order-${orderId}`).replace(/[^\w.-]+/g, '-')}.pdf`
  return api.blob(`/orders/${orderId}/download-mb-bill`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function fetchBillPdf(path, options) {
  return api.blob(path, options).then((res) => res.blob()).then((blob) => (
    blob.type === 'application/pdf' ? blob : new Blob([blob], { type: 'application/pdf' })
  ))
}

export function downloadShutdownTemplatePdf(doc) {
  return api.blob('/templates/shutdown/download', { method: 'POST', body: { document: doc } }).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), 'Safety_Induction_Form.pdf')
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function downloadSavedShutdownFormPdf(id, doc) {
  return api.blob(`/templates/shutdown/forms/${id}/download`, { method: 'POST', body: { document: doc } }).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), 'Safety_Induction_Form.pdf')
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
      return { name, headers: res.headers }
    })
  })
}

function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 4000)
}

export function downloadShutdownRegister(filters) {
  const params = new URLSearchParams()
  Object.entries(filters || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') params.set(k, v)
  })
  const qs = params.toString()
  const format = filters?.format === 'pdf' ? 'pdf' : 'xlsx'
  return api.blob(`/shutdowns/export${qs ? `?${qs}` : ''}`).then((res) => res.blob().then((blob) => {
    const stamp = new Date().toISOString().slice(0, 10)
    saveBlob(blob, `Shutdown_Register_${stamp}.${format}`)
  }))
}

export function downloadShutdownRecordPdf(id) {
  return api.blob(`/shutdowns/${id}/pdf`).then((res) => res.blob().then((blob) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), `Safety_Induction_Form_${id}.pdf`)
    saveBlob(blob, name)
    return { name, headers: res.headers }
  }))
}

export function downloadShutdownTemplateLogged(doc, id) {
  return api.blob('/templates/shutdown/download', { method: 'POST', body: { document: doc, id: id || undefined } }).then((res) => res.blob().then((blob) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), 'Safety_Induction_Form.pdf')
    saveBlob(blob, name)
    return {
      name,
      headers: res.headers,
      shutdownId: res.headers.get('X-Shutdown-Id') || '',
      trackingId: res.headers.get('X-Shutdown-Tracking-Id') || '',
      status: res.headers.get('X-Shutdown-Status') || '',
    }
  }))
}

function downloadBillPdf(path, fallback) {
  return api.blob(path).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

function orderPdfName(prefix, orderId, orderNumber) {
  return `${prefix}_${(orderNumber || `order-${orderId}`).replace(/[^\w.-]+/g, '-')}.pdf`
}

export function downloadSmbPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-smb`, orderPdfName('SMB', orderId, orderNumber))
}

export function downloadAbstractPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-abstract`, orderPdfName('Abstract', orderId, orderNumber))
}

export function downloadDeclarationPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-declaration`, orderPdfName('Declaration', orderId, orderNumber))
}

export function downloadCertificatePdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-certificate`, orderPdfName('Certificate', orderId, orderNumber))
}

export function downloadGuaranteePdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-guarantee`, orderPdfName('Guarantee_Certificate', orderId, orderNumber))
}

export function downloadLabourDeclarationPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-labour-declaration`, orderPdfName('Labour_Declaration', orderId, orderNumber))
}

export function downloadCompletionReportPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-completion-report`, orderPdfName('Completion_Report', orderId, orderNumber))
}

export function downloadHandoverLetterPdf(orderId, orderNumber) {
  return downloadBillPdf(`/orders/${orderId}/download-handover-letter`, orderPdfName('Handover_Letter', orderId, orderNumber))
}

export function downloadDetailsOfMeasurementPdf(orderId, orderNumber) {
  return downloadBillPdf(
    `/orders/${orderId}/download-details-of-measurement`,
    orderPdfName('Details_of_Measurement', orderId, orderNumber),
  )
}

export function downloadTaxInvoicePdf(invoiceId, invoiceNumber) {
  return downloadBillPdf(
    `/invoices/${invoiceId}/download`,
    `Tax_Invoice_${(invoiceNumber || `invoice-${invoiceId}`).replace(/[^\w.-]+/g, '-')}.pdf`,
  )
}

export function downloadWorkOrderReport(orderId, orderNumber) {
  const stamp = new Date().toISOString().slice(0, 10)
  const fallback = `${(orderNumber || `order-${orderId}`).replace(/[^\w.-]+/g, '_')}_Work_Order_Report_${stamp}.xlsx`
  return api.blob(`/orders/${orderId}/export`).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallback)
    return res.blob().then((blob) => {
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = name
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 4000)
    })
  })
}

export function getBillingReadiness(orderId) {
  return api.get(`/orders/${orderId}/billing-readiness`)
}

export function fetchBillPackBlob(orderId, documents, timeout = 120000) {
  return api.blob(`/orders/${orderId}/bill-pack`, {
    method: 'POST',
    body: { documents },
    timeout,
  }).then((res) => {
    const name = filenameFromDisposition(res.headers.get('Content-Disposition'), `Bill_Pack_${orderId}.pdf`)
    return res.blob().then((blob) => ({
      blob: blob.type === 'application/pdf' ? blob : new Blob([blob], { type: 'application/pdf' }),
      name,
    }))
  })
}

export function downloadBillPack(orderId, documents) {
  return fetchBillPackBlob(orderId, documents).then(({ blob, name }) => {
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = name
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  })
}
