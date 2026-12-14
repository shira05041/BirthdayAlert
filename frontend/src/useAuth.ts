import { createContext, useContext } from 'react'
import type { User } from './api'

export interface AuthState {
  /** undefined while checking, null when logged out */
  user: User | null | undefined
  login: (email: string, password: string) => Promise<void>
  /** Sends a verification link; the user is logged in when it is opened */
  register: (email: string, password: string, name: string) => Promise<void>
  logout: () => Promise<void>
  /** Log out on every device, this one included */
  logoutAll: () => Promise<void>
  setUser: (user: User | null) => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const context = useContext(AuthContext)
  if (context === null) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return context
}
