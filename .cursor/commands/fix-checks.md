Run checks relevant to the changed files and fix failures.

Order:
1. formatter/check,
2. linter,
3. type checker,
4. focused unit tests,
5. related integration tests,
6. production build or Terraform validate when applicable.

Do not blindly run every monorepo command first. Do not modify tests to conceal a product bug. Report each command and actual result.
