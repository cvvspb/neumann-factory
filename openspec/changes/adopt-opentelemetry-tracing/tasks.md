## Delivery checklist

- [ ] Verify native Claude parent propagation with a local OTLP receiver. Record real-runtime evidence separately from fixture results.
- [ ] Integrate optional factory spans and context propagation through the normal run and dispatch commands. Document selection, endpoint configuration, content defaults and off behaviour.
- [ ] Remove vendor-specific branches from run and dispatch logic. Exercise LangSmith alias/executable equivalence, legacy retries and an unmodified version 1 executable.
- [ ] Run the helper suite in temporary Git repositories and strictly validate the OpenSpec change. Verify each scenario against the delivered candidate.
