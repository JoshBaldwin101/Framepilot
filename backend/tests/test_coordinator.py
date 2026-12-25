import asyncio
import json
import time

from framepilot.core.coordinator import Coordinator
from framepilot.desktop.fake import FakeDesktop
from framepilot.provider.fake import FakeProvider, FakeResponse, computer_call, function_call, _usage


def make_coord(script=None):
    return Coordinator(desktop=FakeDesktop(), provider=FakeProvider(script), use_fake=True)


async def start_run(coord: Coordinator):
    coord.prefs.start_countdown_seconds = 0
    coord.runtime.draft["initial_user_message"] = "Collect logs."
    coord.runtime.draft["system_prompt"] = ""
    await coord.command("s1", None, "save_preferences", {"start_countdown_seconds": 0})
    await coord.command("s2", None, "update_draft", {"initial_user_message": "Collect logs."})
    await coord.command("s3", None, "start", {"controller_id": "tab"})
    for _ in range(50):
        if coord.runtime.state in {"awaiting_input", "paused", "stopped"}:
            break
        await asyncio.sleep(0.05)
    return coord.runtime.state


def test_save_fast_mode_preference():
    coord = make_coord()

    async def scenario():
        snapshot = await coord.command("fast", coord.runtime.revision, "save_preferences", {"fast_mode": True})
        assert snapshot["draft"]["fast_mode"] is True
        assert snapshot["applied"]["fast_mode"] is True
        assert snapshot["preferences"]["fast_mode"] is True

    asyncio.run(scenario())


def test_no_call_reply_awaits_input():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Need a hint?"}]}],
                usage=_usage(2000, 20, 0, 2000),
            )
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert coord.runtime.details.get("response") == "Need a hint?"
    assert coord.provider.requests[0]["reasoning"]["summary"] == "auto"


def test_response_details_keep_summary_and_message_separate():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[
                    {
                        "type": "reasoning",
                        "id": "rs_1",
                        "summary": [{"type": "summary_text", "text": "The inventory looks closed."}],
                        "encrypted_content": "opaque",
                    },
                    {"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Need a hint?"}]},
                ],
                usage=_usage(2000, 20, 0, 2000),
            )
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert coord.runtime.details.get("reasoning_summary") == "The inventory looks closed."
    assert coord.runtime.details.get("response") == "Need a hint?"
    assert "opaque" not in str(coord.runtime.details.get("reasoning_summary"))


def test_tool_turn_keeps_summary_when_there_is_no_message():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[
                    {
                        "type": "reasoning",
                        "id": "rs_1",
                        "summary": [
                            {"type": "summary_text", "text": "Open the inventory."},
                            {"type": "summary_text", "text": "Then collect wood."},
                        ],
                        "encrypted_content": "opaque",
                    },
                    computer_call("call1", [{"type": "keypress", "keys": ["E"]}]),
                ],
                usage=_usage(2000, 30, 0, 2000),
            )
        ]
    )
    async def scenario():
        coord.prefs.start_countdown_seconds = 0
        coord.runtime.draft["initial_user_message"] = "Collect logs."
        coord.runtime.draft["system_prompt"] = ""
        await coord.command("s1", None, "save_preferences", {"start_countdown_seconds": 0, "max_turns": 1})
        await coord.command("s2", None, "update_draft", {"initial_user_message": "Collect logs."})
        await coord.command("s3", None, "start", {"controller_id": "tab"})
        for _ in range(50):
            if coord.runtime.state in {"awaiting_input", "paused", "stopped"}:
                break
            await asyncio.sleep(0.05)
        return coord.runtime.state

    state = asyncio.run(scenario())
    assert state == "paused"
    assert coord.runtime.details.get("reasoning_summary") == "Open the inventory.\n\nThen collect wood."
    assert coord.runtime.details.get("response") is None


def _count_user_input_images(request: dict) -> int:
    images = 0
    for item in request.get("input") or []:
        if item.get("role") != "user":
            continue
        content = item.get("content")
        if isinstance(content, list):
            images += sum(1 for part in content if isinstance(part, dict) and part.get("type") == "input_image")
    return images


