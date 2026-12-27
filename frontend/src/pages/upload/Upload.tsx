import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useDropzone } from 'react-dropzone'
import { Link } from 'react-router'
import { api, errorMessage } from '../../api/client'
import type { CallStatusOut, Page, Salesperson, UploadOut } from '../../api/types'
import { useAuth } from '../../auth/context'
import { StatusChip } from '../../components/chips'
import {
  ACCEPTED,
  CONSENT_METHODS,
  MAX_UPLOAD_MB,
  validateUpload,
  type ConsentMethod,
  type UploadErrors,
} from './validate'

const POLL_MS = 3_000

export function Upload() {
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin'
  const [file, setFile] = useState<File | null>(null)
  const [consentObtained, setConsentObtained] = useState(false)
  const [consentMethod, setConsentMethod] = useState<ConsentMethod | ''>('')
  const [salespersonId, setSalespersonId] = useState('')
  const [customerRef, setCustomerRef] = useState('')
  const [startedAt, setStartedAt] = useState('')
  const [errors, setErrors] = useState<UploadErrors>({})
  const [percent, setPercent] = useState(0)

  const people = useQuery({
    queryKey: ['salespeople', 'active'],
    queryFn: async () =>
      (
        await api.get<Page<Salesperson>>('/api/v1/users/salespeople', { params: { size: 100 } })
      ).data.items.filter((p) => p.is_active),
    enabled: isAdmin,
  })

  const dropzone = useDropzone({
    accept: ACCEPTED,
    multiple: false,
    onDrop: (accepted, rejected) => {
      setFile(accepted[0] ?? rejected[0]?.file ?? null)
      setErrors((e) => ({ ...e, file: undefined }))
    },
  })

  const upload = useMutation({
    mutationFn: async () => {
      const body = new FormData()
      body.append('file', file as File)
      body.append('consent_obtained', 'true')
      body.append('consent_method', consentMethod)
      if (isAdmin) body.append('salesperson_id', salespersonId)
      if (customerRef) body.append('customer_ref', customerRef)
      if (startedAt) body.append('call_started_at', new Date(startedAt).toISOString())
      const { data } = await api.post<UploadOut>('/api/v1/calls', body, {
        timeout: 10 * 60_000,
        onUploadProgress: (e) => setPercent(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
      })
      return data
    },
  })

  const callId = upload.data?.call_id
  const status = useQuery({
    queryKey: ['calls', callId, 'status'],
    queryFn: async () => (await api.get<CallStatusOut>(`/api/v1/calls/${callId}/status`)).data,
    enabled: Boolean(callId),
    refetchInterval: (q) =>
      q.state.data && ['completed', 'failed'].includes(q.state.data.status) ? false : POLL_MS,
  })

  function submit(e: FormEvent) {
    e.preventDefault()
    const found = validateUpload({ file, consentObtained, consentMethod, salespersonId, isAdmin })
    setErrors(found)
    if (Object.keys(found).length === 0) upload.mutate()
  }

  function reset() {
    upload.reset()
    setFile(null)
    setPercent(0)
    setCustomerRef('')
    setStartedAt('')
  }

  if (callId) {
    const s = status.data
    return (
      <main className="mx-auto max-w-xl px-6 py-10">
        <h1 className="text-xl font-semibold">Call uploaded</h1>
        <div className="mt-6 rounded-lg border border-slate-200 bg-white p-6" aria-live="polite">
          <div className="flex items-center justify-between">
            <span className="font-medium">{file?.name}</span>
            {s && <StatusChip status={s.status} stage={s.stage} />}
          </div>
          {s && s.status !== 'failed' && (
            <div className="mt-4">
              <div
                role="progressbar"
                aria-label="Analysis progress"
                aria-valuenow={Math.round(s.progress * 100)}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-2 overflow-hidden rounded bg-slate-100"
              >
                <div
                  className="h-full bg-slate-900 transition-all"
                  style={{ width: `${s.progress * 100}%` }}
                />
              </div>
              <p className="mt-2 text-sm text-slate-600">
                {s.status === 'completed'
                  ? 'Analysis finished.'
                  : 'Analysing. A typical call takes a few minutes; you can leave this page.'}
              </p>
            </div>
          )}
          {s?.status === 'failed' && (
            <p role="alert" className="mt-4 text-sm text-red-700">
              {s.error ?? 'Processing failed.'} An admin can re-run it from the calls list.
            </p>
          )}
        </div>
        <div className="mt-6 flex gap-4 text-sm">
          <button onClick={reset} className="rounded bg-slate-900 px-4 py-2 text-white">
            Upload another call
          </button>
          <Link to="/calls" className="px-2 py-2 text-slate-700 hover:underline">
            Go to calls
          </Link>
        </div>
      </main>
    )
  }

  return (
    <main className="mx-auto max-w-xl px-6 py-10">
      <h1 className="text-xl font-semibold">Upload a call</h1>
      <form onSubmit={submit} noValidate className="mt-6 space-y-6">
        <div>
          <div
            {...dropzone.getRootProps()}
            className={`cursor-pointer rounded-lg border-2 border-dashed p-8 text-center ${
              dropzone.isDragActive ? 'border-slate-900 bg-slate-100' : 'border-slate-300 bg-white'
            }`}
          >
            <input {...dropzone.getInputProps()} aria-label="Call recording" />
            {file ? (
              <p className="font-medium">
                {file.name}{' '}
                <span className="text-slate-500">({(file.size / 1024 / 1024).toFixed(1)} MB)</span>
              </p>
            ) : (
              <p>Drop a recording here, or click to choose one</p>
            )}
            <p className="mt-1 text-xs text-slate-500">
              WAV, MP3, M4A or OGG, up to {MAX_UPLOAD_MB} MB, 30 seconds to 90 minutes. Stereo
              recordings with each side on its own channel give the most accurate analysis.
            </p>
          </div>
          {errors.file && <p className="mt-2 text-sm text-red-700">{errors.file}</p>}
        </div>

        {isAdmin && (
          <div>
            <label htmlFor="salesperson" className="block text-sm font-medium">
              Salesperson
            </label>
            <select
              id="salesperson"
              value={salespersonId}
              onChange={(e) => setSalespersonId(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2"
            >
              <option value="">Choose…</option>
              {people.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.full_name}
                  {p.team ? ` (${p.team})` : ''}
                </option>
              ))}
            </select>
            {errors.salesperson && (
              <p className="mt-2 text-sm text-red-700">{errors.salesperson}</p>
            )}
          </div>
        )}

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="customer" className="block text-sm font-medium">
              Lead or CRM reference <span className="font-normal text-slate-500">(optional)</span>
            </label>
            <input
              id="customer"
              value={customerRef}
              maxLength={100}
              onChange={(e) => setCustomerRef(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
            />
          </div>
          <div>
            <label htmlFor="started" className="block text-sm font-medium">
              Call date and time <span className="font-normal text-slate-500">(optional)</span>
            </label>
            <input
              id="started"
              type="datetime-local"
              value={startedAt}
              onChange={(e) => setStartedAt(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-2"
            />
          </div>
        </div>

        <fieldset className="rounded-lg border border-slate-200 bg-white p-4">
          <legend className="px-1 text-sm font-medium">Recording consent</legend>
          <label className="flex gap-2 text-sm">
            <input
              type="checkbox"
              checked={consentObtained}
              onChange={(e) => setConsentObtained(e.target.checked)}
              className="mt-0.5"
            />
            The customer was told this call is recorded and analysed.
          </label>
          <div className="mt-3 space-y-1 pl-6">
            {CONSENT_METHODS.map((m) => (
              <label key={m.value} className="flex gap-2 text-sm text-slate-700">
                <input
                  type="radio"
                  name="consent_method"
                  value={m.value}
                  checked={consentMethod === m.value}
                  onChange={() => setConsentMethod(m.value)}
                />
                {m.label}
              </label>
            ))}
          </div>
          {errors.consent && <p className="mt-2 text-sm text-red-700">{errors.consent}</p>}
        </fieldset>

        {upload.isError && (
          <p role="alert" className="text-sm text-red-700">
            {errorMessage(upload.error)}
          </p>
        )}
        <button
          type="submit"
          disabled={upload.isPending}
          className="w-full rounded bg-slate-900 py-2 font-medium text-white disabled:opacity-60"
        >
          {upload.isPending ? `Uploading… ${percent}%` : 'Upload and analyse'}
        </button>
      </form>
    </main>
  )
}
