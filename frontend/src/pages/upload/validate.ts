// Mirrors the API's checks so mistakes show before a long upload. The API checks again,
// including the real file type and the call's length, which only it can measure.

export const MAX_UPLOAD_MB = 100
export const ACCEPTED = { 'audio/*': ['.wav', '.mp3', '.m4a', '.ogg'] }
export const CONSENT_METHODS = [
  { value: 'ivr_notice', label: 'Automated notice at the start of the call (IVR)' },
  { value: 'verbal', label: 'Customer agreed verbally' },
  { value: 'written', label: 'Customer agreed in writing' },
] as const
export type ConsentMethod = (typeof CONSENT_METHODS)[number]['value']

export type UploadForm = {
  file: File | null
  consentObtained: boolean
  consentMethod: ConsentMethod | ''
  salespersonId: string
  isAdmin: boolean
}

export type UploadErrors = Partial<Record<'file' | 'consent' | 'salesperson', string>>

export function validateUpload(form: UploadForm): UploadErrors {
  const errors: UploadErrors = {}
  if (!form.file) {
    errors.file = 'Choose a recording to upload.'
  } else {
    const ext = form.file.name.split('.').pop()?.toLowerCase() ?? ''
    if (!ACCEPTED['audio/*'].includes(`.${ext}`)) {
      errors.file = 'Only WAV, MP3, M4A and OGG recordings are accepted.'
    } else if (form.file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      errors.file = `The file is larger than ${MAX_UPLOAD_MB} MB.`
    } else if (form.file.size === 0) {
      errors.file = 'The file is empty.'
    }
  }
  if (!form.consentObtained || !form.consentMethod) {
    errors.consent = 'Confirm that the customer was told the call is recorded, and how.'
  }
  if (form.isAdmin && !form.salespersonId) {
    errors.salesperson = 'Choose whose call this is.'
  }
  return errors
}