def _count_request_images(request: dict) -> int:
    images = 0
    for item in request.get("input") or []:
        content = item.get("content")
        if isinstance(content, list):
            images += sum(1 for part in content if isinstance(part, dict) and part.get("type") in {"input_image", "computer_screenshot"})
        output = item.get("output")
        if isinstance(output, dict) and output.get("type") == "computer_screenshot" and output.get("image_url"):
            images += 1
        if isinstance(output, list):
            images += sum(1 for part in output if isinstance(part, dict) and part.get("type") == "input_image")
    return images


def test_one_screenshot_after_all_calls_in_a_turn():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[
                    function_call("call1", "hold_keys", '{"keys":["w"],"duration_ms":20}'),
                    function_call("call2", "move_mouse_relative", '{"dx":4,"dy":0}'),
                    computer_call("call3", [{"type": "keypress", "keys": ["SPACE"]}]),
                ],
                usage=_usage(2000, 30, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Done."}]}],
                usage=_usage(3000, 10, 2000, 1000),
            ),
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert len(coord.runtime.frames) == 2
    assert coord.desktop.frame_counter == 2
    assert len(coord.provider.requests) >= 2
    assert _count_request_images(coord.provider.requests[1]) == 2
    outputs = [item for item in coord.runtime.history if item.get("type") in {"function_call_output", "computer_call_output"}]
    assert len(outputs) == 3
    assert all(isinstance(item.get("output"), str) or not any(part.get("type") == "input_image" for part in item.get("output") or []) for item in outputs if item.get("type") == "function_call_output")
    computer_output = next(item for item in outputs if item.get("type") == "computer_call_output")
    assert computer_output["output"]["image_url"].startswith("data:image/png;base64,")


def test_function_only_turn_attaches_one_final_screenshot():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[
                    function_call("call1", "hold_keys", '{"keys":["w"],"duration_ms":20}'),
                    function_call("call2", "hold_mouse", '{"button":"left","duration_ms":20}'),
                ],
                usage=_usage(2000, 30, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Done."}]}],
                usage=_usage(3000, 10, 2000, 1000),
            ),
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert len(coord.runtime.frames) == 2
    outputs = [item for item in coord.runtime.history if item.get("type") == "function_call_output"]
    assert len(outputs) == 2
    first_images = [part for part in outputs[0]["output"] if isinstance(part, dict) and part.get("type") == "input_image"]
    second_images = [part for part in outputs[1]["output"] if isinstance(part, dict) and part.get("type") == "input_image"]
    assert first_images == []
    assert len(second_images) == 1
    assert _count_request_images(coord.provider.requests[1]) == 2


def test_function_call_then_await():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[function_call("call1", "hold_keys", '{"keys":["w","space"],"duration_ms":850}')],
                usage=_usage(2000, 30, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Held."}]}],
                usage=_usage(3000, 10, 2000, 1000),
            ),
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert any(event.get("key") == "w" for event in coord.desktop.events)


