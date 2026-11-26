## Implementation

- [x] Select one checkout-local consumer or disable tracing, including dispatch hooks and saved retries.
- [x] Emit versioned run and worker metadata with separate role, runtime, observed model, tool activity and turn correlation.
- [x] Move EU publication, receipts and native content opt-ins into the LangSmith plugin and retain saved trace identities.
- [x] Document operator selection and the executable callback contract.
- [x] Test the normal CLI paths with a recording plugin, a fake worker and LangSmith absent. Cover plugin failure, off, local captures, completion and existing LangSmith settings.

## Verification

- [x] Independently verify the committed candidate against the accepted proposal, behavioural delta and design, then sync and archive the completed change.
