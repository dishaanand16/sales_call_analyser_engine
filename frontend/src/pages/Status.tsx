import { useReadiness } from '../api/health'

export function Status() {
  const { data, isPending, isError } = useReadiness()

  return (
    <main className="mx-auto max-w-xl px-6 py-16 text-slate-900">
      <h1 className="text-2xl font-semibold">Sales Intel</h1>
      <h2 className="mt-8 text-sm font-medium text-slate-600">Service status</h2>
      {isPending && <p className="mt-3">Checking services…</p>}
      {isError && (
        <p role="alert" className="mt-3 text-red-700">
          The API is not reachable. Check that the api container is running.
        </p>
      )}
      {data && !isError && (
        <ul className="mt-3 divide-y divide-slate-200 border-y border-slate-200">
          {Object.entries(data).map(([name, status]) => (
            <li key={name} className="flex justify-between py-3">
              <span className="capitalize">{name}</span>
              <span className={status === 'ok' ? 'text-green-700' : 'text-red-700'}>
                {status === 'ok' ? 'Running' : 'Unavailable'}
              </span>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
