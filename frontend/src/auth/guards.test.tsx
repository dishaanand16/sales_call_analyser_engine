import { screen } from '@testing-library/react'
import { Route, Routes } from 'react-router'
import { expect, test } from 'vitest'
import { admin, renderWith, salesperson } from '../test/render'
import { ProtectedRoute, RoleGate, RoleRoute } from './guards'

test('RoleGate shows admin-only content to admins only', () => {
  const ui = (
    <RoleGate roles={['admin']} fallback={<p>hidden</p>}>
      <p>admin tools</p>
    </RoleGate>
  )
  renderWith(ui, { user: admin })
  expect(screen.getByText('admin tools')).toBeInTheDocument()
})

test('RoleGate hides admin-only content from salespeople', () => {
  renderWith(
    <RoleGate roles={['admin']} fallback={<p>hidden</p>}>
      <p>admin tools</p>
    </RoleGate>,
    { user: salesperson },
  )
  expect(screen.queryByText('admin tools')).not.toBeInTheDocument()
  expect(screen.getByText('hidden')).toBeInTheDocument()
})

const routes = (
  <Routes>
    <Route path="/login" element={<p>login page</p>} />
    <Route path="/change-password" element={<p>change password page</p>} />
    <Route element={<ProtectedRoute />}>
      <Route path="/calls" element={<p>calls page</p>} />
      <Route element={<RoleRoute roles={['admin']} />}>
        <Route path="/status" element={<p>status page</p>} />
      </Route>
    </Route>
  </Routes>
)

test('signed-out visitors are sent to the login page', () => {
  renderWith(routes, { path: '/calls' })
  expect(screen.getByText('login page')).toBeInTheDocument()
})

test('a temporary password must be changed before anything else', () => {
  renderWith(routes, { path: '/calls', user: { ...salesperson, must_change_password: true } })
  expect(screen.getByText('change password page')).toBeInTheDocument()
})

test('salespeople cannot open admin pages', () => {
  renderWith(routes, { path: '/status', user: salesperson })
  expect(screen.queryByText('status page')).not.toBeInTheDocument()
  expect(screen.getByText('Not available')).toBeInTheDocument()
})

test('admins can open admin pages', () => {
  renderWith(routes, { path: '/status', user: admin })
  expect(screen.getByText('status page')).toBeInTheDocument()
})
