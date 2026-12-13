# Beneficiary Application Guide

## Overview
SurakshaSetu provides a beneficiary-facing React application for discovering government schemes, inspecting scheme details, and running preliminary eligibility checks.

## User Flow
1. **Discover Schemes**: Search by keyword or browse by canonical category (`POST /api/v1/schemes/search`).
2. **Inspect Scheme Details**: View benefits, eligibility criteria, required documents, application steps, and source verification status (`GET /api/v1/schemes/{scheme_id}`). Unverified official information is clearly labeled.
3. **Preliminary Eligibility Check**: Use `EligibilityPanel` to enter self-declared facts (and select a PMAY-U 2.0 vertical where applicable) and submit to `POST /api/v1/schemes/{scheme_id}/eligibility/evaluate`.
4. **Understand Results**:
   - **PASS / FAIL / UNKNOWN** outcomes are rendered with gate status (`gates_passed`, `authoritative`).
   - Self-declared or unattested evaluations are explicitly marked **Non-Authoritative / Preliminary** and never substitute for government approval.
