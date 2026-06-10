Implement or improve one bounded stage of the local video-worker POC.

Before editing, inspect worker models, provider interfaces, checkpoint format, CLI, and tests.

Constraints:
- no live AWS/provider calls in tests,
- no shell command strings,
- strict media validation before paid operations,
- deterministic fake providers,
- hash-validated checkpoints,
- typed errors and bounded timeouts,
- tiny generated FFmpeg fixtures.

Implement only the requested stage, add focused tests, and run Ruff, mypy, and relevant pytest tests.
