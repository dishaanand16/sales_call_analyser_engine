import { screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { admin, renderWith } from '../test/render'
import { Status } from './Status'

test('shows each service with its own state', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: { postgres: 'ok', redis: 'unavailable' } })
  renderWith(<Status />, { user: admin })
  expect(await screen.findByText('Running')).toBeInTheDocument()
  expect(screen.getByText('Unavailable')).toBeInTheDocument()
})

test('explains when the API cannot be reached', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new Error('Network Error'))
  renderWith(<Status />, { user: admin })
  expect(await screen.findByRole('alert')).toHaveTextContent('not reachable')
})
