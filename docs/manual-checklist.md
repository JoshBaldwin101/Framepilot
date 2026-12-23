# Manual Windows and paid checks

These checks are not part of `npm test`. Run them only when you intend to capture the real desktop, inject input, or spend API credit.

## Windows capture and emergency release

```powershell
.\.venv\Scripts\python.exe backend\manual\windows_checks.py --i-understand-this-captures-and-injects
```

Confirm:

1. Only the selected display is captured.
2. Center, corner, and drag points land within one physical pixel on the target window.
3. `Ctrl+Alt+F9` and `Ctrl+Alt+F10` release owned keys and buttons.
4. Focusing the console holds input.
5. Switching to another app does not pause the run.
6. While idle or paused, Preview shows a fresh screenshot of the selected display at the configured capture resolution, labelled as a preview and not added to the filmstrip. Start or Resume still captures its own observation.

## Paid provider probe

```powershell
.\.venv\Scripts\python.exe backend\manual\live_probe.py --i-understand-this-costs-money
```

Run once per model you intend to use. Record whether native computer calls and the four local functions coexist, whether `configuration_update` and `reasoning.context=all_turns` are accepted, and whether a repeated prefix reports cached reads.

## Desktop smoke test

With your permission, open a disposable text editor on the selected display, start a run whose task is to type a known sentence, then stop. Confirm the before and after frames and that Stop released input.

## Minecraft smoke test

Only with your permission, in a peaceful world. Record focus, capture, walking, turning, jumping, and sustained mining separately. Report what worked, what failed, and whether wood was actually collected. A mock or UI screenshot does not establish game support.