def test_guidance_continues_same_run():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Waiting."}]}],
                usage=_usage(2000, 10, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Continuing."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )

    async def scenario():
        await start_run(coord)
        run_id = coord.runtime.run_id
        await coord.command("g1", None, "guidance", {"text": "Keep going."})
        for _ in range(50):
            if coord.runtime.state == "awaiting_input" and coord.runtime.turn_count >= 2:
                break
            await asyncio.sleep(0.05)
        assert coord.runtime.run_id == run_id
        assert coord.runtime.turn_count >= 2

    asyncio.run(scenario())


def test_second_request_replays_computer_call_with_one_action_field():
    dumped_call = {
        "type": "computer_call",
        "id": "item_c1",
        "call_id": "c1",
        "status": "completed",
        "pending_safety_checks": [],
        "action": None,
        "actions": [{"type": "screenshot"}],
    }
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[dumped_call],
                usage=_usage(2000, 10, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "content": [{"type": "output_text", "text": "Seen."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    assert len(coord.provider.requests) >= 2
    replayed = next(item for item in coord.provider.requests[1]["input"] if item.get("type") == "computer_call")
    assert ("action" in replayed) ^ ("actions" in replayed)
    assert replayed.get("actions") == [{"type": "screenshot"}]


def test_start_keeps_draft_and_applied_initial_message_in_sync():
    coord = make_coord()

    async def scenario():
        await coord.command("sync-1", None, "save_preferences", {"start_countdown_seconds": 0})
        await coord.command("sync-2", None, "update_draft", {"initial_user_message": "Collect logs. "})
        snapshot = await coord.command("sync-3", None, "start", {"controller_id": "tab"})
        assert snapshot["conversation_active"] is True
        assert snapshot["draft"]["initial_user_message"] == "Collect logs."
        assert snapshot["applied"]["initial_user_message"] == "Collect logs."
        await coord.command("sync-4", None, "stop", {})

    asyncio.run(scenario())


def test_initial_user_message_locked_until_paused():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Waiting."}]}],
                usage=_usage(2000, 10, 0, 2000),
            )
        ]
    )

    async def scenario():
        await start_run(coord)
        try:
            await coord.command("lock-1", None, "update_draft", {"initial_user_message": "Build a house."})
            raise AssertionError("expected locked edit to fail")
        except ValueError as exc:
            assert "Pause the run" in str(exc)
        paused = await coord.command("lock-2", None, "pause", {})
        assert paused["state"] == "paused"
        snapshot = await coord.command("lock-3", None, "update_draft", {"initial_user_message": "Build a house."})
        assert snapshot["draft"]["initial_user_message"] == "Build a house."
        assert snapshot["applied"]["initial_user_message"] == "Collect logs."
        applied = await coord.command("lock-4", None, "apply_edits", {"confirmed": True})
        assert applied["applied"]["initial_user_message"] == "Build a house."
        first_user = next(item for item in coord.runtime.history if item.get("role") == "user" and isinstance(item.get("content"), list))
        text = next(part["text"] for part in first_user["content"] if part.get("type") == "input_text")
        assert text == "Build a house."
        await coord.command("lock-5", None, "stop", {})

    asyncio.run(scenario())


def test_system_prompt_locked_until_paused():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Waiting."}]}],
                usage=_usage(2000, 10, 0, 2000),
            )
        ]
    )

    async def scenario():
        await start_run(coord)
        try:
            await coord.command("sys-1", None, "update_draft", {"system_prompt": "Stay still."})
            raise AssertionError("expected locked edit to fail")
        except ValueError as exc:
            assert "Pause the run" in str(exc)
        paused = await coord.command("sys-2", None, "pause", {})
        assert paused["state"] == "paused"
        snapshot = await coord.command("sys-3", None, "update_draft", {"system_prompt": "Stay still."})
        assert snapshot["draft"]["system_prompt"] == "Stay still."
        assert snapshot["applied"]["system_prompt"] == ""
        applied = await coord.command("sys-4", None, "apply_edits", {"confirmed": True})
        assert applied["applied"]["system_prompt"] == "Stay still."
        system_item = next(item for item in coord.runtime.history if item.get("role") == "system")
        assert system_item["content"] == "Stay still."
        await coord.command("sys-5", None, "update_draft", {"system_prompt": ""})
        cleared = await coord.command("sys-6", None, "apply_edits", {"confirmed": True})
        assert cleared["applied"]["system_prompt"] == ""
        assert all(item.get("role") != "system" for item in coord.runtime.history)
        await coord.command("sys-7", None, "stop", {})

    asyncio.run(scenario())


def test_elapsed_keeps_advancing_and_freezes_on_stop():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Waiting."}]}],
                usage=_usage(2000, 10, 0, 2000),
            )
        ]
    )

    async def scenario():
        await start_run(coord)
        first = coord.snapshot()["elapsed_ms"]
        await asyncio.sleep(0.2)
        second = coord.snapshot()["elapsed_ms"]
        assert second > first
        stopped = await coord.command("elapsed-stop", None, "stop", {})
        frozen = stopped["elapsed_ms"]
        assert frozen >= second
        await asyncio.sleep(0.2)
        assert coord.snapshot()["elapsed_ms"] == frozen

    asyncio.run(scenario())


