import { expect, test } from 'vitest'
import { MAX_UPLOAD_MB, validateUpload, type UploadForm } from './validate'

function file(name: string, bytes = 1024): File {
  const f = new File(['x'], name)
  Object.defineProperty(f, 'size', { value: bytes })
  return f
}

const ok: UploadForm = {
  file: file('call.wav'),
  consentObtained: true,
  consentMethod: 'verbal',
  salespersonId: '',
  isAdmin: false,
}

test('a complete form passes', () => {
  expect(validateUpload(ok)).toEqual({})
})

test('consent must be confirmed and its method chosen', () => {
  expect(validateUpload({ ...ok, consentObtained: false }).consent).toBeDefined()
  expect(validateUpload({ ...ok, consentMethod: '' }).consent).toBeDefined()
})

test('only supported audio formats are accepted', () => {
  expect(validateUpload({ ...ok, file: file('notes.pdf') }).file).toMatch(/WAV, MP3/)
  expect(validateUpload({ ...ok, file: file('CALL.MP3') }).file).toBeUndefined()
})

test('files over the size limit are rejected before uploading', () => {
  const big = file('call.wav', MAX_UPLOAD_MB * 1024 * 1024 + 1)
  expect(validateUpload({ ...ok, file: big }).file).toMatch(/larger than/)
  expect(validateUpload({ ...ok, file: file('call.wav', 0) }).file).toMatch(/empty/)
})

test('a file is required, and admins must say whose call it is', () => {
  expect(validateUpload({ ...ok, file: null }).file).toBeDefined()
  expect(validateUpload({ ...ok, isAdmin: true }).salesperson).toBeDefined()
  expect(validateUpload({ ...ok, isAdmin: true, salespersonId: 'u-1' })).toEqual({})
})
