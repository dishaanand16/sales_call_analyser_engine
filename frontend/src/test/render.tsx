import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import type { User } from '../api/types'
import { AuthContext, type AuthState } from '../auth/context'

export const salesperson: User = {
  id: 'u-1',
  email: 'alice@example.com',
  full_name: 'Alice Rao',
  role: 'salesperson',
  is_active: true,
  must_change_password: false,
}
export const admin: User = { ...salesperson, id: 'u-0', full_name: 'Admin', role: 'admin' }

/** Render with a fixed signed-in user (or none), a router and a fresh query cache. */
export function renderWith(
  ui: ReactNode,
  {
    user = null,
    path = '/',
    auth = {},
  }: { user?: User | null; path?: string; auth?: Partial<AuthState> } = {},
) {
  const value: AuthState = {
    user,
    loading: false,
    login: async () => user as User,
    logout: () => {},
    setUser: () => {},
    ...auth,
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <AuthContext value={value}>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </AuthContext>
    </QueryClientProvider>,
  )
}
