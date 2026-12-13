import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { EligibilityPanel } from './eligibility/EligibilityPanel'
import { AdminGovernancePanel } from './admin/AdminGovernancePanel'
import * as api from '../services/api'

describe('MVP Panels', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders EligibilityPanel fields and displays UNKNOWN preliminary result', async () => {
    vi.spyOn(api, 'evaluateSchemeEligibility').mockResolvedValueOnce({
      scheme_id: 'SCH-IN-PMAYU2-0001',
      outcome: 'unknown',
      authoritative: false,
      gates_passed: false,
      issues: [{ record_type: 'scheme', record_id: 'SCH-IN-PMAYU2-0001', reason_code: 'policy_inventory_incomplete' }],
      rule_ids: [],
      source_ids: [],
      evaluation_date: '2026-12-13',
      evaluated_at: '2026-12-13T10:00:00Z',
      scheme_result: null,
      vertical: 'blc',
    })

    render(
      <EligibilityPanel
        schemeId="SCH-IN-PMAYU2-0001"
        rules={[
          {
            rule_id: 'RULE-1',
            criterion_id: 'CRIT-1',
            description: 'Applicant age',
            field: 'applicant.age',
            field_type: 'integer',
            operator: 'greater_than_or_equal',
            expected_value: 18,
            unit: null,
            evaluation_support: 'supported',
            verification_status: 'unverified',
            effective_from: null,
            effective_until: null,
            source_ids: [],
          },
        ]}
      />
    )

    const input = screen.getByLabelText(/age/i)
    fireEvent.change(input, { target: { value: '25' } })
    fireEvent.click(screen.getByRole('button', { name: /evaluate eligibility/i }))

    await waitFor(() => {
      expect(screen.getByText(/UNKNOWN/i)).toBeInTheDocument()
      expect(screen.getByText(/Non-Authoritative \/ Preliminary/i)).toBeInTheDocument()
    })
  })

  it('renders AdminGovernancePanel and loads governance snapshot', async () => {
    vi.spyOn(api, 'fetchAdminGovernanceSnapshot').mockResolvedValueOnce({
      sources: [{ source_id: 'SRC-1', title: 'PMAY Guide', verification_status: 'unverified' }],
      geographyVersions: [],
      auditEvents: [],
    })

    render(<AdminGovernancePanel />)

    const tokenInput = screen.getByLabelText(/Bearer Token/i)
    fireEvent.change(tokenInput, { target: { value: 'test-token' } })
    fireEvent.click(screen.getByRole('button', { name: /Load Governance/i }))

    await waitFor(() => {
      expect(screen.getByText(/Sources \(1\)/i)).toBeInTheDocument()
    })
  })
})
