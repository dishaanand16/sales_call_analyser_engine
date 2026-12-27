import { Navigate, Route, Routes } from 'react-router'
import { ProtectedRoute, RoleRoute } from './auth/guards'
import { Layout } from './components/Layout'
import { Calls } from './pages/Calls'
import { ChangePassword } from './pages/ChangePassword'
import { Login } from './pages/Login'
import { Status } from './pages/Status'
import { Upload } from './pages/upload/Upload'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/calls" replace />} />
          <Route path="/calls" element={<Calls />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/change-password" element={<ChangePassword />} />
          <Route element={<RoleRoute roles={['admin']} />}>
            <Route path="/status" element={<Status />} />
          </Route>
          <Route path="*" element={<p className="p-8 text-slate-600">Page not found.</p>} />
        </Route>
      </Route>
    </Routes>
  )
}
