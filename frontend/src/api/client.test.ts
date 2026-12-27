import axios from 'axios'
import { afterEach, expect, test, vi } from 'vitest'
import { api, refreshTokens, tokens } from './client'

afterEach(() => tokens.clear())

test('tokens: access token stays in memory, refresh token survives a reload', () => {
  tokens.set({ access_token: 'a', refresh_token: 'r' })
  expect(tokens.hasAccess()).toBe(true)
  expect(sessionStorage.getItem('sales-intel.refresh')).toBe('r')
  expect(JSON.stringify(sessionStorage)).not.toContain('"a"')
  tokens.clear()
  expect(tokens.refreshToken()).toBeNull()
})

test('concurrent refreshes share one request', async () => {
  tokens.set({ access_token: 'old', refresh_token: 'r' })
  const post = vi.spyOn(axios, 'post').mockResolvedValue({
    data: { access_token: 'new', refresh_token: 'r2', user: {} },
  })
  await Promise.all([refreshTokens(), refreshTokens()])
  expect(post).toHaveBeenCalledTimes(1)
  expect(tokens.refreshToken()).toBe('r2')
})

test('requests carry the access token', async () => {
  tokens.set({ access_token: 'abc', refresh_token: 'r' })
  const seen: string[] = []
  api.defaults.adapter = async (config) => {
    seen.push(String(config.headers.Authorization))
    return { data: {}, status: 200, statusText: 'OK', headers: {}, config }
  }
  await api.get('/api/v1/calls')
  expect(seen).toEqual(['Bearer abc'])
})
