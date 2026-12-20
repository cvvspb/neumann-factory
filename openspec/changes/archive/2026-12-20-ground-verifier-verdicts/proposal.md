## Why

A configured check can pass without exercising the delivery's core behavior.
In the Ansible play-iterator evaluation, the Verifier identified the relevant
scenarios and tried focused diagnostics. Missing dependencies stopped both
attempts. The Verifier approved by inspection, and the independent grader
subsequently showed that the candidate failed all four fix tests.

## What Changes

- The Verifier owns each diagnostic through a result or a concrete blocker.
  It pursues practical alternatives within its authority and resumes the
  diagnostic when a blocker is cleared.
- A passing verdict requires support for each core requirement of the accepted
  delivery. If a core requirement remains unresolved, the Verifier reports
  `inconclusive` and identifies the evidence needed. A demonstrated acceptance
  failure warrants `fail`.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines who owns diagnostic work and how evidence
  for core requirements determines the verdict.

## Impact

Update the Verifier role and the Coordinator workflow guidance at the point
where the Coordinator receives a blocker. Use the existing verdict, findings
and omissions to communicate the result. This is a review-judgment change
within the existing report, permissions and completion workflow.
