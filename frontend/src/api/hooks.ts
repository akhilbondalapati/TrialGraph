/** TanStack Query hooks, one per endpoint. Keys include every parameter that changes the response. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { apiGet } from './client'
import type {
  EntityDetail,
  EntitySearchResponse,
  GraphStats,
  NeighboursResponse,
  PathResponse,
  SearchResponse,
  Statistics,
  SubgraphResponse,
  TrialDetail,
  TrialEntitiesResponse,
} from './schema'

type Params = Record<string, string | number | boolean | string[] | undefined | null>

const get =
  <T>(path: string, params: Params = {}) =>
  ({ signal }: { signal: AbortSignal }) =>
    apiGet<T>(path, params, signal)

export function useSearch(params: Params, enabled: boolean) {
  return useQuery({
    queryKey: ['search', params],
    queryFn: get<SearchResponse>('/api/v1/search', params),
    enabled,
    placeholderData: keepPreviousData,
  })
}

export function useTrial(nctId: string) {
  return useQuery({ queryKey: ['trial', nctId], queryFn: get<TrialDetail>(`/api/v1/trials/${nctId}`) })
}

export function useTrialEntities(nctId: string) {
  return useQuery({
    queryKey: ['trial-entities', nctId],
    queryFn: get<TrialEntitiesResponse>(`/api/v1/trials/${nctId}/entities`),
  })
}

export function useEntitySearch(q: string) {
  const term = q.trim()
  return useQuery({
    queryKey: ['entities', term],
    queryFn: get<EntitySearchResponse>('/api/v1/entities', { q: term, limit: 8 }),
    enabled: term.length >= 2,
    placeholderData: keepPreviousData,
  })
}

export function useEntity(key: string | null) {
  const [type, ...rest] = (key ?? '').split(':')
  const id = rest.join(':')
  return useQuery({
    queryKey: ['entity', key],
    queryFn: get<EntityDetail>(`/api/v1/entities/${type}/${encodeURIComponent(id)}`),
    enabled: !!key && ['disease', 'drug', 'target'].includes(type) && !!id,
  })
}

export interface GraphFilterParams extends Params {
  include_inferred: boolean
  node_type?: string[]
  predicate?: string[]
  min_confidence?: number
}

export function useSubgraph(node: string | null, params: GraphFilterParams & { depth: number; max_nodes: number; per_node: number }) {
  return useQuery({
    queryKey: ['subgraph', node, params],
    queryFn: get<SubgraphResponse>('/api/v1/graph/subgraph', { node, ...params }),
    enabled: !!node,
    retry: false,
  })
}

export function useNeighbours(node: string | null, params: GraphFilterParams) {
  return useQuery({
    queryKey: ['neighbours', node, params],
    queryFn: get<NeighboursResponse>('/api/v1/graph/neighbors', { node, limit: 1, ...params }),
    enabled: !!node,
    retry: false,
  })
}

export function usePath(source: string | null, target: string | null, params: GraphFilterParams & { max_depth: number }) {
  return useQuery({
    queryKey: ['path', source, target, params],
    queryFn: get<PathResponse>('/api/v1/graph/path', { source, target, limit: 20, ...params }),
    enabled: !!source && !!target,
    retry: false,
  })
}

export function useStatistics() {
  return useQuery({ queryKey: ['statistics'], queryFn: get<Statistics>('/api/v1/statistics') })
}

export function useGraphStats() {
  return useQuery({ queryKey: ['graph-stats'], queryFn: get<GraphStats>('/api/v1/graph/stats') })
}
