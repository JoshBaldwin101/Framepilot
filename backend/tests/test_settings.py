import asyncio

from framepilot.core.coordinator import Coordinator
from framepilot.core.settings import DEFAULTS, load_preferences
from framepilot.desktop.fake import FakeDesktop
from framepilot.provider.fake import FakeProvider
from framepilot.storage.db import close_db


def make_coord():
    return Coordinator(desktop=FakeDesktop(), provider=FakeProvider(), use_fake=True)


def reopen_coord() -> Coordinator:
    close_db()
    return make_coord()


def test_prompts_and_settings_persist_across_restart():
    coord = make_coord()

    async def scenario():
        await coord.command(
            "persist-1",
            None,
            "update_draft",
            {
                "system_prompt": "Stay on task.",
                "initial_user_message": "Collect wood.",
                "model": "gpt-6-luna",
                "effort": "none",
                "capture": "720p",
                "fast_mode": True,
                "context_budget": 128_000,
                "max_usd": 1.5,
                "max_turns": 8,
            },
        )
        await coord.command(
            "persist-2",
            None,
            "save_preferences",
            {"start_countdown_seconds": 5, "max_input_duration_seconds": 12, "screenshot_delay_ms": 250},
        )

    asyncio.run(scenario())
    saved = load_preferences()
    assert saved.system_prompt == "Stay on task."
    assert saved.initial_user_message == "Collect wood."
    assert saved.model == "gpt-6-luna"
    assert saved.effort == "none"
    assert saved.capture == "720p"
    assert saved.fast_mode is True
    assert saved.context_budget == 128_000
    assert saved.max_usd == 1.5
    assert saved.max_turns == 8
    assert saved.start_countdown_seconds == 5
    assert saved.max_input_duration_seconds == 12
    assert saved.screenshot_delay_ms == 250

    reopened = reopen_coord()
    assert reopened.runtime.draft["system_prompt"] == "Stay on task."
    assert reopened.runtime.draft["initial_user_message"] == "Collect wood."
    assert reopened.runtime.draft["model"] == "gpt-6-luna"
    assert reopened.runtime.draft["effort"] == "none"
    assert reopened.runtime.draft["capture"] == "720p"
    assert reopened.runtime.draft["fast_mode"] is True
    assert reopened.prefs.start_countdown_seconds == 5
    assert reopened.prefs.screenshot_delay_ms == 250


def test_reset_preferences_restores_defaults():
    coord = make_coord()

    async def scenario():
        await coord.command(
            "reset-setup",
            None,
            "update_draft",
            {"system_prompt": "Custom", "initial_user_message": "Mine logs.", "model": "gpt-6.2-sol", "effort": "high"},
        )
        snapshot = await coord.command("reset-prefs", None, "reset_preferences", {"confirmed": True})
        assert snapshot["draft"]["system_prompt"] == DEFAULTS["system_prompt"]
        assert snapshot["draft"]["initial_user_message"] == DEFAULTS["initial_user_message"]
        assert snapshot["draft"]["model"] == DEFAULTS["model"]
        assert snapshot["draft"]["effort"] == DEFAULTS["effort"]
        assert snapshot["preferences"]["system_prompt"] == DEFAULTS["system_prompt"]
        assert snapshot["preferences"]["model"] == DEFAULTS["model"]
        assert snapshot["preferences"]["screenshot_delay_ms"] == DEFAULTS["screenshot_delay_ms"]

    asyncio.run(scenario())
    reopened = reopen_coord()
    assert reopened.prefs.system_prompt == ""
    assert reopened.prefs.initial_user_message == ""
    assert reopened.prefs.model == "gpt-6.1-terra"
    assert reopened.runtime.draft["system_prompt"] == ""


def test_low_capture_preset_is_accepted():
    coord = make_coord()

    async def scenario():
        await coord.command("low-capture", None, "save_preferences", {"capture": "360p"})
        assert coord.prefs.capture == "360p"
        assert coord.runtime.draft["capture"] == "360p"

    asyncio.run(scenario())
    reopened = reopen_coord()
    assert reopened.prefs.capture == "360p"
    assert reopened.runtime.draft["capture"] == "360p"


def test_reset_preferences_requires_confirmation():
    coord = make_coord()

    async def scenario():
        try:
            await coord.command("reset-unconfirmed", None, "reset_preferences", {})
        except ValueError as exc:
            assert "confirmation" in str(exc)
        else:
            raise AssertionError("reset without confirmation should fail")

    asyncio.run(scenario())


def test_screenshot_delay_defaults_to_one_second():
    assert DEFAULTS["screenshot_delay_ms"] == 1000
    coord = make_coord()

    async def scenario():
        snapshot = await coord.command("reset-delay", None, "reset_preferences", {"confirmed": True})
        assert snapshot["preferences"]["screenshot_delay_ms"] == 1000
        assert coord.prefs.screenshot_delay_ms == 1000

    asyncio.run(scenario())


def test_screenshot_delay_rejects_invalid_values():
    coord = make_coord()

    async def scenario():
        for value in (-1, 30001, 12.5, "fast"):
            try:
                await coord.command(f"bad-delay-{value}", None, "save_preferences", {"screenshot_delay_ms": value})
            except ValueError as exc:
                assert "Screenshot delay" in str(exc)
            else:
                raise AssertionError(f"screenshot delay {value!r} should fail")
        snapshot = await coord.command("ok-delay", None, "save_preferences", {"screenshot_delay_ms": 0})
        assert snapshot["preferences"]["screenshot_delay_ms"] == 0

    asyncio.run(scenario())
