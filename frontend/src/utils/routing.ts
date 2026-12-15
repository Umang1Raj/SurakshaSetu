export type AppRoute =
  | { kind: 'home' }
  | { kind: 'search'; query: string; categoryKey: string | null; jurisdictionCode: string | null }
  | { kind: 'explore'; categoryKey: string | null; jurisdictionCode: string | null }
  | { kind: 'scheme'; schemeId: string }

export function parseRoute(pathname: string, search = ''): AppRoute {
  const cleanPath = pathname.replace(/\/+$/, '') || '/'
  const params = new URLSearchParams(search)

  if (cleanPath === '/search' || (cleanPath === '/discover' && params.has('q'))) {
    return {
      kind: 'search',
      query: params.get('q') ?? '',
      categoryKey: params.get('category'),
      jurisdictionCode: params.get('jurisdiction'),
    }
  }

  if (cleanPath === '/explore' || cleanPath === '/discover') {
    return {
      kind: 'explore',
      categoryKey: params.get('category'),
      jurisdictionCode: params.get('jurisdiction'),
    }
  }

  const locationMatch = /^\/explore\/location\/([^/]+)$/.exec(cleanPath)
  if (locationMatch) {
    return {
      kind: 'explore',
      categoryKey: null,
      jurisdictionCode: decodeURIComponent(locationMatch[1]),
    }
  }

  const categoryMatch = /^\/explore\/([^/]+)$/.exec(cleanPath)
  if (categoryMatch) {
    return {
      kind: 'explore',
      categoryKey: decodeURIComponent(categoryMatch[1]),
      jurisdictionCode: null,
    }
  }

  const schemeMatch = /^\/schemes\/([^/]+)$/.exec(cleanPath)
  if (schemeMatch) {
    return {
      kind: 'scheme',
      schemeId: decodeURIComponent(schemeMatch[1]),
    }
  }

  return { kind: 'home' }
}

export function buildSearchUrl(
  query?: string | null,
  categoryKey?: string | null,
  jurisdictionCode?: string | null,
): string {
  const params = new URLSearchParams()
  if (query && query.trim()) params.set('q', query.trim())
  if (categoryKey) params.set('category', categoryKey)
  if (jurisdictionCode) params.set('jurisdiction', jurisdictionCode)
  const qs = params.toString()
  return qs ? `/search?${qs}` : '/search'
}

export function buildExploreUrl(
  categoryKey?: string | null,
  jurisdictionCode?: string | null,
): string {
  if (jurisdictionCode) {
    return `/explore/location/${encodeURIComponent(jurisdictionCode)}`
  }
  if (categoryKey) {
    return `/explore/${encodeURIComponent(categoryKey)}`
  }
  return '/explore'
}

export function buildSchemeUrl(schemeId: string): string {
  return `/schemes/${encodeURIComponent(schemeId)}`
}
