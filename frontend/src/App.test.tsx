import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

describe('SurakshaSetu frontend foundation', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals() })

  it('renders the main navigation, category content, and planned language labels', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'healthy', service: 'surakshasetu-backend', version: '0.1.0' }) }))
    render(<App />)

    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /closer than you think/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /education: browse category/i })).toBeInTheDocument()
    expect(screen.getByText('Kannada, Hindi, Tamil & Telugu')).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByRole('status', { name: /backend connected/i }).length).toBeGreaterThan(0))
  })

  it('keeps the search input usable and explains that results are not live', () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<App />)
    const input = screen.getByRole('textbox', { name: /describe what kind of support/i })
    fireEvent.change(input, { target: { value: 'education support' } })
    expect(input).toHaveValue('education support')
    fireEvent.click(screen.getByRole('button', { name: 'Explore' }))
    expect(screen.getByRole('status', { name: 'Search message' })).toHaveTextContent(/search is being prepared/i)
    expect(screen.getByText(/search results not yet available/i)).toBeInTheDocument()
  })

  it('shows an unavailable state when the backend health request fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<App />)
    await waitFor(() => expect(screen.getAllByText(/backend unavailable/i).length).toBeGreaterThan(0))
  })

  it('opens the mobile navigation and links to the expected sections', () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<App />)
    const menuButton = screen.getByRole('button', { name: 'Toggle navigation' })
    fireEvent.click(menuButton)
    expect(menuButton).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Discover benefits' })).toHaveAttribute('href', '#discover')
    fireEvent.click(screen.getByRole('link', { name: 'How it works' }))
    expect(menuButton).toHaveAttribute('aria-expanded', 'false')
  })
})
