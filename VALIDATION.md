# Delivered package validation

Performed in the Cloud workspace using Python 3.12, Chromium, and a working local Docker daemon:

- 14 automated tests passed. Coverage includes all three demo investigations, repository path/secret/symlink exclusions, unseen and invalid citations, ambiguous edits, existing test protection, missing trailing newlines, stale repository rejection, API origin guards, review ZIP contents, missing keys, mocked Mistral action handling, retry/caching behavior, and bounded invalid model responses.
- Three synthetic demo cases executed through Docker: each reproduction failed on the original code, passed with the proposed correction, and passed four existing regression tests. The report is `artifacts/demo-evaluation.json`.
- Browser workflow checked with headless Chromium at desktop (1440 px) and mobile (390 px) widths: investigation, patch display, Docker verification, and evaluation report display. No JavaScript page errors or horizontal overflow on the tested screens.
- JavaScript syntax check passed.
- The downloadable ZIP was opened and checked for integrity and required files.

Not verified: live Mistral service/model access (no API key supplied), Windows/macOS launcher execution, arbitrary third-party repositories, or GitHub publication. Mistral calls were mocked in automated tests; the offline demo is scripted. No held-out real-world benchmark has been run. One dependency emits a deprecation warning about Starlette's HTTPX TestClient adapter; tests pass.

The project is a local portfolio demo with a configurable Mistral adapter. It is not a multi-user hosted service. Review generated patches and tests before publishing or adopting them.
