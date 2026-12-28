# Roadmap / contribution ideas

These are future enhancements, not implemented features. Discuss scope before a major change.

1. **Good first issue: contract coverage report.** Count observed optional fields and per-property validation failures across validly parsed batch records. Distinguish absent from null; do not log field values. Include fixtures and deterministic output tests.
2. **Help wanted: array bounds.** Add explicitly supported minItems and maxItems, reject negative/noninteger/reversed limits and misuse on non-array types, and test exact boundaries, empty arrays, and nullable array unions.
3. **Help wanted: nested evaluation summary.** Aggregate failures by normalized JSON Pointer path (array indexes represented explicitly as a separate aggregate dimension) and finding code. Preserve existing per-record details; test escaping, repeated failures, and zero findings.
