import { createContext, useContext } from 'react'
import type { User } from '../api/types'

export type AuthState = {
  user: User | null
  /** True until the first check for an existing session has finished. */
  loading: boolean
  login: (email: string, password: string) => Promise<User>
  logout: () => void
  setUser: (user: User) => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>')
  return value
}
