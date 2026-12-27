import type { CallStatus, LeadTier } from '../api/types'

const STATUS: Record<CallStatus, [string, string]> = {
  uploaded: ['Uploaded', 'bg-slate-100 text-slate-700'],
  queued: ['Queued', 'bg-slate-100 text-slate-700'],
  processing: ['Processing', 'bg-blue-50 text-blue-800'],
  completed: ['Analysed', 'bg-green-50 text-green-800'],
  failed: ['Failed', 'bg-red-50 text-red-800'],
  deleted: ['Deleted', 'bg-slate-100 text-slate-500'],
}

const TIER: Record<LeadTier, [string, string]> = {
  hot: ['Hot', 'bg-red-50 text-red-800'],
  warm: ['Warm', 'bg-amber-50 text-amber-800'],
  cold: ['Cold', 'bg-sky-50 text-sky-800'],
}

const chip = 'inline-block rounded-full px-2.5 py-0.5 text-xs font-medium'

export function StatusChip({ status, stage }: { status: CallStatus; stage?: string | null }) {
  const [label, style] = STATUS[status]
  return (
    <span className={`${chip} ${style}`}>
      {label}
      {status === 'processing' && stage ? ` · ${stage}` : ''}
    </span>
  )
}

export function TierChip({ tier }: { tier?: LeadTier | null }) {
  if (!tier) return <span className="text-slate-400">—</span>
  const [label, style] = TIER[tier]
  return <span className={`${chip} ${style}`}>{label}</span>
}
