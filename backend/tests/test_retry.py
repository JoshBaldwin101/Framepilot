import asyncio

from framepilot.core.coordinator import Coordinator
from framepilot.desktop.fake import FakeDesktop
from framepilot.provider.fake import FakeProvider, FakeResponse, function_call, _usage


class Boom(Exception):
    status_code = 503


def test_retry_does_not_replay_click():
    desktop = FakeDesktop()
    provider = FakeProvider(
        [
            FakeResponse(
                id="resp1",
                output=[function_call("call1", "hold_mouse", '{"button":"left","duration_ms":20}')],
                usage=_usage(2000, 20, 0, 2000),
            ),
            FakeResponse(
                id="resp2",
                output=[{"type": "message", "content": [{"type": "output_text", "text": "Done."}]}],
                usage=_usage(2500, 10, 2000, 500),
            ),
        ]
    )
    provider.fail_times = 1
    provider.fail_factory = Boom
    coord = Coordinator(desktop=desktop, provider=provider, use_fake=True)

    async def scenario():
        await coord.command("0", None, "save_preferences", {"start_countdown_seconds": 0})
        await coord.command("1", None, "update_draft", {"initial_user_message": "Click."})
        await coord.command("2", None, "start", {})
        for _ in range(80):
            if coord.runtime.state in {"awaiting_input", "paused"}:
                break
            await asyncio.sleep(0.05)
        downs = [event for event in desktop.events if event.get("kind") == "mouse_down"]
        assert len(downs) == 1
        assert provider.calls >= 2

    asyncio.run(scenario())
