# Preserve design decisions through delivery

## Why

A fresh Coordinator can receive the correct file revisions and still miss a decision if the Designer left it in the conversation. Sometimes the conversation reveals that the existing product already does what the user needs.

## What Changes

- During acceptance, show where consequential agreements landed and correct omissions before handoff. Keep routine implementation choices delegated.
- Let the user close grilling after seeing existing behaviour solve their problem.
- During delivery, use the cost of waiting to decide when to interrupt. Explain the trade-off and keep independent work moving when a decision is needed.

## Capabilities

### New Capabilities

- `design-decision-continuity` covers the disposition of design decisions from grilling to delivery handoff.

## Impact

Extend the Designer, Coordinator and change workflow instructions. The examples exercise those instructions. This change needs no new runtime behaviour, decision register or consumer tooling.
