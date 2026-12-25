# Changelog

## Unreleased

- Add a copy icon on Execution details that copies the open Tool call, Response, or Errors view.
- Add a local `wait` function with model-specified `duration_ms`. It can be queued with other actions in the same turn, respects Maximum Input Duration, and is interruptible. Native computer `wait` remains a fixed 2-second pause.

## 0.1.0 — 2026-12-23

First public source release.

- Local Windows console for OpenAI computer-use runs
- Display selection, capture presets, pause/stop hotkeys, and run history
- API key storage in Windows Credential Manager
- Automated tests that use fakes only
