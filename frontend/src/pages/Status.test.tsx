import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { Status } from './Status'

function renderStatus() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <Status />
    </QueryClientProvider>,
  )
}

test('shows each service with its own state', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: { postgres: 'ok', redis: 'unavailable' } })
  renderStatus()
  expect(await screen.findByText('Running')).toBeInTheDocument()
  expect(screen.getByText('Unavailable')).toBeInTheDocument()
})

test('explains when the API cannot be reached', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new Error('Network Error'))
  renderStatus()
  expect(await screen.findByRole('alert')).toHaveTextContent('not reachable')
})