def test_waiting_ms_advances_during_api_call_and_clears_after():
    coord = Coordinator(
        desktop=FakeDesktop(),
        provider=SlowProvider(
            [
                FakeResponse(
                    id="resp1",
                    output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Waiting."}]}],
                    usage=_usage(2000, 10, 0, 2000),
                )
            ]
        ),
        use_fake=True,
    )

    async def scenario():
        await coord.command("wait-1", None, "save_preferences", {"start_countdown_seconds": 0, "screenshot_delay_ms": 0})
        await coord.command("wait-2", None, "update_draft", {"initial_user_message": "Collect logs."})
        await coord.command("wait-3", None, "start", {"controller_id": "tab"})
        first = None
        for _ in range(50):
            snapshot = coord.snapshot()
            if snapshot["waiting_ms"] is not None:
                first = snapshot["waiting_ms"]
                break
            await asyncio.sleep(0.01)
        assert first is not None
        await asyncio.sleep(0.05)
        second = coord.snapshot()["waiting_ms"]
        assert second is not None
        assert second > first
        for _ in range(50):
            if coord.runtime.state in {"awaiting_input", "paused", "stopped"}:
                break
            await asyncio.sleep(0.02)
        done = coord.snapshot()
        assert done["waiting_ms"] is None
        assert done["latency_ms"] is not None
        assert done["latency_ms"] >= 100

    asyncio.run(scenario())


class SlowProvider(FakeProvider):
    async def create(self, request):
        await asyncio.sleep(0.15)
        return await super().create(request)


def test_resume_does_not_send_a_second_user_image():
    coord = Coordinator(
        desktop=FakeDesktop(),
        provider=SlowProvider(
            [
                FakeResponse(
                    id="resp1",
                    output=[computer_call("c1", [{"type": "keypress", "keys": ["E"]}])],
                    usage=_usage(2000, 10, 0, 2000),
                ),
                FakeResponse(
                    id="resp2",
                    output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Ready."}]}],
                    usage=_usage(2500, 10, 2000, 500),
                ),
            ]
        ),
        use_fake=True,
    )

    async def scenario():
        await coord.command("s1", None, "save_preferences", {"start_countdown_seconds": 0, "screenshot_delay_ms": 0})
        await coord.command("s2", None, "update_draft", {"initial_user_message": "Collect logs."})
        await coord.command("s3", None, "start", {"controller_id": "tab"})
        for _ in range(50):
            if coord.provider.calls >= 1 and coord.runtime.phase == "waiting_api" and coord.runtime.turn_count >= 1:
                break
            await asyncio.sleep(0.02)
        paused = await coord.command("p1", None, "pause", {})
        assert paused["state"] == "paused"
        await coord.command("r1", None, "resume", {})
        for _ in range(50):
            if len(coord.provider.requests) >= 2 or coord.runtime.state in {"awaiting_input", "paused"}:
                if len(coord.provider.requests) >= 2:
                    break
            await asyncio.sleep(0.02)
        assert len(coord.provider.requests) >= 2
        resume_request = coord.provider.requests[1]
        assert _count_user_input_images(resume_request) == 1
        assert _count_user_input_images(coord.provider.requests[0]) == 1
        await coord.command("stop1", None, "stop", {})

    asyncio.run(scenario())


