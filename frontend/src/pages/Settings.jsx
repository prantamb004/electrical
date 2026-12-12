import { useEffect, useRef, useState } from 'react'
import {
  Building2, Lock, Database, ShieldCheck, Save, History, AlertTriangle,
  User as UserIcon, CheckCircle2, ImagePlus, X, FileText, Eye, Plus, Minus,
} from 'lucide-react'
import { api, fetchAuthedBlobUrl } from '../api'
import { useAuth } from '../auth'
import { useSettings } from '../settings'
import { useToast } from '../components/Toast'
import { Card, Loading, Field, Spinner, Badge, Empty } from '../components/ui'
import { fmtDateTime } from '../utils'

export default function SettingsPage() {
  const { user, setUser } = useAuth()
  const { settings: live, save, apply } = useSettings()
  const toast = useToast()
  const [settings, setSettings] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [padBusy, setPadBusy] = useState(false)
  const [formError, setFormError] = useState('')
  const padInput = useRef(null)
  const padPreviewRef = useRef('')
  const [padPreview, setPadPreview] = useState('')
  const templateInput = useRef(null)
  const [templateBusy, setTemplateBusy] = useState(false)
  const [profile, setProfile] = useState({ full_name: user?.full_name || '', username: user?.username || '' })
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [passwords, setPasswords] = useState({ current_password: '', new_password: '', confirm: '' })
  const [pwBusy, setPwBusy] = useState(false)
  const [pwError, setPwError] = useState('')
  const [logs, setLogs] = useState([])

  useEffect(() => {
    setLoading(true)
    Promise.all([api.get('/settings'), api.get('/audit-logs')])
      .then(([s, l]) => { setSettings(s); setLogs(l) })
      .catch((e) => toast.error(e.message))
      .finally(() => setLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (live) setSettings((prev) => prev ? { ...prev, ...live } : live)
  }, [live])

  useEffect(() => {
    setProfile({ full_name: user?.full_name || '', username: user?.username || '' })
  }, [user])

  useEffect(() => {
    let cancelled = false
    const revoke = () => {
      if (padPreviewRef.current) {
        URL.revokeObjectURL(padPreviewRef.current)
        padPreviewRef.current = ''
      }
    }
    if (!settings?.company_pad_url) {
      revoke()
      setPadPreview('')
      return () => {
        cancelled = true
        revoke()
      }
    }
    fetchAuthedBlobUrl('/settings/company-pad')
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url)
          return
        }
        revoke()
        padPreviewRef.current = url
        setPadPreview(url)
      })
      .catch(() => {
        if (!cancelled) {
          revoke()
          setPadPreview('')
        }
      })
    return () => {
      cancelled = true
      revoke()
    }
  }, [settings?.company_pad, settings?.company_pad_url])

  const saveSettings = async () => {
    setFormError('')
    if (!(settings.company_name || '').trim()) { setFormError('Company name is required'); return }
    if (settings.company_email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(settings.company_email.trim())) {
      setFormError('Enter a valid company email'); return
    }
    const invalidPhone = phoneList.find((p) => p.trim() && !/^[+]?[\d\s-]{8,20}$/.test(p.trim()))
    if (invalidPhone) { setFormError(`Enter a valid phone number: ${invalidPhone.trim()}`); return }
    if (settings.gst_number && !/^[0-9A-Za-z]{15}$/.test(settings.gst_number.trim())) {
      setFormError('GST number must be 15 characters'); return
    }
    if (settings.company_pan && !/^[A-Za-z]{5}[0-9]{4}[A-Za-z]$/.test(settings.company_pan.trim())) {
      setFormError('PAN must be 10 characters in the form AAAAA9999A'); return
    }
    if (settings.bank_ifsc && !/^[A-Za-z]{4}0[A-Za-z0-9]{6}$/.test(settings.bank_ifsc.trim())) {
      setFormError('IFSC must be 11 characters'); return
    }
    setBusy(true)
    try {
      const cleanedPhones = phoneList.map((p) => p.trim()).filter(Boolean)
      const row = await save({ ...settings, company_phones: cleanedPhones, company_phone: cleanedPhones.join(', ') })
      setSettings(row)
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
      toast.success('Settings saved. Company details now apply across the portal.')
    } catch (e) { setFormError(e.message) } finally { setBusy(false) }
  }

  const saveProfile = async () => {
    setProfileError('')
    if (!profile.full_name.trim()) { setProfileError('Full name is required'); return }
    if (profile.username.trim().length < 3) { setProfileError('Username must be at least 3 characters'); return }
    setProfileBusy(true)
    try {
      const row = await api.put('/auth/profile', {
        full_name: profile.full_name.trim(),
        username: profile.username.trim(),
      })
      setUser(row)
      toast.success('Profile updated')
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
    } catch (e) { setProfileError(e.message) } finally { setProfileBusy(false) }
  }

  const changePassword = async () => {
    setPwError('')
    if (!passwords.current_password) { setPwError('Current password is required'); return }
    if (passwords.new_password.length < 6) { setPwError('New password must be at least 6 characters'); return }
    if (passwords.new_password !== passwords.confirm) { setPwError('Passwords do not match'); return }
    setPwBusy(true)
    try {
      await api.post('/auth/change-password', {
        current_password: passwords.current_password, new_password: passwords.new_password,
      })
      toast.success('Password changed successfully')
      setPasswords({ current_password: '', new_password: '', confirm: '' })
    } catch (e) { setPwError(e.message) } finally { setPwBusy(false) }
  }

  if (loading || !settings) return <Loading label="Loading settings..." />

  const set = (k, v) => setSettings((s) => ({ ...s, [k]: v }))

  const phoneList = (() => {
    const raw = settings.company_phones
    if (Array.isArray(raw)) return raw
    if (typeof raw === 'string' && raw.trim().startsWith('[')) {
      try {
        const parsed = JSON.parse(raw)
        if (Array.isArray(parsed)) return parsed.map((p) => String(p ?? ''))
      } catch { /* ignore malformed JSON */ }
    }
    const source = typeof raw === 'string' ? raw : (settings.company_phone || '')
    return source.split(',').map((p) => p.trim()).filter(Boolean)
  })()

  const setPhones = (next) => setSettings((s) => ({ ...s, company_phones: next, company_phone: next.filter(Boolean).join(', ') }))
  const updatePhone = (index, value) => setPhones(phoneList.map((p, i) => (i === index ? value : p)))
  const addPhone = () => setPhones([...phoneList, ''])
  const removePhone = (index) => {
    const next = phoneList.filter((_, i) => i !== index)
    setPhones(next.length ? next : [''])
  }

  const padSrc = padPreview

  const pickPad = async (file) => {
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/jpg', 'image/gif', 'image/webp'].includes(file.type)) {
      toast.error('Company pad must be a PNG, JPG, GIF or WEBP image')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error('Company pad exceeds the 10 MB limit')
      return
    }
    setPadBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const row = await api.upload('/settings/company-pad', fd)
      apply(row)
      setSettings(row)
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
      toast.success('Company pad uploaded. Tax Invoice PDFs will use it as letterhead.')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setPadBusy(false)
      if (padInput.current) padInput.current.value = ''
    }
  }

  const removePad = async () => {
    setPadBusy(true)
    try {
      const row = await api.del('/settings/company-pad')
      apply(row)
      setSettings(row)
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
      toast.success('Company pad removed')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setPadBusy(false)
    }
  }

  const pickTemplate = async (file) => {
    if (!file) return
    if (file.type && file.type !== 'application/pdf' && !file.name.toLowerCase().endsWith('.pdf')) {
      toast.error('MB Bill template must be the original PDF')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error('MB Bill template exceeds the 10 MB limit')
      return
    }
    setTemplateBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const row = await api.upload('/settings/mb-bill-template', fd)
      apply(row)
      setSettings(row)
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
      toast.success('MB Bill template saved. Bills now use the original document.')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setTemplateBusy(false)
      if (templateInput.current) templateInput.current.value = ''
    }
  }

  const removeTemplate = async () => {
    setTemplateBusy(true)
    try {
      const row = await api.del('/settings/mb-bill-template')
      apply(row)
      setSettings(row)
      const logsRow = await api.get('/audit-logs')
      setLogs(logsRow)
      toast.success('MB Bill template removed. Falling back to the bundled original.')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setTemplateBusy(false)
    }
  }

  const openTemplate = async (event) => {
    event.preventDefault()
    try {
      const url = await fetchAuthedBlobUrl('/settings/mb-bill-template')
      window.open(url, '_blank', 'noopener')
      setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (e) {
      toast.error(e.message)
    }
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Settings</h1><p>Company details, account security and system information. Saved changes apply immediately across the portal.</p></div>
      </div>

      <div className="grid-1-2" style={{ alignItems: 'start' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card>
            <div className="card-head">
              <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
                <Building2 size={17} style={{ color: 'var(--primary-2)' }} />
                <div><h3>Company information</h3><p>Shown on sidebar, login, printed sheets and Excel/PDF reports</p></div>
              </div>
            </div>
            <div className="card-body">
              {formError && <div className="alert alert-danger mb-16">{formError}</div>}
              <div className="photo-field pad-field">
                <div className="photo-preview pad-preview">
                  {padSrc ? (
                    <img src={padSrc} alt="Company pad" />
                  ) : (
                    <div className="photo-placeholder"><ImagePlus size={22} /><span>No pad</span></div>
                  )}
                </div>
                <div className="photo-actions">
                  <strong style={{ fontSize: 13 }}>Scanned company pad</strong>
                  <span className="small muted">PNG, JPG, GIF or WEBP · max 10 MB. Used as Tax Invoice letterhead.</span>
                  <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                    <button type="button" className="btn btn-ghost btn-sm" disabled={padBusy}
                      onClick={() => padInput.current?.click()}>
                      {padBusy ? <Spinner size={14} /> : <ImagePlus size={14} />} {padSrc ? 'Change pad' : 'Upload pad'}
                    </button>
                    {padSrc && (
                      <button type="button" className="btn btn-ghost btn-sm" disabled={padBusy} onClick={removePad}>
                        <X size={14} /> Remove
                      </button>
                    )}
                  </div>
                  <input ref={padInput} type="file" accept="image/png,image/jpeg,image/jpg,image/gif,image/webp"
                    style={{ display: 'none' }} onChange={(e) => pickPad(e.target.files?.[0])} />
                </div>
              </div>

              <div className="photo-field pad-field" style={{ marginTop: 16 }}>
                <div className="photo-preview pad-preview" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <FileText size={26} style={{ color: 'var(--primary-2)' }} />
                </div>
                <div className="photo-actions">
                  <strong style={{ fontSize: 13 }}>MB Bill original template</strong>
                  <span className="small muted">
                    Upload the exact original MB Bill (PDF). Preview / Download fills this same file with each order's data, keeping its layout, tables and design unchanged.
                    {settings.mb_bill_template_source === 'custom'
                      ? ' Currently using your uploaded template.'
                      : settings.mb_bill_template_url
                        ? ' Currently using the bundled original template.'
                        : ''}
                  </span>
                  <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                    <button type="button" className="btn btn-ghost btn-sm" disabled={templateBusy}
                      onClick={() => templateInput.current?.click()}>
                      {templateBusy ? <Spinner size={14} /> : <FileText size={14} />} {settings.mb_bill_template_source === 'custom' ? 'Replace template' : 'Upload template'}
                    </button>
                    {settings.mb_bill_template_source === 'custom' && (
                      <button type="button" className="btn btn-ghost btn-sm" disabled={templateBusy} onClick={removeTemplate}>
                        <X size={14} /> Remove
                      </button>
                    )}
                    {settings.mb_bill_template_url && (
                      <a className="btn btn-ghost btn-sm" href={settings.mb_bill_template_url}
                        target="_blank" rel="noreferrer" onClick={(e) => openTemplate(e)}>
                        <Eye size={14} /> View template
                      </a>
                    )}
                  </div>
                  <input ref={templateInput} type="file" accept="application/pdf,.pdf"
                    style={{ display: 'none' }} onChange={(e) => pickTemplate(e.target.files?.[0])} />
                </div>
              </div>
              <div className="form-grid">
                <Field label="Company name" className="span-2" required>
                  <input className="input" value={settings.company_name || ''} onChange={(e) => set('company_name', e.target.value)} />
                </Field>
                <Field label="Address" className="span-2">
                  <textarea className="textarea" style={{ minHeight: 56 }} value={settings.company_address || ''}
                    onChange={(e) => set('company_address', e.target.value)} />
                </Field>
                <Field label="Email">
                  <input className="input" value={settings.company_email || ''} onChange={(e) => set('company_email', e.target.value)} />
                </Field>
                <div className="field span-2">
                  <span className="field-label">Phone numbers</span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {phoneList.map((phone, index) => (
                      <div key={index} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        <input className="input" value={phone} placeholder="e.g. 9851712631"
                          onChange={(e) => updatePhone(index, e.target.value)} />
                        <button type="button" className="icon-btn" title="Remove phone number"
                          onClick={() => removePhone(index)}
                          disabled={phoneList.length === 1 && !phone.trim()}>
                          <Minus size={15} />
                        </button>
                      </div>
                    ))}
                    <button type="button" className="btn btn-ghost btn-sm" onClick={addPhone} style={{ alignSelf: 'flex-start' }}>
                      <Plus size={14} /> Add phone number
                    </button>
                  </div>
                </div>
                <Field label="Legal name" className="span-2" hint="Printed on GST Tax Invoice. Defaults to company name if blank.">
                  <input className="input" value={settings.company_legal_name || ''} onChange={(e) => set('company_legal_name', e.target.value)} />
                </Field>
                <Field label="Invoice tagline" className="span-2">
                  <input className="input" value={settings.company_tagline || ''} onChange={(e) => set('company_tagline', e.target.value)} />
                </Field>
                <Field label="GSTIN">
                  <input className="input" value={settings.gst_number || ''} onChange={(e) => set('gst_number', e.target.value.toUpperCase())} maxLength={15} />
                </Field>
                <Field label="PAN">
                  <input className="input" value={settings.company_pan || ''} onChange={(e) => set('company_pan', e.target.value.toUpperCase())} maxLength={10} />
                </Field>
                <Field label="Currency">
                  <input className="input" value="Indian Rupee (INR)" disabled />
                </Field>
                <Field label="Bank account name" className="span-2">
                  <input className="input" value={settings.bank_account_name || ''} onChange={(e) => set('bank_account_name', e.target.value)} />
                </Field>
                <Field label="Bank name">
                  <input className="input" value={settings.bank_name || ''} onChange={(e) => set('bank_name', e.target.value)} />
                </Field>
                <Field label="Account number">
                  <input className="input" value={settings.bank_account_number || ''} onChange={(e) => set('bank_account_number', e.target.value)} />
                </Field>
                <Field label="Branch">
                  <input className="input" value={settings.bank_branch || ''} onChange={(e) => set('bank_branch', e.target.value)} />
                </Field>
                <Field label="IFSC">
                  <input className="input" value={settings.bank_ifsc || ''} onChange={(e) => set('bank_ifsc', e.target.value.toUpperCase())} maxLength={11} />
                </Field>
                <div className="field span-2">
                  <label className="checkbox-row">
                    <input type="checkbox" checked={settings.stock_enabled === 'true'}
                      onChange={(e) => set('stock_enabled', e.target.checked ? 'true' : 'false')} />
                    Enable stock management and automatic stock deduction
                  </label>
                </div>
                <Field label="Advance recovery policy" className="span-2" hint="Used as the default salary-settlement deduction. Admin can still change the amount on each line.">
                  <select className="select" value={settings.advance_recovery_policy || 'none'}
                    onChange={(e) => set('advance_recovery_policy', e.target.value)}>
                    <option value="none">Do not deduct automatically</option>
                    <option value="cap_net">Recover up to remaining net salary</option>
                    <option value="full">Recover full outstanding (still capped so net is not negative)</option>
                  </select>
                </Field>
              </div>
              <div className="flex-between mt-16">
                <span className="small muted">Name, address, GST and stock toggle update navigation, print views and reports at once.</span>
                <button className="btn btn-primary" onClick={saveSettings} disabled={busy}>
                  {busy ? <Spinner size={15} /> : <><Save size={15} /> Save settings</>}
                </button>
              </div>
            </div>
          </Card>

          <Card>
            <div className="card-head">
              <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
                <ShieldCheck size={17} style={{ color: 'var(--success)' }} />
                <div><h3>Account & security</h3><p>Signed in as {user?.username}</p></div>
              </div>
              <Badge tone="success" dot>Admin</Badge>
            </div>
            <div className="card-body">
              {profileError && <div className="alert alert-danger mb-16">{profileError}</div>}
              <div className="form-grid">
                <Field label="Full name" required>
                  <input className="input" value={profile.full_name}
                    onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
                </Field>
                <Field label="Username" required>
                  <input className="input" value={profile.username}
                    onChange={(e) => setProfile({ ...profile, username: e.target.value })} autoComplete="username" />
                </Field>
                <Field label="Role">
                  <input className="input" value="Contractor Administrator" disabled />
                </Field>
              </div>
              <div className="flex-between mt-16">
                <span className="small muted">Name appears in the sidebar and audit trail.</span>
                <button className="btn btn-ghost" onClick={saveProfile} disabled={profileBusy}>
                  {profileBusy ? <Spinner size={15} /> : <><UserIcon size={15} /> Save profile</>}
                </button>
              </div>
              <div className="form-section-title">Change password</div>
              {pwError && <div className="alert alert-danger mb-16">{pwError}</div>}
              <div className="form-grid">
                <Field label="Current password" className="span-2">
                  <input type="password" className="input" value={passwords.current_password}
                    onChange={(e) => setPasswords({ ...passwords, current_password: e.target.value })} autoComplete="current-password" />
                </Field>
                <Field label="New password">
                  <input type="password" className="input" value={passwords.new_password}
                    onChange={(e) => setPasswords({ ...passwords, new_password: e.target.value })} autoComplete="new-password" />
                </Field>
                <Field label="Confirm new password">
                  <input type="password" className="input" value={passwords.confirm}
                    onChange={(e) => setPasswords({ ...passwords, confirm: e.target.value })} autoComplete="new-password" />
                </Field>
              </div>
              <div className="flex-between mt-16">
                <span className="small muted">Session tokens remain valid for 12 hours.</span>
                <button className="btn btn-ghost" onClick={changePassword} disabled={pwBusy}>
                  {pwBusy ? <Spinner size={15} /> : <><Lock size={15} /> Update password</>}
                </button>
              </div>
            </div>
          </Card>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card>
            <div className="card-head">
              <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
                <Database size={17} style={{ color: 'var(--accent)' }} />
                <div><h3>Data & backup</h3><p>Persistence and recovery guidance</p></div>
              </div>
            </div>
            <div className="card-body">
              <div className="alert alert-info mb-16">
                <CheckCircle2 size={15} />
                <span>All records are stored in MySQL 8.4 (electrical_contractor_portal). Data survives refresh, logout and application restart.</span>
              </div>
              <div className="kv" style={{ marginBottom: 12 }}>
                <span className="kv-label">Backup guidance</span>
                <span className="kv-value" style={{ fontWeight: 400, lineHeight: 1.55 }}>{settings.backup_note}</span>
              </div>
              <div className="alert alert-warn">
                <AlertTriangle size={15} />
                <span>Uploaded files live in <span className="mono">backend/uploads</span>. Back up this folder together with the MySQL database to preserve attachments. <span className="mono">backend/portal.db</span> is kept as a SQLite snapshot.</span>
              </div>
            </div>
          </Card>

          <Card>
            <div className="card-head">
              <div style={{ display: 'flex', gap: 9, alignItems: 'center' }}>
                <History size={17} style={{ color: 'var(--violet)' }} />
                <div><h3>Audit trail</h3><p>Recent record changes</p></div>
              </div>
            </div>
            <div className="card-body" style={{ padding: 0, maxHeight: 420, overflowY: 'auto' }}>
              {logs.length === 0 ? <Empty icon={History} title="No audit entries" message="Changes you make will be logged here." /> : (
                <div className="timeline" style={{ padding: '16px 18px' }}>
                  {logs.slice(0, 24).map((log) => (
                    <div key={log.id} className="tl-item">
                      <div className={`tl-dot ${log.action === 'create' ? 'done' : log.action === 'update' ? 'active' : ''}`}>
                        <UserIcon size={12} />
                      </div>
                      <div className="tl-body">
                        <strong style={{ textTransform: 'capitalize' }}>{log.action} {log.entity}</strong>
                        <small>{log.details}</small>
                        <div className="small muted" style={{ marginTop: 2 }}>
                          {log.user_name} · {fmtDateTime(log.created_at)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
