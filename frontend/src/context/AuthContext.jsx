import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from '../services/api.js'

// Keeps track of the logged-in user for the whole app.
const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(getToken()))

  const logout = useCallback(() => {
    setToken(null)
    setUser(null)
  }, [])

  // On page load: if a token is saved, ask the backend who it belongs to
  useEffect(() => {
    if (!getToken()) return
    api('/auth/me')
      .then(setUser)
      .catch(logout)
      .finally(() => setLoading(false))
  }, [logout])

  // The API layer fires this event when the token has expired
  useEffect(() => {
    window.addEventListener('auth:expired', logout)
    return () => window.removeEventListener('auth:expired', logout)
  }, [logout])

  async function login(email, password) {
    const result = await api('/auth/login', { method: 'POST', body: { email, password } })
    setToken(result.access_token)
    setUser(result.user)
    return result.user
  }

  async function register(fullName, email, password) {
    await api('/auth/register', { method: 'POST', body: { full_name: fullName, email, password } })
    return login(email, password)
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
