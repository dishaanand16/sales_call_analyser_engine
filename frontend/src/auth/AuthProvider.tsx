import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, refreshTokens, tokens } from '../api/client'
import type { TokenOut, User } from '../api/types'
import { AuthContext, type AuthState } from './context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(() => tokens.refreshToken() !== null)

  const logout = useCallback(() => {
    tokens.clear()
    setUser(null)
    queryClient.clear() // no cached data from one user is shown to the next
  }, [queryClient])

  useEffect(() => {
    tokens.onSignedOut(() => {
      setUser(null)
      queryClient.clear()
    })
    return () => tokens.onSignedOut(null)
  }, [queryClient])

  // Resume a session after a reload.
  useEffect(() => {
    if (!tokens.refreshToken()) return
    refreshTokens()
      .then((t) => setUser(t.user))
      .catch(() => tokens.clear())
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const { data } = await api.post<TokenOut>('/api/v1/auth/login', { email, password })
    tokens.set(data)
    setUser(data.user)
    return data.user
  }, [])

  const value = useMemo<AuthState>(
    () => ({ user, loading, login, logout, setUser }),
    [user, loading, login, logout],
  )
  return <AuthContext value={value}>{children}</AuthContext>
}
