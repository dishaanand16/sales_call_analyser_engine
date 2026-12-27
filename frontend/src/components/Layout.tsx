import { NavLink, Outlet } from 'react-router'
import { useAuth } from '../auth/context'
import { RoleGate } from '../auth/guards'

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded px-3 py-2 text-sm ${isActive ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-100'}`

export function Layout() {
  const { user, logout } = useAuth()
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3">
          <span className="font-semibold">Sales Intel</span>
          <nav aria-label="Main" className="flex gap-1">
            <NavLink to="/calls" className={link}>
              {user?.role === 'admin' ? 'All calls' : 'My calls'}
            </NavLink>
            <NavLink to="/upload" className={link}>
              Upload
            </NavLink>
            <RoleGate roles={['admin']}>
              <NavLink to="/status" className={link}>
                System status
              </NavLink>
            </RoleGate>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-slate-600">
              {user?.full_name}
              <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs capitalize">
                {user?.role}
              </span>
            </span>
            <NavLink to="/change-password" className="text-slate-600 hover:underline">
              Password
            </NavLink>
            <button onClick={logout} className="text-slate-600 hover:underline">
              Sign out
            </button>
          </div>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