def test_console_unhold_does_not_send_a_second_user_image():
    coord = Coordinator(
        desktop=FakeDesktop(),
        provider=SlowProvider(
            [
                FakeResponse(
                    id="resp1",
                    output=[computer_call("c1", [{"type": "screenshot"}])],
                    usage=_usage(2000, 10, 0, 2000),
                ),
                FakeResponse(
                    id="resp2",
                    output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Seen."}]}],
                    usage=_usage(2500, 10, 2000, 500),
                ),
            ]
        ),
        use_fake=True,
    )

    async def scenario():
        await coord.command("s1", None, "save_preferences", {"start_countdown_seconds": 0, "screenshot_delay_ms": 0})
        await coord.command("s2", None, "update_draft", {"initial_user_message": "Look."})
        await coord.command("s3", None, "start", {"controller_id": "tab"})
        for _ in range(50):
            if coord.runtime.state == "running" and coord.runtime.phase == "waiting_api":
                break
            await asyncio.sleep(0.02)
        held = await coord.command("h1", None, "console_focus", {"focused": True})
        assert held["state"] == "held"
        await coord.command("h2", None, "console_focus", {"focused": False})
        for _ in range(50):
            if len(coord.provider.requests) >= 2 or coord.runtime.state in {"awaiting_input", "paused"}:
                if len(coord.provider.requests) >= 2:
                    break
            await asyncio.sleep(0.02)
        assert coord.runtime.state != "paused" or coord.runtime.pause_reason != "invalid_parameters"
        assert len(coord.provider.requests) >= 2
        assert _count_user_input_images(coord.provider.requests[1]) == 1
        user_image_messages = [
            item
            for item in coord.runtime.history
            if item.get("role") == "user" and isinstance(item.get("content"), list)
            and any(isinstance(part, dict) and part.get("type") == "input_image" for part in item["content"])
        ]
        assert len(user_image_messages) == 1
        await coord.command("stop2", None, "stop", {})

    asyncio.run(scenario())


