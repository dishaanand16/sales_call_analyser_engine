import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { api, errorMessage } from '../api/client'
import { useAuth } from '../auth/context'

export const MIN_PASSWORD = 10

export function ChangePassword() {
  const { user, setUser } = useAuth()
  const navigate = useNavigate()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (next.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`)
    if (next !== confirm) return setError('The new passwords do not match.')
    try {
      await api.post('/api/v1/auth/change-password', {
        current_password: current,
        new_password: next,
      })
      if (user) setUser({ ...user, must_change_password: false })
      setDone(true)
      if (user?.must_change_password) navigate('/calls', { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const field = 'mt-1 w-full rounded border border-slate-300 px-3 py-2'
  return (
    <main className="mx-auto max-w-sm px-6 py-12">
      <h1 className="text-xl font-semibold">Change password</h1>
      {user?.must_change_password && (
        <p className="mt-2 text-sm text-slate-600">
          You signed in with a temporary password. Choose your own to continue.
        </p>
      )}
      <form onSubmit={submit} className="mt-6 space-y-4">
        <div>
          <label htmlFor="current" className="block text-sm font-medium">
            Current password
          </label>
          <input
            id="current"
            type="password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            className={field}
          />
        </div>
        <div>
          <label htmlFor="new" className="block text-sm font-medium">
            New password
          </label>
          <input
            id="new"
            type="password"
            autoComplete="new-password"
            required
            value={next}
            onChange={(e) => setNext(e.target.value)}
            className={field}
          />
          <p className="mt-1 text-xs text-slate-500">At least {MIN_PASSWORD} characters.</p>
        </div>
        <div>
          <label htmlFor="confirm" className="block text-sm font-medium">
            Confirm new password
          </label>
          <input
            id="confirm"
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className={field}
          />
        </div>
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
        {done && (
          <p role="status" className="text-sm text-green-700">
            Password changed.
          </p>
        )}
        <button type="submit" className="w-full rounded bg-slate-900 py-2 font-medium text-white">
          Change password
        </button>
      </form>
    </main>
  )
}
