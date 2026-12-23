# Contributing

Framepilot is a Windows desktop application. Ordinary development and tests
run on Windows 10 or later with Python 3.13 and Node.js 20 or later.

## Setup

```powershell
npm run setup
npm test
```

`npm test` uses fakes only. It does not capture the real desktop, inject
input, or call OpenAI.

Deliberate Windows and paid checks live in `backend/manual/` and require an
explicit flag. See `docs/manual-checklist.md`.

## Rules

- Keep credentials, personal captures, run databases, and `.env` files out of
  source control, fixtures, screenshots, and diagnostic output.
- Keep live API calls and real desktop automation out of the ordinary test
  suite.
- Preserve loopback-only serving, Credential Manager storage, and the
  emergency pause/stop path.
- Document user-visible behavior in `README.md`. `SPEC.md` is the v0 design
  record.

## Pull requests

Describe the user-visible change, the checks you ran, and any remaining
Windows or provider limitations. A mock or UI screenshot does not establish
game or application support.
