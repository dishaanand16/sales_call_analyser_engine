import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../../api/client'
import { renderWith, salesperson } from '../../test/render'
import { Upload } from './Upload'

test('does not upload until consent is confirmed', async () => {
  const post = vi.spyOn(api, 'post')
  const user = userEvent.setup()
  renderWith(<Upload />, { user: salesperson })
  await user.upload(
    screen.getByLabelText('Call recording'),
    new File(['RIFF'], 'call.wav', { type: 'audio/wav' }),
  )
  await user.click(screen.getByRole('button', { name: 'Upload and analyse' }))
  expect(screen.getByText(/Confirm that the customer was told/)).toBeInTheDocument()
  expect(post).not.toHaveBeenCalled()
})

test('uploads with consent and shows processing status', async () => {
  vi.spyOn(api, 'post').mockResolvedValue({
    data: { call_id: 'c-1', status: 'queued', job_id: 'j' },
  })
  vi.spyOn(api, 'get').mockResolvedValue({
    data: { status: 'processing', stage: 'asr', progress: 0.3, error: null },
  })
  const user = userEvent.setup()
  renderWith(<Upload />, { user: salesperson })
  await user.upload(
    screen.getByLabelText('Call recording'),
    new File(['RIFF'], 'call.wav', { type: 'audio/wav' }),
  )
  await user.click(screen.getByLabelText(/was told this call is recorded/))
  await user.click(screen.getByLabelText('Customer agreed verbally'))
  await user.click(screen.getByRole('button', { name: 'Upload and analyse' }))
  expect(await screen.findByText('Call uploaded')).toBeInTheDocument()
  expect(await screen.findByText('Processing · asr')).toBeInTheDocument()
  const body = vi.mocked(api.post).mock.calls[0][1] as FormData
  expect(body.get('consent_obtained')).toBe('true')
  expect(body.get('consent_method')).toBe('verbal')
  expect(body.has('salesperson_id')).toBe(false)
})