def test_resume_closes_outstanding_computer_call_with_screenshot():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[computer_call("c1", [{"type": "click", "button": "left", "x": 10, "y": 10}], pending=[{"id": "safe1", "code": "confirm", "message": "Check"}])],
                usage=_usage(2000, 10, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Continuing."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )

    async def scenario():
        await coord.command("s1", None, "save_preferences", {"start_countdown_seconds": 0, "screenshot_delay_ms": 0})
        await coord.command("s2", None, "update_draft", {"initial_user_message": "Click."})
        await coord.command("s3", None, "start", {"controller_id": "tab"})
        for _ in range(50):
            if coord.runtime.state == "paused" and coord.runtime.pause_reason == "safety_check":
                break
            await asyncio.sleep(0.02)
        assert coord.runtime.pause_reason == "safety_check"
        pending = [item for item in coord.runtime.history if item.get("type") == "computer_call"]
        outputs = [item for item in coord.runtime.history if item.get("type") == "computer_call_output"]
        assert pending and not outputs
        await coord.command("ack1", None, "ack_safety", {"confirmed": True})
        for _ in range(50):
            if len(coord.provider.requests) >= 2:
                break
            await asyncio.sleep(0.02)
        outputs = [item for item in coord.runtime.history if item.get("type") == "computer_call_output"]
        assert len(outputs) == 1
        assert outputs[0]["call_id"] == "c1"
        assert outputs[0]["output"]["type"] == "computer_screenshot"
        assert outputs[0]["output"]["image_url"].startswith("data:image/png;base64,")
        assert _count_user_input_images(coord.provider.requests[1]) == 1
        await coord.command("stop3", None, "stop", {})

    asyncio.run(scenario())


def test_console_focus_holds_without_pausing():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[computer_call("c1", [{"type": "screenshot"}])],
                usage=_usage(2000, 10, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "content": [{"type": "output_text", "text": "Seen."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )

    async def scenario():
        await coord.command("s0", None, "save_preferences", {"start_countdown_seconds": 0})
        await coord.command("a", None, "update_draft", {"initial_user_message": "Look."})
        await coord.command("b", None, "start", {})
        await asyncio.sleep(0.05)
        await coord.command("c", None, "console_focus", {"focused": True})
        assert coord.runtime.state in {"held", "awaiting_input", "running"}
        await coord.command("d", None, "console_focus", {"focused": False})
        assert coord.runtime.state != "paused" or coord.runtime.pause_reason != "paused"

    asyncio.run(scenario())


def test_screenshot_delay_waits_before_run_capture():
    desktop = FakeDesktop()
    captured_at: list[float] = []
    original = desktop.capture

    def capture(preset, display_id=None):
        captured_at.append(time.perf_counter())
        return original(preset, display_id)

    desktop.capture = capture
    coord = Coordinator(desktop=desktop, provider=FakeProvider(), use_fake=True)

    async def scenario():
        await coord.command("delay-prefs", None, "save_preferences", {"start_countdown_seconds": 0, "screenshot_delay_ms": 120})
        await coord.command("delay-task", None, "update_draft", {"initial_user_message": "Look."})
        started = time.perf_counter()
        await coord.command("delay-start", None, "start", {"controller_id": "tab"})
        for _ in range(50):
            if captured_at:
                break
            await asyncio.sleep(0.02)
        assert captured_at, "run capture did not occur"
        assert captured_at[0] - started >= 0.1
        await coord.command("delay-stop", None, "stop", {})

    asyncio.run(scenario())


def test_pause_hotkey_pauses_instead_of_stopping():
    coord = make_coord(
        [
            FakeResponse(
                id="resp-hotkey-pause",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Need a hint?"}]}],
                usage=_usage(2000, 20, 0, 2000),
            )
        ]
    )

    async def scenario():
        state = await start_run(coord)
        assert state == "awaiting_input"
        snapshot = await coord.handle_hotkey("pause")
        assert snapshot["state"] == "paused"
        assert snapshot["state"] != "stopped"
        again = await coord.handle_hotkey("pause")
        assert again["state"] == "paused"

    asyncio.run(scenario())


def test_toggle_hotkey_pauses_and_resumes():
    coord = make_coord(
        [
            FakeResponse(
                id="resp-hotkey-toggle-1",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Need a hint?"}]}],
                usage=_usage(2000, 20, 0, 2000),
            ),
            FakeResponse(
                id="resp-hotkey-toggle-2",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Still waiting."}]}],
                usage=_usage(2100, 20, 0, 2100),
            ),
        ]
    )

    async def scenario():
        state = await start_run(coord)
        assert state == "awaiting_input"
        paused = await coord.handle_hotkey("toggle")
        assert paused["state"] == "paused"
        resumed = await coord.handle_hotkey("toggle")
        assert resumed["state"] in {"running", "awaiting_input"}
        for _ in range(50):
            if coord.runtime.state in {"awaiting_input", "paused", "stopped"}:
                break
            await asyncio.sleep(0.05)
        assert coord.runtime.state == "awaiting_input"
        await coord.command("toggle-stop", None, "stop", {})

    asyncio.run(scenario())


def test_custom_wait_runs_after_action_then_one_screenshot():
    desktop = FakeDesktop()
    marks: list[tuple[str, float]] = []
    original_execute = desktop.execute
    original_capture = desktop.capture

    def execute(plan, generation, cap_ms=None):
        marks.append(("execute", time.perf_counter()))
        return original_execute(plan, generation, cap_ms)

    def capture(preset, display_id=None):
        marks.append(("capture", time.perf_counter()))
        return original_capture(preset, display_id)

    desktop.execute = execute
    desktop.capture = capture
    coord = Coordinator(
        desktop=desktop,
        provider=FakeProvider(
            [
                FakeResponse(
                    id="resp1",
                    output=[
                        computer_call("call1", [{"type": "click", "button": "left", "x": 10, "y": 10}]),
                        function_call("call2", "wait", '{"duration_ms":80}'),
                    ],
                    usage=_usage(2000, 30, 0, 2000),
                ),
                FakeResponse(
                    id="resp2",
                    output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Done."}]}],
                    usage=_usage(3000, 10, 2000, 1000),
                ),
            ]
        ),
        use_fake=True,
    )
    state = asyncio.run(start_run(coord))
    assert state == "awaiting_input"
    execute_at = next(stamp for kind, stamp in marks if kind == "execute")
    captures = [stamp for kind, stamp in marks if kind == "capture"]
    assert len(captures) == 2
    assert captures[1] - execute_at >= 0.07
    assert len(coord.runtime.frames) == 2
    outputs = [item for item in coord.runtime.history if item.get("type") in {"function_call_output", "computer_call_output"}]
    assert [item.get("type") for item in outputs] == ["computer_call_output", "function_call_output"]
    wait_facts = json_loads_output(outputs[1])
    assert wait_facts["ok"] is True
    assert wait_facts["facts"][0]["requested_ms"] == 80
    assert wait_facts["facts"][0]["elapsed_ms"] >= 70
    assert _count_request_images(coord.provider.requests[1]) == 2


def json_loads_output(item: dict) -> dict:
    text = next(part["text"] for part in item["output"] if isinstance(part, dict) and part.get("type") == "input_text")
    return json.loads(text)


def test_custom_wait_respects_maximum_input_duration():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[function_call("call1", "wait", '{"duration_ms":400}')],
                usage=_usage(2000, 20, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Done."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )

    async def scenario():
        await coord.command("cap-1", None, "save_preferences", {"start_countdown_seconds": 0, "max_input_duration_seconds": 0.08})
        await coord.command("cap-2", None, "update_draft", {"initial_user_message": "Collect logs."})
        started = time.perf_counter()
        await coord.command("cap-3", None, "start", {"controller_id": "tab"})
        for _ in range(80):
            if coord.runtime.state in {"awaiting_input", "paused", "stopped"}:
                break
            await asyncio.sleep(0.02)
        elapsed = time.perf_counter() - started
        assert coord.runtime.state == "awaiting_input"
        assert elapsed < 0.5
        output = next(item for item in coord.runtime.history if item.get("type") == "function_call_output")
        facts = json_loads_output(output)
        assert facts["facts"][0]["truncated"] is True
        assert facts["facts"][0]["requested_ms"] == 400
        assert facts["facts"][0]["elapsed_ms"] < 250

    asyncio.run(scenario())


def test_custom_wait_is_interruptible_and_skips_later_calls():
    coord = make_coord(
        [
            FakeResponse(
                id="resp1",
                output=[
                    function_call("call1", "wait", '{"duration_ms":1500}'),
                    function_call("call2", "move_mouse_relative", '{"dx":4,"dy":0}'),
                ],
                usage=_usage(2000, 20, 0, 2000),
            )
        ]
    )

    async def scenario():
        await coord.command("int-1", None, "save_preferences", {"start_countdown_seconds": 0})
        await coord.command("int-2", None, "update_draft", {"initial_user_message": "Collect logs."})
        await coord.command("int-3", None, "start", {"controller_id": "tab"})
        for _ in range(100):
            if coord.runtime.phase == "applying_input":
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        started = time.perf_counter()
        paused = await coord.command("int-4", None, "pause", {})
        elapsed = time.perf_counter() - started
        assert paused["state"] == "paused"
        assert elapsed < 0.4
        for _ in range(50):
            outputs = [item for item in coord.runtime.history if item.get("type") == "function_call_output"]
            if len(outputs) >= 2:
                break
            await asyncio.sleep(0.02)
        assert not any(event.get("kind") == "move_rel" for event in coord.desktop.events)
        wait_output = next(item for item in coord.runtime.history if item.get("type") == "function_call_output" and item.get("call_id") == "call1")
        facts = json_loads_output(wait_output)
        assert facts["interrupted"] is True
        skipped = next(item for item in coord.runtime.history if item.get("type") == "function_call_output" and item.get("call_id") == "call2")
        skipped_facts = json_loads_output(skipped)
        assert skipped_facts["skipped"] is True
        await coord.command("int-5", None, "stop", {})

    asyncio.run(scenario())


def test_preview_does_not_wait_for_screenshot_delay():
    coord = make_coord()

    async def scenario():
        await coord.command("preview-delay", None, "save_preferences", {"screenshot_delay_ms": 250})
        started = time.perf_counter()
        png = await coord.preview()
        elapsed = time.perf_counter() - started
        assert png.startswith(b"\x89PNG")
        assert elapsed < 0.2

    asyncio.run(scenario())
