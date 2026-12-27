// Names for the generated OpenAPI types. Regenerate with `make openapi`.
import type { components } from './schema'

type S = components['schemas']
export type User = S['UserOut']
export type Role = S['UserRole']
export type TokenOut = S['TokenOut']
export type CallSummary = S['CallSummary']
export type CallStatus = S['CallStatus']
export type LeadTier = S['LeadTier']
export type CallStatusOut = S['StatusOut']
export type UploadOut = S['UploadOut']
export type Salesperson = S['SalespersonOut']
export type Page<T> = { items: T[]; total: number; page: number; size: number }
