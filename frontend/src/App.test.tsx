import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

const health = { status: 'healthy', service: 'surakshasetu-backend', version: '0.1.0' }

function searchItem(schemeId = 'SCH-KA-0001', overrides: Record<string, unknown> = {}) {
  return {
    scheme_id: schemeId,
    name: `Scheme ${schemeId}`,
    official_name: 'Official scheme name',
    jurisdiction: { level: 'state', name: 'Karnataka', state_or_ut_code: 'KA' },
    categories: ['education'],
    summary: 'Stored summary from the catalog.',
    verification_status: 'reviewed',
    sources: [{ source_id: 'SRC-KA-0001', title: 'Official notice', url: 'https://example.gov.in/notice', verification_status: 'verified' }],
    missing_source_ids: [],
    ...overrides,
  }
}

function detailResponse(
  schemeId = 'SCH-KA-0001',
  validity: { effective_from: string | null; effective_until: string | null; last_application_date: string | null } = {
    effective_from: null, effective_until: null, last_application_date: null,
  },
) {
  return {
    scheme_id: schemeId,
    name: `Scheme ${schemeId}`,
    official_name: 'Official scheme name',
    jurisdiction: { level: 'state', name: 'Karnataka', state_or_ut_code: 'KA' },
    categories: ['education'],
    summary: 'Stored summary from the catalog.',
    benefits: [{ description: 'Monthly support', amount: 500, currency: 'INR', frequency: 'monthly', source_ids: ['SRC-KA-0001'] }],
    eligibility_criteria: [{
      rule_id: 'RULE-KA-0001', criterion_id: 'age-minimum', description: 'Applicant age is at least 18.',
      field: 'age_years', field_type: 'integer', operator: 'greater_than_or_equal', expected_value: 18,
      unit: 'years', evaluation_support: 'supported', verification_status: 'reviewed',
      effective_from: null, effective_until: null, source_ids: ['SRC-KA-MISSING-RULE'],
    }],
    missing_rule_ids: ['RULE-KA-MISSING'],
    required_documents: [{ name: 'Identity document', requirement_type: 'required', notes: 'Carry the original.', source_ids: ['SRC-KA-MISSING-DOC'] }],
    application_steps: [{ step_number: 1, instruction: 'Apply through the portal.', url: 'https://example.gov.in/apply', source_ids: ['SRC-KA-0001'] }],
    official_portal_url: 'https://example.gov.in/portal',
    validity,
    verification_status: 'reviewed',
    last_verified_at: '2026-01-01T00:00:00Z',
    sources: [{
      source_id: 'SRC-KA-0001', title: 'Official notice', url: 'https://example.gov.in/notice', publisher: 'Department',
      source_type: 'official_scheme_portal', jurisdiction: { level: 'state', name: 'Karnataka', state_or_ut_code: 'KA' },
      published_at: '2025-12-01', effective_from: null, effective_until: null,
      retrieved_at: '2026-01-02T00:00:00Z', last_checked_at: '2026-01-03T00:00:00Z',
      language: 'en', evidence_location: 'Section 2', verification_status: 'verified',
    }],
    missing_source_ids: ['SRC-KA-MISSING-DOC', 'SRC-KA-MISSING-RULE'],
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  return { ok: status >= 200 && status < 300, status, json: async () => body } as Response
}

function installApiFetch(search: (body: Record<string, unknown>) => Response | Promise<Response> = () => jsonResponse({ items: [], next_cursor: null }), details: () => Response | Promise<Response> = () => jsonResponse(detailResponse())) {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
    if (url.endsWith('/api/v1/schemes/search')) {
      return Promise.resolve(search(JSON.parse(String(init?.body)) as Record<string, unknown>))
    }
    if (url.includes('/api/v1/schemes/')) return Promise.resolve(details())
    return Promise.resolve(jsonResponse({}, 404))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function submitSearch(value: string) {
  const input = screen.getByRole('textbox', { name: /describe what kind of support/i })
  fireEvent.change(input, { target: { value } })
  fireEvent.submit(input.closest('form')!)
}

describe('Scheme discovery experience', () => {
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
    window.history.replaceState(null, '', '/')
  })

  it('submits typed search filters and renders stored result content', async () => {
    const fetchMock = installApiFetch(() => jsonResponse({ items: [searchItem()], next_cursor: null }))
    render(<App />)
    submitSearch('  education support  ')

    const card = await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ })
    expect(card).toHaveTextContent('Official scheme name')
    expect(card).toHaveTextContent('Karnataka')
    expect(card).toHaveTextContent('Stored summary from the catalog.')
    expect(card).toHaveTextContent('Reviewed')
    expect(card).toHaveTextContent('Verified source')
    const searchCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/api/v1/schemes/search'))
    expect(searchCall?.[0]).toBe('http://127.0.0.1:8000/api/v1/schemes/search')
    expect(JSON.parse(String(searchCall?.[1]?.body))).toEqual({ query: 'education support', language: 'en', limit: 10 })
  })

  it('allows a blank query to browse the catalog', async () => {
    const fetchMock = installApiFetch(() => jsonResponse({ items: [searchItem()], next_cursor: null }))
    render(<App />)
    fireEvent.submit(screen.getByRole('textbox', { name: /describe what kind of support/i }).closest('form')!)

    await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ })
    const searchCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/api/v1/schemes/search'))
    expect(JSON.parse(String(searchCall?.[1]?.body))).toEqual({ language: 'en', limit: 10 })
  })

  it.each([
    ['Education', ['education']],
    ['Agriculture', ['agriculture']],
    ['Employment', ['employment']],
    ['Healthcare', ['health']],
    ['Food security', ['food_security']],
    ['Pension', ['pension']],
    ['Women empowerment', ['women_and_child']],
    ['Housing', ['housing']],
    ['Financial inclusion', ['financial_inclusion']],
    ['Entrepreneurship & skills', ['entrepreneurship', 'skill_development']],
  ])('searches the canonical categories for %s', async (label, categories) => {
    const fetchMock = installApiFetch()
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: `Browse ${label} schemes` }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      'http://127.0.0.1:8000/api/v1/schemes/search',
      expect.objectContaining({ method: 'POST' }),
    ))
    const searchCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/api/v1/schemes/search'))
    expect(JSON.parse(String(searchCall?.[1]?.body))).toEqual({ categories, language: 'en', limit: 10 })
  })

  it('paginates with unchanged filters and cursor, appending without duplicates', async () => {
    let page = 0
    const fetchMock = installApiFetch(() => {
      page += 1
      return page === 1
        ? jsonResponse({ items: [searchItem('SCH-KA-0001')], next_cursor: 'opaque-returned-cursor' })
        : jsonResponse({ items: [searchItem('SCH-KA-0001'), searchItem('SCH-KA-0002')], next_cursor: null })
    })
    render(<App />)
    submitSearch('school aid')
    await screen.findByRole('button', { name: /Load more/ })
    fireEvent.click(screen.getByRole('button', { name: /Load more/ }))

    await screen.findByRole('button', { name: /Scheme SCH-KA-0002/ })
    expect(screen.getAllByRole('button', { name: /Scheme SCH-KA-0001/ })).toHaveLength(1)
    const calls = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/api/v1/schemes/search'))
    expect(JSON.parse(String(calls[1][1]?.body))).toEqual({ query: 'school aid', language: 'en', limit: 10, cursor: 'opaque-returned-cursor' })
    expect(screen.queryByRole('button', { name: /Load more/ })).not.toBeInTheDocument()
  })

  it('disables repeat submissions while a search is pending', async () => {
    let resolveSearch: ((response: Response) => void) | undefined
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      return new Promise<Response>((resolve) => { resolveSearch = resolve })
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    submitSearch('education')
    const submitButton = screen.getByRole('button', { name: /Searching/ })
    expect(submitButton).toBeDisabled()
    fireEvent.click(submitButton)
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/api/v1/schemes/search'))).toHaveLength(1)
    resolveSearch?.(jsonResponse({ items: [searchItem()], next_cursor: null }))
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ })).toBeInTheDocument()
  })

  it('preserves existing results and cursor when loading a page fails', async () => {
    let page = 0
    const fetchMock = installApiFetch(() => {
      page += 1
      if (page === 1) return jsonResponse({ items: [searchItem()], next_cursor: 'retry-this-cursor' })
      if (page === 2) return jsonResponse({ detail: 'raw backend failure' }, 500)
      return jsonResponse({ items: [searchItem('SCH-KA-0002')], next_cursor: null })
    })
    render(<App />)
    submitSearch('education')
    await screen.findByRole('button', { name: /Load more/ })
    fireEvent.click(screen.getByRole('button', { name: /Load more/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not load scheme information/i)
    expect(screen.getByRole('button', { name: /Scheme SCH-KA-0001/ })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Load more/ }))
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-0002/ })).toBeInTheDocument()
    const calls = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/api/v1/schemes/search'))
    expect(JSON.parse(String(calls[1][1]?.body)).cursor).toBe('retry-this-cursor')
    expect(JSON.parse(String(calls[2][1]?.body)).cursor).toBe('retry-this-cursor')
  })

  it('shows a clear empty state for no matches', async () => {
    installApiFetch(() => jsonResponse({ items: [], next_cursor: null }))
    render(<App />)
    submitSearch('no matching program')
    expect(await screen.findByRole('heading', { name: 'No schemes found' })).toBeInTheDocument()
  })

  it.each([
    [400, /review your search/i],
    [503, /temporarily unavailable/i],
    [500, /could not load scheme information/i],
  ])('shows a safe message for HTTP %s', async (status, expectedMessage) => {
    installApiFetch(() => jsonResponse({ detail: 'raw private database traceback' }, status))
    render(<App />)
    submitSearch('scheme')

    expect(await screen.findByRole('alert')).toHaveTextContent(expectedMessage)
    expect(screen.queryByText(/raw private database traceback/i)).not.toBeInTheDocument()
  })

  it('handles backend network failures with a friendly message', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      return Promise.reject(new Error('socket ECONNREFUSED raw details'))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    submitSearch('scheme')

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not connect to scheme services/i)
    expect(screen.queryByText(/ECONNREFUSED/i)).not.toBeInTheDocument()
  })

  it('loads full details, shows missing references, and returns without losing results', async () => {
    const fetchMock = installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: 'next-page' }),
      () => jsonResponse(detailResponse()),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    expect(await screen.findByRole('heading', { name: 'Benefits' })).toBeInTheDocument()
    expect(screen.getByText('Monthly support')).toBeInTheDocument()
    expect(screen.getByText(/Applicant age is at least 18/)).toBeInTheDocument()
    expect(screen.getByText('Identity document')).toBeInTheDocument()
    expect(screen.getByText('Department · official scheme portal')).toBeInTheDocument()
    expect(screen.getByText(/RULE-KA-MISSING/)).toBeInTheDocument()
    expect(screen.getByText(/SRC-KA-MISSING-DOC/)).toBeInTheDocument()
    const sourceLink = screen.getByRole('link', { name: /Open source/ })
    expect(sourceLink).toHaveAttribute('target', '_blank')
    expect(sourceLink).toHaveAttribute('rel', 'noopener noreferrer')
    const detailsCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/api/v1/schemes/SCH-KA-0001'))
    expect(detailsCall?.[0]).toBe('http://127.0.0.1:8000/api/v1/schemes/SCH-KA-0001')

    fireEvent.click(screen.getByRole('button', { name: /Back to search results/ }))
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Load more/ })).toBeInTheDocument()
  })

  it('shows the effective period and last application date when supplied', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-KA-0001', {
        effective_from: '2025-04-01', effective_until: '2026-03-31', last_application_date: '2026-02-15',
      })),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    expect(await screen.findByRole('heading', { name: 'Validity' })).toBeInTheDocument()
    expect(screen.getByText('Effective period').parentElement).toHaveTextContent('Apr 1, 2025 to Mar 31, 2026')
    expect(screen.getByText('Last application date').parentElement).toHaveTextContent('Feb 15, 2026')
  })

  it('handles missing and invalid validity dates without inventing dates', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-KA-0001', {
        effective_from: null, effective_until: 'not-a-date', last_application_date: null,
      })),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    expect(await screen.findByRole('heading', { name: 'Validity' })).toBeInTheDocument()
    expect(screen.getByText('No validity dates are listed.')).toBeInTheDocument()
    expect(screen.queryByText(/Invalid Date|not-a-date/)).not.toBeInTheDocument()
  })

  it.each([
    ['2025-02-31', false],
    ['2025-02-29', false],
    ['2024-02-29', true],
  ])('validates the calendar date %s', async (date, isValid) => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-KA-0001', {
        effective_from: date, effective_until: null, last_application_date: null,
      })),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    await screen.findByRole('heading', { name: 'Validity' })
    if (isValid) {
      expect(screen.getByText('Effective period').parentElement).toHaveTextContent('Feb 29, 2024 to Not specified')
    } else {
      expect(screen.getByText('No validity dates are listed.')).toBeInTheDocument()
      expect(screen.queryByText(/Feb 31|Feb 29, 2025|Invalid Date/)).not.toBeInTheDocument()
    }
  })

  it('shows a partially populated effective period without inventing its missing end date', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-KA-0001', {
        effective_from: '2025-04-01', effective_until: null, last_application_date: null,
      })),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    expect(await screen.findByRole('heading', { name: 'Validity' })).toBeInTheDocument()
    expect(screen.getByText('Effective period').parentElement).toHaveTextContent('Apr 1, 2025 to Not specified')
    expect(screen.queryByText('No validity dates are listed.')).not.toBeInTheDocument()
    expect(screen.queryByText('Last application date')).not.toBeInTheDocument()
  })

  it('rejects malformed search responses with a safe message', async () => {
    installApiFetch(() => jsonResponse({ items: [{ scheme_id: 42, private_detail: 'raw response sentinel' }], next_cursor: null }))
    render(<App />)
    submitSearch('education')

    expect(await screen.findByRole('alert')).toHaveTextContent(/scheme information could not be read/i)
    expect(screen.queryByText(/raw response sentinel/)).not.toBeInTheDocument()
  })

  it.each([
    ['field_type', 'not_a_real_field_type'],
    ['operator', 'not_a_real_operator'],
    ['evaluation_support', 'not_a_real_support'],
    ['verification_status', 'not_a_real_rule_status'],
    ['source_type', 'not_a_real_source'],
  ])('rejects malformed details %s values with a safe message', async (field, value) => {
    const details = structuredClone(detailResponse())
    if (field === 'source_type') details.sources[0].source_type = value
    else if (field === 'field_type') details.eligibility_criteria[0].field_type = value
    else if (field === 'operator') details.eligibility_criteria[0].operator = value
    else if (field === 'evaluation_support') details.eligibility_criteria[0].evaluation_support = value
    else details.eligibility_criteria[0].verification_status = value
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(details),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/scheme information could not be read/i)
    expect(screen.queryByText(value)).not.toBeInTheDocument()
  })

  it('passes an AbortSignal to search and suppresses cancellation errors', async () => {
    const signals: AbortSignal[] = []
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      if (url.endsWith('/api/v1/schemes/search')) {
        const signal = init?.signal as AbortSignal
        signals.push(signal)
        if (signals.length === 1) {
          return new Promise<Response>((_resolve, reject) => {
            signal.addEventListener('abort', () => reject(new DOMException('Request aborted', 'AbortError')), { once: true })
          })
        }
        return Promise.resolve(jsonResponse({ items: [searchItem('SCH-KA-CURRENT')], next_cursor: null }))
      }
      return Promise.resolve(jsonResponse(detailResponse()))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    submitSearch('cancel this request')
    await waitFor(() => expect(signals).toHaveLength(1))
    submitSearch('current search')

    expect(signals[0].aborted).toBe(true)
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-CURRENT/ })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('loads details and displays a safe 404 message', async () => {
    installApiFetch(() => jsonResponse({ items: [searchItem()], next_cursor: null }), () => jsonResponse({ detail: 'raw detail' }, 404))
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/no longer available/i)
    expect(screen.queryByText('raw detail')).not.toBeInTheDocument()
  })

  it('does not let an older search response overwrite a newer category search', async () => {
    const pending: Array<(response: Response) => void> = []
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      return new Promise<Response>((resolve) => pending.push(resolve))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    submitSearch('slow old query')
    fireEvent.click(screen.getByRole('button', { name: 'Browse Education schemes' }))

    await waitFor(() => expect(pending).toHaveLength(2))
    pending[1](jsonResponse({ items: [searchItem('SCH-KA-NEW')], next_cursor: null }))
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-NEW/ })).toBeInTheDocument()
    pending[0](jsonResponse({ items: [searchItem('SCH-KA-OLD')], next_cursor: null }))
    await waitFor(() => expect(screen.queryByRole('button', { name: /Scheme SCH-KA-OLD/ })).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: /Scheme SCH-KA-NEW/ })).toBeInTheDocument()
  })

  it('keeps planned language labels and accessible keyboard form submission', async () => {
    installApiFetch(() => jsonResponse({ items: [searchItem()], next_cursor: null }))
    render(<App />)
    expect(screen.getByText(/Interface translations: Available/i)).toBeInTheDocument()
    const input = screen.getByRole('textbox', { name: /describe what kind of support/i })
    expect(input).toHaveAccessibleName('Describe what kind of support you are looking for')
    fireEvent.change(input, { target: { value: 'keyboard search' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', charCode: 13 })
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ })).toBeInTheDocument()
  })

  it('supports /search category selection, active filter chips, and clearing search restores clean state', async () => {
    window.history.replaceState(null, '', '/search')
    const fetchMock = installApiFetch(() => jsonResponse({ items: [searchItem()], next_cursor: null }))
    render(<App />)
    const pensionBtn = screen.getByRole('button', { name: 'Browse Pension schemes' })
    fireEvent.click(pensionBtn)
    await waitFor(() => expect(pensionBtn).toHaveAttribute('aria-pressed', 'true'))
    expect(screen.getByRole('button', { name: /Clear filter/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Clear all/i })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Clear all/i }))
    await waitFor(() => expect(pensionBtn).toHaveAttribute('aria-pressed', 'false'))
    expect(screen.queryByRole('heading', { name: 'Schemes to explore' })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalled()
  })

  it('submits suggestion chips and shows RESEARCH PREVIEW banner when research_mode is active', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      if (url.endsWith('/api/v1/health/mode')) return Promise.resolve(jsonResponse({ research_mode: true }))
      if (url.endsWith('/api/v1/schemes/search')) {
        const body = JSON.parse(String(init?.body)) as Record<string, unknown>
        if (body.query === 'gas connection') {
          return Promise.resolve(jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001', { verification_status: 'unverified' })], next_cursor: null }))
        }
        return Promise.resolve(jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001', { verification_status: 'unverified' })], next_cursor: null }))
      }
      if (url.includes('/api/v1/schemes/')) return Promise.resolve(jsonResponse(detailResponse('SCH-IN-PMUY-0001')))
      return Promise.resolve(jsonResponse({}, 404))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    expect(await screen.findByText(/RESEARCH PREVIEW/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'gas connection' }))
    expect(await screen.findByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ })).toBeInTheDocument()
    expect(screen.getByText(/Research Preview \(Unverified\)/)).toBeInTheDocument()
  })

  it('renders expanded scheme detail sections including department, portal, source label, and unresolved gaps', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem()], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-KA-0001')),
    )
    render(<App />)
    submitSearch('education')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-KA-0001/ }))
    expect(await screen.findByRole('heading', { name: 'Implementing department / authority' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Who the scheme is intended for' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Official application portal' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Research & review status' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Unresolved information & policy questions' })).toBeInTheDocument()
    expect(screen.getByText('Official summary / portal')).toBeInTheDocument()
  })

  it('navigates to /schemes/:schemeId on card click, restores search context on Back, and supports popstate', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001')], next_cursor: null }),
      () => jsonResponse(detailResponse('SCH-IN-PMUY-0001')),
    )
    render(<App />)
    submitSearch('gas connection')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ }))
    await waitFor(() => expect(window.location.pathname).toBe('/schemes/SCH-IN-PMUY-0001'))
    expect(await screen.findByRole('heading', { name: 'Scheme SCH-IN-PMUY-0001' })).toBeInTheDocument()

    // Back to search results preserves query and results
    fireEvent.click(screen.getByRole('button', { name: /Back to search results/i }))
    await waitFor(() => expect(window.location.pathname).toBe('/'))
    expect(screen.getByRole('textbox', { name: /describe what kind of support/i })).toHaveValue('gas connection')
    expect(screen.getByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ })).toBeInTheDocument()

    // Browser forward/back via popstate
    window.history.pushState(null, '', '/schemes/SCH-IN-PMUY-0001')
    fireEvent(window, new PopStateEvent('popstate'))
    expect(await screen.findByRole('heading', { name: 'Scheme SCH-IN-PMUY-0001' })).toBeInTheDocument()
  })

  it('loads direct /schemes/:schemeId URL and handles unknown scheme 404 cleanly', async () => {
    window.history.replaceState(null, '', '/schemes/SCH-UNKNOWN-9999')
    installApiFetch(
      () => jsonResponse({ items: [], next_cursor: null }),
      () => jsonResponse({ detail: 'Scheme not found.' }, 404),
    )
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Scheme not found' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Browse all schemes/i })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Back to main site/i }).length).toBeGreaterThanOrEqual(1)
  })

  it('navigates from /discover back to main site while preserving research mode', async () => {
    window.history.replaceState(null, '', '/discover?q=ration')
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health')) return Promise.resolve(jsonResponse(health))
      if (url.endsWith('/api/v1/health/mode')) return Promise.resolve(jsonResponse({ research_mode: true }))
      if (url.endsWith('/api/v1/schemes/search')) {
        return Promise.resolve(jsonResponse({ items: [searchItem('SCH-KA-ANNA-BHAGYA-0001', { verification_status: 'unverified' })], next_cursor: null }))
      }
      return Promise.resolve(jsonResponse({}, 404))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    expect(await screen.findByText(/RESEARCH PREVIEW/)).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-ANNA-BHAGYA-0001/ })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Back to main site/i }))
    await waitFor(() => expect(window.location.pathname).toBe('/'))
    expect(screen.getByText(/RESEARCH PREVIEW/)).toBeInTheDocument()
  })

  it('renders origin-aware breadcrumbs on /, /search, /explore, and /schemes/:schemeId with state isolation', async () => {
    installApiFetch(
      (body) => {
        if (body.query === 'gas connection') {
          return jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001')], next_cursor: null })
        }
        if (Array.isArray(body.categories) && body.categories.includes('health')) {
          return jsonResponse({ items: [searchItem('SCH-IN-ABPMJAY-0001', { categories: ['health'] })], next_cursor: null })
        }
        return jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001'), searchItem('SCH-IN-ABPMJAY-0001', { categories: ['health'] })], next_cursor: null })
      },
      () => jsonResponse(detailResponse('SCH-IN-PMUY-0001')),
    )
    render(<App />)

    // 1. Homepage breadcrumb: Home (aria-current="page")
    const homeCrumbNav = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(homeCrumbNav.querySelector('[aria-current="page"]')).toHaveTextContent('Home')

    // 2. Homepage search stays on /, opens details, and returns with search preserved
    submitSearch('gas connection')
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ }))
    await waitFor(() => expect(window.location.pathname).toBe('/schemes/SCH-IN-PMUY-0001'))

    let detailsCrumbNav = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(detailsCrumbNav.querySelector('[aria-current="page"]')).toHaveTextContent('Scheme SCH-IN-PMUY-0001')
    fireEvent.click(screen.getByRole('button', { name: /Back to search results/i }))
    await waitFor(() => expect(window.location.pathname).toBe('/'))
    expect(screen.getByRole('textbox', { name: /describe what kind of support/i })).toHaveValue('gas connection')

    // 3. SearchPanel Explore button goes to /explore, then Healthcare (/explore/healthcare)
    fireEvent.click(screen.getByRole('button', { name: 'Explore' }))
    await waitFor(() => expect(window.location.pathname).toBe('/explore'))
    fireEvent.click(screen.getByRole('button', { name: 'Browse Healthcare schemes' }))
    await waitFor(() => expect(window.location.pathname).toBe('/explore/healthcare'))
    fireEvent.click(await screen.findByRole('button', { name: /Scheme SCH-IN-ABPMJAY-0001/ }))
    await waitFor(() => expect(window.location.pathname).toBe('/schemes/SCH-IN-ABPMJAY-0001'))

    // Scheme details breadcrumb from Explore category: Home > Explore > Healthcare > [Scheme Name]
    detailsCrumbNav = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(detailsCrumbNav).toHaveTextContent('Explore')
    expect(detailsCrumbNav).toHaveTextContent('Healthcare')
    fireEvent.click(screen.getByRole('button', { name: 'Healthcare' }))
    await waitFor(() => expect(window.location.pathname).toBe('/explore/healthcare'))

    // 4. Verify homepage Search state ('gas connection') was NOT overwritten by Explore!
    fireEvent.click(screen.getByRole('button', { name: /Back to main site/i }))
    await waitFor(() => expect(window.location.pathname).toBe('/'))
    expect(screen.getByRole('textbox', { name: /describe what kind of support/i })).toHaveValue('gas connection')
    expect(screen.getByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ })).toBeInTheDocument()
  })

  it('supports /explore/location/KA jurisdiction browsing and empty category state', async () => {
    window.history.replaceState(null, '', '/explore/location/KA')
    installApiFetch((body) => {
      if (body.jurisdiction) {
        return jsonResponse({ items: [searchItem('SCH-KA-SHAKTI-0001')], next_cursor: null })
      }
      return jsonResponse({ items: [], next_cursor: null })
    })
    render(<App />)
    expect(await screen.findByRole('button', { name: /Scheme SCH-KA-SHAKTI-0001/ })).toBeInTheDocument()
    const crumbNav = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(crumbNav.querySelector('[aria-current="page"]')).toHaveTextContent('Karnataka (KA)')

    // Clicking empty Education category shows honest empty state
    fireEvent.click(screen.getByRole('button', { name: 'Browse Education schemes' }))
    await waitFor(() => expect(window.location.pathname).toBe('/explore/education'))
    expect(await screen.findByRole('heading', { name: 'No schemes found' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Back to Explore/i })).toBeInTheDocument()
  })

  it('renders homepage search results immediately below search and above Explore by Category without auto-loading', async () => {
    installApiFetch(
      () => jsonResponse({ items: [searchItem('SCH-IN-PMUY-0001')], next_cursor: null }),
    )
    const { container } = render(<App />)
    // No search results area before search is submitted
    expect(container.querySelector('#results')).not.toBeInTheDocument()

    submitSearch('gas connection')
    expect(await screen.findByRole('button', { name: /Scheme SCH-IN-PMUY-0001/ })).toBeInTheDocument()

    const resultsEl = container.querySelector('#results')!
    const categoriesEl = container.querySelector('#categories')!
    expect(resultsEl).toBeInTheDocument()
    expect(categoriesEl).toBeInTheDocument()
    // DOCUMENT_POSITION_FOLLOWING (4) means #categories comes AFTER #results
    expect(resultsEl.compareDocumentPosition(categoriesEl) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    // Clear all removes #results and restores clean homepage
    fireEvent.click(screen.getByRole('button', { name: /Clear all/i }))
    await waitFor(() => expect(container.querySelector('#results')).not.toBeInTheDocument())
  })

  it('renders the editorial About SurakshaSetu section with four principles and disclaimer', () => {
    installApiFetch()
    render(<App />)
    expect(screen.getByRole('heading', { name: 'About SurakshaSetu' })).toBeInTheDocument()
    expect(screen.getByText('Making government benefits easier to discover and understand.')).toBeInTheDocument()
    expect(screen.getByText('Source-backed information')).toBeInTheDocument()
    expect(screen.getByText('Transparent research and human review')).toBeInTheDocument()
    expect(screen.getByText('Citizen-focused scheme discovery')).toBeInTheDocument()
    expect(screen.getByText('Multilingual accessibility')).toBeInTheDocument()
  })
})
