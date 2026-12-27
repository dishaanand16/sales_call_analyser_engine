import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import type { Role } from '../api/types'
import { useAuth } from './context'

/** Signed-in users only. Sends users with a temporary password to change it first. */
export function ProtectedRoute() {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <p className="p-8 text-slate-500">Loading…</p>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (user.must_change_password && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace />
  }
  return <Outlet />
}

/**
 * Shows its children only to the given roles. This is for navigation, not security:
 * the API enforces every permission itself.
 */
export function RoleGate({
  roles,
  children,
  fallback = null,
}: {
  roles: Role[]
  children: ReactNode
  fallback?: ReactNode
}) {
  const { user } = useAuth()
  return user && roles.includes(user.role) ? children : fallback
}

/** A route only some roles may open; others see a short explanation. */
export function RoleRoute({ roles }: { roles: Role[] }) {
  return (
    <RoleGate
      roles={roles}
      fallback={
        <main className="mx-auto max-w-xl p-8">
          <h1 className="text-xl font-semibold">Not available</h1>
          <p className="mt-2 text-slate-600">Your account doesn't have access to this page.</p>
        </main>
      }
    >
      <Outlet />
    </RoleGate>
  )
}
