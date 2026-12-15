import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AssistantPanel } from './assistant/AssistantPanel'
import * as api from '../services/api'

describe('AssistantPanel & IntegrationStatusBadge', () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'fetchIntegrationStatus').mockResolvedValue({
      ai_reasoning: 'NOT_CONFIGURED',
      rag: 'CONFIGURED_AND_HEALTHY',
      language: 'CONFIGURED_BUT_UNAVAILABLE',
    })
  })

  it('renders integration status and example questions, and submits a source-backed query', async () => {
    vi.spyOn(api, 'queryAssistant').mockResolvedValueOnce({
      question: 'What is EWS limit?',
      scheme_id: 'SCH-IN-PMAYU2-0001',
      answer: 'EWS households have annual income up to Rs 3 lakh.',
      explanation_available: true,
      rag_available: true,
      citations: [
        {
          source_id: 'SRC-1',
          title: 'PMAY-U 2.0 Guidelines',
          url: 'https://pmay-urban.gov.in/guidelines.pdf',
          page_number: 4,
          verification_status: 'unverified',
        },
      ],
      retrieved_sources: [],
      limitations: ['Preliminary explanation only.'],
      authoritative_eligibility_decision: false,
    })

    render(<AssistantPanel initialSchemeId="SCH-IN-PMAYU2-0001" />)

    await waitFor(() => {
      expect(screen.getByText(/Not configured/i)).toBeInTheDocument()
      expect(screen.getByText(/Healthy/i)).toBeInTheDocument()
      expect(screen.getByText(/Unavailable/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/Ask a question/i), { target: { value: 'What is EWS limit?' } })
    fireEvent.click(screen.getByRole('button', { name: /Ask Assistant/i }))

    await waitFor(() => {
      expect(screen.getByText(/EWS households have annual income up to Rs 3 lakh./i)).toBeInTheDocument()
      expect(screen.getByText(/PMAY-U 2.0 Guidelines/i)).toBeInTheDocument()
      expect(screen.getByText(/unverified/i)).toBeInTheDocument()
    })
  })

  it('shows honest unavailable message when explanation_available is false', async () => {
    vi.spyOn(api, 'queryAssistant').mockResolvedValueOnce({
      question: 'Am I eligible?',
      scheme_id: null,
      answer: null,
      explanation_available: false,
      rag_available: false,
      citations: [],
      retrieved_sources: [],
      limitations: ['RAG retrieval service is unavailable.'],
      authoritative_eligibility_decision: false,
    })

    render(<AssistantPanel />)

    fireEvent.change(screen.getByLabelText(/Ask a question/i), { target: { value: 'Am I eligible?' } })
    fireEvent.click(screen.getByRole('button', { name: /Ask Assistant/i }))

    await waitFor(() => {
      expect(screen.getByText(/Assistant explanation is currently unavailable/i)).toBeInTheDocument()
      expect(screen.getByText(/RAG retrieval service is unavailable./i)).toBeInTheDocument()
    })
  })

  it('allows requesting an explanation of an existing eligibility result without altering it', async () => {
    vi.spyOn(api, 'queryAssistant').mockResolvedValueOnce({
      question: 'Explain my UNKNOWN eligibility result for SCH-IN-PMAYU2-0001.',
      scheme_id: 'SCH-IN-PMAYU2-0001',
      answer: 'UNKNOWN means required evidence is missing.',
      explanation_available: true,
      rag_available: true,
      citations: [],
      retrieved_sources: [],
      limitations: [],
      authoritative_eligibility_decision: false,
    })

    render(
      <AssistantPanel
        initialSchemeId="SCH-IN-PMAYU2-0001"
        eligibilitySummary={{ schemeId: 'SCH-IN-PMAYU2-0001', outcome: 'UNKNOWN', authoritative: false }}
      />
    )

    fireEvent.click(screen.getByRole('button', { name: /Explain This Eligibility Result/i }))

    await waitFor(() => {
      expect(screen.getByText(/UNKNOWN means required evidence is missing./i)).toBeInTheDocument()
    })
    expect(screen.getByText(/Non-Authoritative \/ Preliminary/i)).toBeInTheDocument()
  })
})
