Review the current git diff. Do not add features.

Prioritize:
1. correctness and data-loss bugs,
2. authentication/authorization and secret exposure,
3. cross-user S3/DynamoDB access,
4. idempotency, retries, timeouts, and interrupted jobs,
5. AWS fixed-cost or usage-amplification risks,
6. missing high-value tests,
7. unnecessary complexity.

For each confirmed issue, provide severity, file/location, failure scenario, and minimal fix. Fix confirmed issues only when asked. Do not produce style-only comments unless they affect maintainability or correctness.
