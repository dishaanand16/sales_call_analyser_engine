import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { api, errorMessage } from '../api/client'
import type { CallSummary, Page, Salesperson } from '../api/types'
import { useAuth } from '../auth/context'
import { RoleGate } from '../auth/guards'
import { StatusChip, TierChip } from '../components/chips'

const SIZE = 20
const FILTERS = ['from', 'to', 'lead_tier', 'status', 'salesperson_id', 'sort'] as const
const SORTS = {
  '-call_started_at': 'Newest first',
  call_started_at: 'Oldest first',
  '-lead_score': 'Highest lead score',
  '-overall_score': 'Highest performance score',
}

function duration(s: number | null) {
  if (s == null) return '—'
  const m = Math.floor(s / 60)
  return `${m}:${String(Math.round(s % 60)).padStart(2, '0')}`
}

function when(c: CallSummary) {
  return new Date(c.call_started_at ?? c.created_at).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function Calls() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [params, setParams] = useSearchParams()
  const page = Number(params.get('page') ?? 1)
  const filters = Object.fromEntries(
    FILTERS.map((k) => [k, params.get(k) ?? '']).filter(([, v]) => v),
  )

  const calls = useQuery({
    queryKey: ['calls', filters, page],
    queryFn: async () =>
      (
        await api.get<Page<CallSummary>>('/api/v1/calls', {
          params: { ...filters, page, size: SIZE },
        })
      ).data,
    placeholderData: keepPreviousData,
    // Keep statuses fresh while anything on screen is still being analysed.
    refetchInterval: (q) =>
      q.state.data?.items.some((c) => ['uploaded', 'queued', 'processing'].includes(c.status))
        ? 5_000
        : false,
  })

  const people = useQuery({
    queryKey: ['salespeople', 'all'],
    queryFn: async () =>
      (await api.get<Page<Salesperson>>('/api/v1/users/salespeople', { params: { size: 100 } }))
        .data.items,
    enabled: isAdmin,
  })

  const queryClient = useQueryClient()
  const rerun = useMutation({
    mutationFn: (id: string) => api.post(`/api/v1/calls/${id}/process`, {}),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['calls'] }),
  })

  function setFilter(key: string, value: string) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    next.delete('page')
    setParams(next, { replace: true })
  }

  function goTo(p: number) {
    const next = new URLSearchParams(params)
    next.set('page', String(p))
    setParams(next)
  }

  const data = calls.data
  const pages = data ? Math.max(1, Math.ceil(data.total / SIZE)) : 1
  const control = 'mt-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-sm'

  return (
    <main className="mx-auto max-w-6xl px-6 py-8">
      <h1 className="text-xl font-semibold">{isAdmin ? 'All calls' : 'My calls'}</h1>

      <div role="search" className="mt-4 flex flex-wrap items-end gap-3">
        <label className="text-xs font-medium text-slate-600">
          From
          <input
            type="date"
            className={`${control} block`}
            value={params.get('from') ?? ''}
            onChange={(e) => setFilter('from', e.target.value)}
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          To
          <input
            type="date"
            className={`${control} block`}
            value={params.get('to') ?? ''}
            onChange={(e) => setFilter('to', e.target.value)}
          />
        </label>
        <RoleGate roles={['admin']}>
          <label className="text-xs font-medium text-slate-600">
            Salesperson
            <select
              className={`${control} block`}
              value={params.get('salesperson_id') ?? ''}
              onChange={(e) => setFilter('salesperson_id', e.target.value)}
            >
              <option value="">Everyone</option>
              {people.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.full_name}
                </option>
              ))}
            </select>
          </label>
        </RoleGate>
        <label className="text-xs font-medium text-slate-600">
          Lead
          <select
            className={`${control} block`}
            value={params.get('lead_tier') ?? ''}
            onChange={(e) => setFilter('lead_tier', e.target.value)}
          >
            <option value="">Any</option>
            <option value="hot">Hot</option>
            <option value="warm">Warm</option>
            <option value="cold">Cold</option>
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Status
          <select
            className={`${control} block`}
            value={params.get('status') ?? ''}
            onChange={(e) => setFilter('status', e.target.value)}
          >
            <option value="">Any</option>
            <option value="completed">Analysed</option>
            <option value="processing">Processing</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Sort
          <select
            className={`${control} block`}
            value={params.get('sort') ?? '-call_started_at'}
            onChange={(e) =>
              setFilter('sort', e.target.value === '-call_started_at' ? '' : e.target.value)
            }
          >
            {Object.entries(SORTS).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {Object.keys(filters).length > 0 && (
          <button
            onClick={() => setParams({}, { replace: true })}
            className="pb-2 text-sm text-slate-600 hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {calls.isError && (
        <p role="alert" className="mt-6 text-red-700">
          {errorMessage(calls.error)}
        </p>
      )}
      {rerun.isError && (
        <p role="alert" className="mt-6 text-red-700">
          {errorMessage(rerun.error)}
        </p>
      )}

      <div className="mt-6 overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
            <tr>
              <th scope="col" className="px-4 py-3 font-medium">
                Date
              </th>
              {isAdmin && (
                <th scope="col" className="px-4 py-3 font-medium">
                  Salesperson
                </th>
              )}
              <th scope="col" className="px-4 py-3 font-medium">
                Lead ref
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                Length
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                Status
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                Lead
              </th>
              <th scope="col" className="px-4 py-3 text-right font-medium">
                Lead score
              </th>
              <th scope="col" className="px-4 py-3 text-right font-medium">
                Performance
              </th>
              {isAdmin && (
                <th scope="col" className="px-4 py-3">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {calls.isPending && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                  Loading calls…
                </td>
              </tr>
            )}
            {data?.items.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                  {Object.keys(filters).length
                    ? 'No calls match these filters.'
                    : 'No calls yet. Upload one to get started.'}
                </td>
              </tr>
            )}
            {data?.items.map((c) => (
              <tr key={c.id}>
                <td className="px-4 py-3 whitespace-nowrap">{when(c)}</td>
                {isAdmin && <td className="px-4 py-3">{c.salesperson.name}</td>}
                <td className="px-4 py-3 text-slate-600">{c.customer_ref ?? '—'}</td>
                <td className="px-4 py-3 tabular-nums">{duration(c.duration_s)}</td>
                <td className="px-4 py-3">
                  <StatusChip status={c.status} stage={c.stage} />
                </td>
                <td className="px-4 py-3">
                  <TierChip tier={c.lead_tier} />
                </td>
                <td className="px-4 py-3 text-right tabular-nums">{c.lead_score ?? '—'}</td>
                <td className="px-4 py-3 text-right tabular-nums">{c.overall_score ?? '—'}</td>
                {isAdmin && (
                  <td className="px-4 py-3 text-right">
                    {c.status === 'failed' && (
                      <button
                        onClick={() => rerun.mutate(c.id)}
                        disabled={rerun.isPending}
                        className="text-sm text-slate-700 hover:underline"
                      >
                        Re-run
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data && data.total > SIZE && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm">
          <span className="text-slate-600">
            {(page - 1) * SIZE + 1}–{Math.min(page * SIZE, data.total)} of {data.total}
          </span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => goTo(page - 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              disabled={page >= pages}
              onClick={() => goTo(page + 1)}
              className="rounded border border-slate-300 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </nav>
      )}
    </main>
  )
}
