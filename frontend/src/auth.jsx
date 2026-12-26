import { createContext, useContext, useEffect, useState, useCallback } from 'react'
import { api, getToken, setToken, clearToken } from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!getToken()) {
      setLoading(false)
      return
    }
    let active = true
    api.get('/auth/me')
      .then((row) => { if (active) setUser(row) })
      .catch(() => { if (active) clearToken() })
      .finally(() => { if (active) setLoading(false) })
    const onExpired = () => { if (active) setUser(null) }
    window.addEventListener('sep:session-expired', onExpired)
    return () => {
      active = false
      window.removeEventListener('sep:session-expired', onExpired)
    }
  }, [])

  const login = useCallback(async (username, password) => {
    const res = await api.post('/auth/login', { username, password })
    setToken(res.token)
    setUser(res.user)
    return res.user
  }, [])

  const logout = useCallback(() => {
    clearToken()
    setUser(null)
  }, [])

  useEffect(() => {
    const onExpired = () => setUser(null)
    window.addEventListener('sep:session-expired', onExpired)
    return () => window.removeEventListener('sep:session-expired', onExpired)
  }, [])

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
