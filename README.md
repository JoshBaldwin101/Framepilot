

https://github.com/user-attachments/assets/b6d75315-d28b-487c-92d8-865867be1cb1

# Framepilot

Local Windows console for giving an OpenAI model a task, watching it operate
one selected display, interrupting it, and inspecting what happened.

Framepilot runs on your PC. You supply the OpenAI API key. There is no hosted
Framepilot backend and no product sign-in.

## Demo

Minecraft farmhouse run, recorded from the Framepilot console.

[![Framepilot building a Minecraft farmhouse](docs/demo1_minecraft_farmhouse.jpg)](docs/demo1_minecraft_farmhouse.mp4)

[Watch the demo video](docs/demo1_minecraft_farmhouse.mp4)

## Before you start

Framepilot can photograph a selected display and send keyboard and mouse input
to the shared Windows desktop. Screenshots and conversation content go to
OpenAI. Local run files may contain private information.

- A selected display limits what is photographed.
- Keyboard shortcuts, focus changes, and other desktop side effects still
  apply to the rest of the session.
- Framepilot is not a sandbox and does not promise zero data retention.
- API usage is billed to your OpenAI account.

Keep secrets, password managers, and private documents off the selected
display while a run is active.

## Requirements

- Windows 10 or later
- Python 3.13, available as `py -3.13`
- Node.js 20 or later
- An OpenAI API key with access to GPT-6 Luna (`gpt-6-luna`), GPT-6.1 Terra
  (`gpt-6.1-terra`), or GPT-6.2 Sol (`gpt-6.2-sol`)

## Install

Clone or download this repository, then from the repository root:

```powershell
npm run setup
```

Setup creates `.venv` with Python 3.13, installs the pinned backend lockfile,
and installs the frontend from `frontend/package-lock.json`.

## Start

Double-click `Framepilot.bat`, or run:

```powershell
npm start
```

If dependencies are missing, the launcher runs setup first. It then builds the
frontend if needed, starts one backend worker on `127.0.0.1:8765`, waits until
that process answers with its own nonce, and opens the local URL once. If the
port is occupied, it stops instead of attaching to another process.

Close the launcher window or press Ctrl+C to stop.

The default port can be changed with `FRAMEPILOT_PORT`. Framepilot binds to
loopback only.

## API key

Enter, replace, or remove the key in Preferences. Framepilot stores a saved
key in Windows Credential Manager.

Lookup order:

1. Saved Windows credential
2. Process environment variable `OPENAI_API_KEY`
3. Local `.env` file

Copy `.env.example` to `.env` only if you want the file fallback. Framepilot
never edits `.env` and never returns the key to the browser. A missing key
blocks Start and leaves saved history available.

Do not commit `.env`. If a key is exposed, revoke it in the OpenAI dashboard.

## First run

1. Open Preferences and save your API key.
2. Choose the display Framepilot should photograph.
3. Choose a capture resolution. The default is 1080p.
4. Enter an Initial User Message. The faded `Task: Collect wood` text is a
   placeholder and is never sent.
5. Optionally set a System Prompt, model, reasoning effort, and run limits.
6. Press Start. A countdown runs first (3 seconds by default). Click the
   countdown to cancel.

Preview captures the selected display at the configured resolution and shows
it in the viewer. Preview does not start a run, call the API, or add a
filmstrip frame.

## Console

| Control | Role |
| --- | --- |
| Display | Monitor to capture. Changing it requires a paused or idle session |
| Capture | 360p, 480p, 540p, 720p, 900p, 1080p (default), 1440p, or native |
| Model | `gpt-6-luna`, `gpt-6.1-terra` (default), or `gpt-6.2-sol` |
| Reasoning | Effort allowed by the selected model. Sol does not offer `none` |
| Fast mode | Uses the Fast service tier when enabled |
| Context budget | App-side input budget. Default 272,000 |
| Maximum USD / turns | Optional pause thresholds. Blank means unlimited |
| System Prompt | Persistent guidance for the conversation |
| Initial User Message | First user task |
| Runs | Browse earlier runs and steps |
| Guidance | Extra user message for the next turn |

A USD threshold is a pause trigger. One in-flight request can still exceed it.

Spend figures are estimates from the 22 December 2026 price table in
`backend/framepilot/spend/pricing.py`. They cover Framepilot usage only and do
not reconcile an OpenAI invoice. Completed runs keep the rates that applied
when they were recorded.

## Controls

- Start, Pause, Resume, Stop, Reset conversation
- Physical `Ctrl+Alt+F9` toggles pause
- Physical `Ctrl+Alt+F10` stops
- Start countdown defaults to 3 seconds

A reply with no tool calls releases input and sets **Awaiting input**.
Guidance continues the same run. Focusing the Framepilot console holds input
and new API requests. Leaving the console captures a fresh frame and continues
unless the run was explicitly paused or stopped.

Reset conversation clears the active messages and tool history. Prompts,
settings, past records, and spend remain.

## Data

Local files live under `%LOCALAPPDATA%\Framepilot\`:

- `framepilot.db` — run index, preferences, and spending records
- `runs\<run-id>\` — screenshots and replay files for that run

Clear All Runs in Preferences deletes run folders and history after
confirmation. Spending records, prompts, preferences, and credentials remain.
Stop an active run before clearing history.

You can also delete `%LOCALAPPDATA%\Framepilot\` yourself after Framepilot is
closed. That removes local history and preferences. The saved API key stays in
Windows Credential Manager until you remove it in Preferences.

## Tests

Ordinary tests use fakes only:

```powershell
npm test
```

Deliberate Windows and paid checks live in `backend/manual/` and require an
explicit flag. See [docs/manual-checklist.md](docs/manual-checklist.md).

## Known limits

- Exclusive fullscreen games may capture black. Use a borderless window.
- Relative mouse motion in a captured game depends on sensitivity and raw
  input.
- The emergency hook cannot see keys while an elevated window is focused.
  Framepilot refuses to inject in that case.
- If the desktop worker or Windows dies abruptly, a key may remain down.
- Gameplay success is not guaranteed. Input delivery is not the same as
  completing the task.
- This repository is a source distribution. It is not a signed installer.

## Documentation

- [SPEC.md](SPEC.md) — v0 design record
- [docs/manual-checklist.md](docs/manual-checklist.md) — Windows and paid checks
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup
- [SECURITY.md](SECURITY.md) — security notes and reporting
- [CHANGELOG.md](CHANGELOG.md) — release notes

## License

[MIT](LICENSE). See [NOTICE](NOTICE) for trademark notes.
