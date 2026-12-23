# Security

Framepilot is a local Windows console that can capture a selected display and
inject keyboard and mouse input. Treat a running session as you would any
other program that can operate your desktop.

## What Framepilot does

- Serves the console on loopback only (`127.0.0.1`).
- Stores an OpenAI API key in Windows Credential Manager when you save it in
  Preferences.
- Sends screenshots and conversation content to OpenAI when a run is active.
- Writes local run files under `%LOCALAPPDATA%\Framepilot\`. Those files can
  contain private screen content and task text.

A selected display limits what is photographed. Keyboard shortcuts, focus
changes, and other desktop side effects still apply to the shared Windows
session. Framepilot is not a sandbox.

## Secrets

Never commit, paste, or attach:

- `.env` files
- API keys
- Windows Credential Manager exports
- Run folders, screenshots, or `framepilot.db`

If a key is exposed, revoke it in the OpenAI dashboard and create a new one.

## Reporting a vulnerability

Report security issues privately to the repository maintainer. Include the
affected version, Windows version, and a description of the impact. Do not
include API keys, personal screenshots, or exploit payloads that would operate
someone else's machine.

Please give the maintainer a chance to investigate before any public
disclosure.
