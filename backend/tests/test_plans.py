from framepilot.desktop.geometry import FrameGeometry
from framepilot.desktop.plans import PlanError, apply_duration_cap, custom_plan, native_plan


GEOM = FrameGeometry("D", 0, 0, 1920, 1080, 1920, 1080, "rev", "native")


def test_hold_keys_plan():
    plan = custom_plan("hold_keys", {"keys": ["w", "space"], "duration_ms": 850})
    assert plan.duration_ms == 850
    assert [event.kind for event in plan.events] == ["key_down", "key_down", "key_up", "key_up"]


def test_sequence_jump():
    plan = custom_plan(
        "input_sequence",
        {
            "events": [
                {"at_ms": 0, "type": "key_down", "key": "w"},
                {"at_ms": 400, "type": "key_down", "key": "space"},
                {"at_ms": 550, "type": "key_up", "key": "space"},
                {"at_ms": 1000, "type": "key_up", "key": "w"},
            ]
        },
    )
    assert plan.duration_ms == 1000


def test_sequence_accepts_null_unused_fields():
    plan = custom_plan(
        "input_sequence",
        {
            "events": [
                {"at_ms": 0, "type": "key_down", "key": "w", "button": None, "dx": None, "dy": None},
                {"at_ms": 400, "type": "move_relative", "key": None, "button": None, "dx": 12, "dy": -4},
                {"at_ms": 1000, "type": "key_up", "key": "w", "button": None, "dx": None, "dy": None},
            ]
        },
    )
    assert plan.duration_ms == 1000
    assert [event.kind for event in plan.events] == ["key_down", "move_rel", "key_up"]


def test_rejects_reserved_chord():
    try:
        custom_plan("hold_keys", {"keys": ["ctrl", "alt", "f10"], "duration_ms": 10})
        assert False
    except (PlanError, ValueError):
        pass


def test_duration_cap_truncates():
    plan = custom_plan("hold_keys", {"keys": ["w"], "duration_ms": 850})
    capped, truncated = apply_duration_cap(plan, 500)
    assert truncated
    assert capped.duration_ms == 500
    assert capped.events[-1].kind == "key_up"


def test_click_maps_coordinates():
    plan = native_plan({"type": "click", "button": "left", "x": 10, "y": 20}, GEOM)
    move = next(event for event in plan.events if event.kind == "move_abs")
    assert (move.x, move.y) == (10, 20)


def test_native_wait_stays_two_seconds():
    plan = native_plan({"type": "wait"}, GEOM)
    assert plan.wait_only
    assert plan.duration_ms == 2000
    assert not plan.custom


def test_custom_wait_plan():
    plan = custom_plan("wait", {"duration_ms": 750})
    assert plan.wait_only
    assert plan.custom
    assert plan.duration_ms == 750
    assert plan.events[0].kind == "wait"


def test_custom_wait_rejects_non_positive_duration():
    try:
        custom_plan("wait", {"duration_ms": 0})
        assert False
    except PlanError:
        pass


def test_custom_wait_duration_cap_truncates():
    plan = custom_plan("wait", {"duration_ms": 850})
    capped, truncated = apply_duration_cap(plan, 500)
    assert truncated
    assert capped.duration_ms == 500
    assert capped.wait_only
    assert capped.custom
