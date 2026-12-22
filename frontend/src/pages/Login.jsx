import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Zap, Eye, EyeOff, ArrowRight, ShieldCheck, Wallet, ClipboardCheck, FileSpreadsheet } from 'lucide-react'
import { useAuth } from '../auth'
import { useSettings } from '../settings'
import { Spinner } from '../components/ui'

export default function Login() {
  const { login } = useAuth()
  const { companyName, settings } = useSettings()
  const navigate = useNavigate()
  const [form, setForm] = useState({ username: 'admin', password: 'VVXvRBvgwvtx37vP' })
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (!form.username.trim() || !form.password) {
      setError('Enter your username and password.')
      return
    }
    setBusy(true)
    try {
      await login(form.username.trim(), form.password)
      navigate('/')
    } catch (err) {
      setError(err.message || 'Sign in failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-side">
        <div className="login-brand">
          <div className="brand-mark"><Zap size={23} /></div>
          <div>
            <strong>{companyName}</strong>
            <span>Contractor Management Portal</span>
          </div>
        </div>
        <div className="login-pitch">
          <h1>Every site.<br />Every labourer.<br /><em>Every rupee.</em></h1>
          <p>Run electrical contracting operations from one place — daily work assignments, order tracking, material requirements, expenses and site documentation.</p>
          <div className="login-features">
            <div className="login-feature">
              <ClipboardCheck size={17} />
              <div><strong>Daily assignments</strong><small>Assign crews to orders with clear scope</small></div>
            </div>
            <div className="login-feature">
              <Wallet size={17} />
              <div><strong>Cost control</strong><small>Estimated vs actual, order-wise variance</small></div>
            </div>
            <div className="login-feature">
              <FileSpreadsheet size={17} />
              <div><strong>Reports</strong><small>Excel and PDF for every module</small></div>
            </div>
            <div className="login-feature">
              <ShieldCheck size={17} />
              <div><strong>Traceable records</strong><small>Documents linked to work and expenses</small></div>
            </div>
          </div>
        </div>
        <div className="login-foot">{[companyName, settings.company_address].filter(Boolean).join(' · ')}</div>
      </div>

      <div className="login-main">
        <div className="login-card">
          <h2>Sign in</h2>
          <p>Access the contractor operations dashboard.</p>
          <form className="login-form" onSubmit={submit}>
            <label className="field">
              <span className="field-label">Username</span>
              <input className="input" value={form.username} autoComplete="username"
                onChange={(e) => setForm({ ...form, username: e.target.value })} placeholder="admin" />
            </label>
            <label className="field">
              <span className="field-label">Password</span>
              <div style={{ position: 'relative' }}>
                <input className="input" type={show ? 'text' : 'password'} value={form.password}
                  autoComplete="current-password" style={{ paddingRight: 40 }}
                  onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="Enter password" />
                <button type="button" className="icon-btn" style={{ position: 'absolute', right: 2, top: 2, border: 'none', background: 'transparent' }}
                  onClick={() => setShow((v) => !v)} aria-label={show ? 'Hide password' : 'Show password'}>
                  {show ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            {error && <div className="alert alert-danger">{error}</div>}
            <button className="btn btn-primary btn-block" type="submit" disabled={busy} style={{ height: 40 }}>
              {busy ? <Spinner size={16} /> : <>Sign in <ArrowRight size={16} /></>}
            </button>
          </form>
          <div className="demo-box">
            <p>Demo credentials<br /><strong>admin</strong> / <strong>VVXvRBvgwvtx37vP</strong></p>
          </div>
        </div>
      </div>
    </div>
  )
}
