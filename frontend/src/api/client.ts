import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import type { TokenOut } from './types'

export const api = axios.create({ timeout: 15_000 })

// The access token lives only in memory, so other scripts can't read it from storage.
// The refresh token is kept in sessionStorage so a page reload keeps you signed in;
// it is cleared when the tab closes.
const REFRESH_KEY = 'sales-intel.refresh'
let accessToken: string | null = null
let onSignedOut: (() => void) | null = null

export const tokens = {
  set(t: Pick<TokenOut, 'access_token' | 'refresh_token'>) {
    accessToken = t.access_token
    sessionStorage.setItem(REFRESH_KEY, t.refresh_token)
  },
  clear() {
    accessToken = null
    sessionStorage.removeItem(REFRESH_KEY)
  },
  refreshToken: () => sessionStorage.getItem(REFRESH_KEY),
  hasAccess: () => accessToken !== null,
  onSignedOut(fn: (() => void) | null) {
    onSignedOut = fn
  },
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.set('Authorization', `Bearer ${accessToken}`)
  return config
})

let refreshing: Promise<TokenOut> | null = null

/** Exchange the stored refresh token for new tokens. Concurrent callers share one request. */
export function refreshTokens(): Promise<TokenOut> {
  const refresh_token = tokens.refreshToken()
  if (!refresh_token) return Promise.reject(new Error('Not signed in'))
  refreshing ??= axios
    .post<TokenOut>('/api/v1/auth/refresh', { refresh_token })
    .then(({ data }) => {
      tokens.set(data)
      return data
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

type Retryable = InternalAxiosRequestConfig & { _retried?: boolean }

api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const config = error.config as Retryable | undefined
  const isAuthCall = config?.url?.startsWith('/api/v1/auth/')
  if (error.response?.status === 401 && config && !config._retried && !isAuthCall) {
    config._retried = true
    try {
      await refreshTokens()
      return api(config)
    } catch {
      tokens.clear()
      onSignedOut?.()
    }
  }
  throw error
})

/** The message to show for a failed request: the API's own message when there is one. */
export function errorMessage(
  error: unknown,
  fallback = 'Something went wrong. Try again.',
): string {
  if (error instanceof AxiosError) {
    const body = error.response?.data as { error?: { message?: string } } | undefined
    if (body?.error?.message) return body.error.message
    if (error.code === 'ECONNABORTED') return 'The server took too long to respond.'
    if (!error.response) return 'The server could not be reached. Check your connection.'
  }
  return fallback
}
