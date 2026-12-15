import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi, beforeEach } from 'vitest'
import { EligibilityPanel } from './eligibility/EligibilityPanel'
import { AdminGovernancePanel } from './admin/AdminGovernancePanel'
import * as api from '../services/api'

describe('MVP Panels', () => {
  afterEach(() => {
    cleanup()
  })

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

  it('submits geographic coverage approval and town notification in AdminGovernancePanel', async () => {
    vi.spyOn(api, 'approveGeographicCoverage').mockResolvedValueOnce({
      dataset_version_id: 'GEO-2026-01',
      coverage_complete: true,
    })
    vi.spyOn(api, 'submitTownNotification').mockResolvedValueOnce({
      notification_id: 'TN-123',
      notification_number: 'UDD-2026-01',
      state_or_ut: 'Karnataka',
      town_name: 'New Town',
      verification_status: 'unverified',
    })

    render(<AdminGovernancePanel />)

    fireEvent.change(screen.getByLabelText(/Dataset Version ID/i), { target: { value: 'GEO-2026-01' } })
    fireEvent.change(screen.getByLabelText(/Approval Rationale/i), { target: { value: 'Verified by approver' } })
    fireEvent.click(screen.getByRole('button', { name: /Submit Coverage Decision/i }))

    await waitFor(() => {
      expect(screen.getByText(/Coverage decision recorded for GEO-2026-01/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/Notification Number/i), { target: { value: 'UDD-2026-01' } })
    fireEvent.change(screen.getByLabelText(/Issuing Authority/i), { target: { value: 'UDD' } })
    fireEvent.change(screen.getByLabelText(/State or UT/i), { target: { value: 'Karnataka' } })
    fireEvent.change(screen.getByLabelText(/Town Name/i), { target: { value: 'New Town' } })
    fireEvent.change(screen.getByLabelText(/Publication Date/i), { target: { value: '2026-01-01' } })
    fireEvent.change(screen.getByLabelText(/Effective Date/i), { target: { value: '2026-01-15' } })
    fireEvent.change(screen.getByLabelText(/Source URL/i), { target: { value: 'https://example.invalid/n.pdf' } })
    fireEvent.click(screen.getByRole('button', { name: /Submit Town Notification/i }))

    await waitFor(() => {
      expect(screen.getByText(/New Town/i)).toBeInTheDocument()
      expect(screen.getByText(/UDD-2026-01/i)).toBeInTheDocument()
    })
  })

  it('validates age, renders state dropdown with UTs, shows residency helper text, and groups UNKNOWN issues', async () => {
    const evalSpy = vi.spyOn(api, 'evaluateSchemeEligibility').mockResolvedValueOnce({
      scheme_id: 'SCH-IN-PMAYU2-0001',
      outcome: 'unknown',
      authoritative: false,
      gates_passed: false,
      issues: [
        { record_type: 'scheme', record_id: 'SCH-IN-PMAYU2-0001', reason_code: 'policy_inventory_incomplete' },
        { record_type: 'rule', record_id: 'RULE-99', reason_code: 'custom_unknown_code' },
      ],
      rule_ids: [],
      source_ids: [],
      evaluation_date: '2026-12-13',
      evaluated_at: '2026-12-13T10:00:00Z',
      scheme_result: null,
      vertical: 'blc',
    })

    const baseRule = {
      criterion_id: 'CRIT-1',
      description: 'Test',
      operator: 'greater_than_or_equal' as const,
      expected_value: 18,
      unit: null,
      evaluation_support: 'supported' as const,
      verification_status: 'unverified' as const,
      effective_from: null,
      effective_until: null,
      source_ids: [],
    }

    render(
      <EligibilityPanel
        schemeId="SCH-IN-PMAYU2-0001"
        rules={[
          { ...baseRule, rule_id: 'R1', field: 'applicant.age', field_type: 'integer' },
          { ...baseRule, rule_id: 'R2', field: 'applicant.state_of_residence', field_type: 'string' },
          { ...baseRule, rule_id: 'R3', field: 'applicant.residency_exception', field_type: 'string' },
        ]}
      />
    )

    expect(screen.getByText(/Enter any applicable residency exception specified in the scheme guidelines/i)).toBeInTheDocument()

    const stateSelect = screen.getByLabelText(/State of residence/i)
    fireEvent.change(stateSelect, { target: { value: 'Ladakh' } })
    expect((stateSelect as HTMLSelectElement).value).toBe('Ladakh')

    const ageInput = screen.getByLabelText(/Age/i)
    fireEvent.change(ageInput, { target: { value: '25.5' } })
    fireEvent.click(screen.getByRole('button', { name: /Evaluate Eligibility/i }))
    expect(screen.getByText(/Please enter a valid age in whole years/i)).toBeInTheDocument()
    expect(evalSpy).not.toHaveBeenCalled()

    fireEvent.change(ageInput, { target: { value: '30' } })
    fireEvent.click(screen.getByRole('button', { name: /Evaluate Eligibility/i }))

    await waitFor(() => {
      expect(screen.getByText(/View detailed assessment \(2 issues\)/i)).toBeInTheDocument()
      expect(screen.getByText(/Conflicting or incomplete scheme rules/i)).toBeInTheDocument()
      expect(screen.getByText(/Other assessment issues/i)).toBeInTheDocument()
    })

    fireEvent.change(ageInput, { target: { value: '31' } })
    expect(screen.queryByTestId('eligibility-result')).not.toBeInTheDocument()
  })

  it('hides evaluation form and ISS selector when eligibility is disabled, unverified, or has no rules', () => {
    const { rerender } = render(
      <EligibilityPanel
        schemeId="SCH-IN-PMUY-0001"
        rules={[]}
        verificationStatus="unverified"
        eligibilityEnabled={false}
      />
    )
    expect(screen.getByText(/currently disabled/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Evaluate Eligibility/i })).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/Scheme Vertical/i)).not.toBeInTheDocument()

    rerender(
      <EligibilityPanel
        schemeId="SCH-IN-PMUY-0001"
        rules={[
          {
            rule_id: 'R1',
            criterion_id: 'C1',
            description: 'Age',
            field: 'applicant.age',
            field_type: 'integer',
            operator: 'greater_than_or_equal',
            expected_value: 18,
            unit: null,
            evaluation_support: 'supported',
            verification_status: 'reviewed',
            effective_from: null,
            effective_until: null,
            source_ids: [],
          },
        ]}
        verificationStatus="reviewed"
        eligibilityEnabled={true}
      />
    )
    expect(screen.getByRole('button', { name: /Evaluate Eligibility/i })).toBeInTheDocument()
    expect(screen.queryByLabelText(/Scheme Vertical/i)).not.toBeInTheDocument()
  })
})
