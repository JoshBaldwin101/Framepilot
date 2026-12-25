# Framepilot

**A computer-use agent for Windows that you can watch, interrupt, and replay.**

Give Framepilot a task in plain English. An OpenAI model sees screenshots of your selected display and uses the mouse and keyboard to act. You can step in mid-task, give it new instructions, then review the run frame by frame.

**Windows 10+** · **Python 3.13** · **React + TypeScript** · **FastAPI** · [MIT](LICENSE)

### Demo · Building a farmhouse in Minecraft

https://github.com/user-attachments/assets/b6d75315-d28b-487c-92d8-865867be1cb1

*Recorded run · gpt-6.1-terra (high) · 33 turns · ~$0.25 · Latency 10.2 s · Context 31,747 tokens · Cache hits 94%*

[Watch the MP4](docs/demo1_minecraft_farmhouse.mp4) · [Quick start](#quick-start) · [Architecture](#architecture) · [Controls](#controls) · [Testing](#testing)

Minecraft puts the feedback loop on display. A small turn changes where the next click will land. The next screenshot shows what actually happened. Framepilot records those frames so you can trace a missed placement back to the view the model had when it chose the action.

## Inside a run

| | What you can do |
| --- | --- |
| **Before** | Preview exactly what the model will see. Choose a display, resolution, model, and optional spending or turn limits. Preview stays local and costs nothing. |
| **During** | Follow the latest frame, monitor latency and estimated spend, or pause and add guidance without restarting the conversation. |
| **After** | Open a saved run, scrub through its screenshots, and inspect individual steps alongside the model's responses. |

## Architecture

The React console and Python backend run on your PC. The backend sends screenshots and conversation content to OpenAI using your API key. There’s no Framepilot account or hosted Framepilot service.

```mermaid
flowchart TD
    UI["React console"] -->|Commands over HTTP| API["FastAPI"]
    API -->|Live updates over WebSocket| UI
    API <--> C["Run coordinator"]
    C -->|Screenshots and context| M["OpenAI API"]
    M -->|Actions or reply| C
    C -->|Keyboard and mouse actions| D["Windows desktop worker"]
    D -->|Fresh screenshots| C
    C --> R["Local run history"]
```

### What happens if you pause while the model is thinking?

Suppose the model is about to click **Save**. You pause the run, close the dialog, and resume. The old response arrives a moment later. A simple check for “running” would let that click land on whatever replaced the dialog.

Framepilot’s [run coordinator](backend/framepilot/core/coordinator.py) gives each request a generation number. Pausing advances the number. Before dispatching an action, the coordinator checks both the generation and the run state. The late click is discarded, even if you’ve already resumed.

### Code tour

| Component | Implementation |
| --- | --- |
| [Console client](frontend/src/api.ts) | Queues commands and receives live state updates over a WebSocket. |
| [FastAPI application](backend/framepilot/api/app.py) | Connects the console to the coordinator and switches between real and simulated desktop and model adapters. |
| [Desktop adapter](backend/framepilot/desktop/adapter.py) | Routes capture and input through a dedicated Windows worker. |
| [OpenAI adapter](backend/framepilot/provider/adapter.py) | Uses the asynchronous OpenAI SDK and leaves retry decisions to the coordinator. |
| [Cost estimator](backend/framepilot/spend/pricing.py) | Accounts for cached input, output, context length, and service tier. Completed runs keep their original rates. |

## Quick start

You’ll need Windows 10 or later, Python 3.13 available as `py -3.13`, Node.js 20+, and an OpenAI API key with access to a [supported model](#configuration).

```powershell
git clone https://github.com/JoshBaldwin101/Framepilot.git
cd Framepilot
npm run setup
npm start
```

Alternatively, download and extract the repository, then double-click [Framepilot.bat](Framepilot.bat). The batch launcher runs setup if dependencies are missing.

> [!WARNING]
> **Framepilot controls your real Windows desktop.** Display selection limits what the model sees. Keyboard shortcuts and focus changes can affect the entire session. Keep private information off the captured display. OpenAI processes screenshots and conversation content, and API usage is billed to your account.

### Try a first task

1. Open **Preferences** and save your API key.
2. Open a blank Notepad document on the selected display. Use **Preview** to check the capture.
3. In **Initial User Message**, enter `Type “Hello from Framepilot” in the blank Notepad document, then stop.`
4. Press **Start** and focus Notepad during the three-second countdown. Click the countdown to cancel.
5. Open **Runs** and compare the frames before and after the text appeared.

## Controls

| Action | Control |
| --- | --- |
| Pause or resume | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>F9</kbd> |
| Pause | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>F10</kbd> |
| Stop | Stop button in the console |
| Redirect the agent | Add **Guidance** for the next turn. |
| Inspect the live run | Focus the Framepilot console to hold input and new API requests. Switch away to continue from a fresh capture unless paused or stopped. |
| Copy execution details | Open **Tool call**, **Response**, or **Errors**, then use the copy icon to put that view on the clipboard. |

When the model replies without requesting an action, Framepilot releases input and shows **Awaiting input**. Send guidance to continue the same run. **Reset conversation** clears active messages and tool history while preserving prompts, settings, past runs, and spend.

The model can queue a local `wait` with a chosen `duration_ms` alongside other actions in the same turn. Framepilot runs those calls in order, idles for the requested time, then captures one screenshot. Native computer `wait` still pauses for 2 seconds. Local waits honor **Maximum Input Duration** and stop if you pause or stop the run.

## Configuration

<details>
<summary><strong>Models, capture settings, and budgets</strong></summary>

| Setting | Options |
| --- | --- |
| Model | `gpt-6-luna`, `gpt-6.1-terra` (default), `gpt-6.2-sol` |
| Capture | 360p, 480p, 540p, 720p, 900p, 1080p (default), 1440p, or native |
| Display | Change while paused or idle |
| Reasoning | Model-specific effort levels. Sol requires an effort above `none`. |
| Fast mode | Requests the Fast service tier |
| Context budget | Defaults to 272,000 input tokens |
| Maximum USD / turns | Optional pause thresholds. Leave blank for unlimited runs. |
| System Prompt | Persistent instructions for the conversation |

A request already in flight can take spending past the USD threshold. Estimates use the [versioned price table](backend/framepilot/spend/pricing.py) and cover Framepilot usage only. Check your OpenAI account for actual charges.

</details>

<details>
<summary><strong>Startup and API keys</strong></summary>

Setup creates a Python virtual environment and installs backend and frontend dependencies from lockfiles. The [launcher](scripts/start.mjs) builds the frontend when needed and starts a single backend worker on `127.0.0.1:8765`. It checks a unique startup token before opening the browser and exits if the port is occupied. Set `FRAMEPILOT_PORT` to change the port. Close the launcher or press Ctrl+C to shut down.

Framepilot checks Windows Credential Manager first, then the `OPENAI_API_KEY` environment variable, then a local `.env` file. Manage the saved credential in **Preferences**. The backend never returns the stored key to the browser. You can browse saved runs without a key.

For the file fallback, copy `.env.example` to `.env` and keep it out of source control.

</details>

<details>
<summary><strong>Local history and deletion</strong></summary>

Framepilot stores data under `%LOCALAPPDATA%\Framepilot\`. Screenshots and replay files may contain private information.

- `framepilot.db` stores the run index, preferences, and spending records.
- `runs\<run-id>\` holds screenshots and replay files for one run.

Stop any active run, then use **Preferences → Clear All Runs** to delete run folders and history. This keeps spending records, prompts, preferences, and credentials.

To remove the database and run files together, close Framepilot and delete the data directory. Remove the saved key separately in Preferences or Windows Credential Manager.

</details>

## Testing

```powershell
npm test
```

The Python and TypeScript suites use simulated desktop and model adapters. They run without controlling your desktop or spending API credit. Real Windows input, capture, and paid API checks require explicit opt-in flags. See the [manual test checklist](docs/manual-checklist.md).

## Windows limitations

- **Elevated windows** can block the emergency hotkeys. Framepilot refuses to send input while an elevated window has focus.
- **Exclusive fullscreen** can produce black frames. Use borderless windowed mode. Mouse sensitivity and raw input can also affect camera movement.
- **Abrupt shutdown** of Windows or the desktop worker can leave a key held down.
- **Task completion** depends on the model and application. A delivered input alone cannot confirm that the intended action succeeded.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE) · [Trademark notice](NOTICE)
