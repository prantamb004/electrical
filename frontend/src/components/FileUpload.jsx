import { useRef, useState } from 'react'
import { UploadCloud, Loader2 } from 'lucide-react'
import { api } from '../api'
import { useToast } from './Toast'

export default function FileUpload({ assignmentId, orderId, divisionId, labourerId, expenseId, advanceId, categories = [], onUploaded }) {
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [category, setCategory] = useState(categories[0] || 'Other')
  const inputRef = useRef(null)
  const toast = useToast()

  const upload = async (files) => {
    if (!files?.length) return
    setBusy(true)
    let ok = 0
    for (const file of files) {
      if (file.size > 10 * 1024 * 1024) {
        toast.error(`${file.name} exceeds the 10 MB limit`)
        continue
      }
      const ext = file.name.split('.').pop()?.toLowerCase()
      if (!['png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf', 'xlsx', 'xls'].includes(ext)) {
        toast.error(`${file.name}: only images, PDF and Excel (.xlsx, .xls) are allowed`)
        continue
      }
      const fd = new FormData()
      fd.append('file', file)
      fd.append('category', category)
      if (assignmentId) fd.append('assignment_id', assignmentId)
      if (orderId) fd.append('order_id', orderId)
      if (divisionId) fd.append('division_id', divisionId)
      if (labourerId) fd.append('labourer_id', labourerId)
      if (expenseId) fd.append('expense_id', expenseId)
      if (advanceId) fd.append('advance_id', advanceId)
      try {
        await api.upload('/attachments', fd)
        ok += 1
      } catch (e) {
        toast.error(`${file.name}: ${e.message}`)
      }
    }
    setBusy(false)
    if (ok) {
      toast.success(`${ok} file${ok > 1 ? 's' : ''} uploaded`)
      onUploaded?.()
    }
    if (inputRef.current) inputRef.current.value = ''
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div className="flex-between">
        <div>
          <strong style={{ fontSize: 13.5 }}>Upload documents</strong>
          <div className="small muted">Images, PDF and Excel (.xlsx, .xls) · max 10 MB each</div>
        </div>
        <select className="select" style={{ width: 200, height: 34 }} value={category} onChange={(e) => setCategory(e.target.value)}>
          {(categories.length ? categories : ['Other']).map((c) => <option key={c}>{c}</option>)}
        </select>
      </div>
      <div
        className={`dropzone ${dragging ? 'drag' : ''}`}
        onClick={() => !busy && inputRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); upload(e.dataTransfer.files) }}
      >
        {busy ? <Loader2 size={22} className="spin" style={{ color: 'var(--primary-2)' }} /> : <UploadCloud size={22} />}
        <p>{busy ? 'Uploading files...' : 'Click to upload or drag and drop'}</p>
        <small>Attachments are linked to this record and stored securely</small>
      </div>
      <input ref={inputRef} type="file" multiple accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.xlsx,.xls"
        style={{ display: 'none' }} onChange={(e) => upload(e.target.files)} />
    </div>
  )
}
