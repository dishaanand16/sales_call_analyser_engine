import { useQuery } from '@tanstack/react-query'
import { api } from './client'

export type Readiness = Record<string, 'ok' | 'unavailable'>

export function useReadiness() {
  return useQuery({
    queryKey: ['health', 'ready'],
    queryFn: async () => {
      // 503 still carries a per-service breakdown worth showing.
      const { data } = await api.get<Readiness>('/health/ready', {
        validateStatus: (status) => status === 200 || status === 503,
      })
      return data
    },
    refetchInterval: 10_000,
  })
}
