import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, getToken } from './api'
import { useAuth } from './auth'

const SettingsContext = createContext(null)

const FALLBACK = {
  company_name: 'M/S I. S. ENTERPRISE',
  company_legal_name: 'M/S I. S. ENTERPRISE',
  company_tagline: '',
  company_address: '',
  company_phone: '',
  company_phones: [],
  company_email: '',
  gst_number: '',
  company_pan: '',
  bank_account_name: '',
  bank_name: '',
  bank_account_number: '',
  bank_branch: '',
  bank_ifsc: '',
  currency: 'INR',
  stock_enabled: 'true',
  advance_recovery_policy: 'none',
  backup_note: '',
  company_pad: '',
  company_pad_url: '',
  mb_bill_template: '',
  mb_bill_template_url: '',
  mb_bill_template_source: '',
}

export function SettingsProvider({ children }) {
  const { user } = useAuth() || {}
  const [settings, setSettings] = useState(FALLBACK)
  const [loading, setLoading] = useState(true)

  const apply = useCallback((row) => {
    if (!row) return
    setSettings({
      ...FALLBACK,
      ...row,
      stock_enabled: row.stock_enabled === true || row.stock_enabled === 'true' ? 'true' : 'false',
      currency: 'INR',
    })
  }, [])

  const refresh = useCallback(async () => {
    try {
      const row = getToken() ? await api.get('/settings') : await api.get('/settings/public')
      apply(row)
      return row
    } catch {
      try {
        const row = await api.get('/settings/public')
        apply(row)
        return row
      } catch {
        return settings
      }
    } finally {
      setLoading(false)
    }
  }, [apply]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { refresh() }, [refresh, user?.id])

  useEffect(() => {
    const name = (settings.company_name || FALLBACK.company_name || '').trim()
    document.title = name ? `${name} | Contractor Portal` : 'Contractor Portal'
  }, [settings.company_name])

  const save = useCallback(async (payload) => {
    const row = await api.put('/settings', payload)
    apply(row)
    return row
  }, [apply])

  const stockEnabled = settings.stock_enabled === 'true'
  const companyName = settings.company_name || FALLBACK.company_name
  const companyLine = [companyName, settings.company_address].filter(Boolean).join(' · ')

  const value = useMemo(() => ({
    settings, loading, refresh, save, apply, stockEnabled, companyName, companyLine,
  }), [settings, loading, refresh, save, apply, stockEnabled, companyName, companyLine])

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>
}

export const useSettings = () => useContext(SettingsContext)
