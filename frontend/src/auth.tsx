// Who is logged in. On startup we ask the server (/users/me); the cookie decides the answer.

import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { ApiError, api, type User } from './api'
import { AuthContext } from './useAuth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined)

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch((error) => {
        if (!(error instanceof ApiError && error.status === 401)) {
          console.error(error)
        }
        setUser(null)
      })
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    setUser(await api.login({ email, password }))
  }, [])

  const register = useCallback(async (email: string, password: string, name: string) => {
    // No login yet: the user gets a verification link by email
    await api.register({ email, password, name })
  }, [])

  const logout = useCallback(async () => {
    await api.logout()
    setUser(null)
  }, [])

  const logoutAll = useCallback(async () => {
    await api.logoutAll()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, login, register, logout, logoutAll, setUser }}>
      {children}
    </AuthContext.Provider>
  )
}
