import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, AxiosHeaders } from 'axios'
import { expect, test } from 'vitest'
import { renderWith } from '../test/render'
import { Login } from './Login'

test('shows the API error message when sign-in fails', async () => {
  const error = new AxiosError('401', '401', undefined, undefined, {
    status: 401,
    statusText: 'Unauthorized',
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { error: { code: 'INVALID_CREDENTIALS', message: 'Email or password is incorrect' } },
  })
  const user = userEvent.setup()
  renderWith(<Login />, { auth: { login: () => Promise.reject(error) } })
  await user.type(screen.getByLabelText('Work email'), 'a@example.com')
  await user.type(screen.getByLabelText('Password'), 'wrong-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect')
})
