from framepilot.core.ui_layout import load_ui_layout, save_ui_layout
from framepilot.storage.db import close_db, reset_db_for_tests


def test_ui_layout_defaults_until_saved():
    layout = load_ui_layout()
    assert layout["saved"] is False
    assert layout["sidebar_width"] == 256
    assert layout["system_prompt_height"] is None
    assert layout["initial_user_message_height"] is None
    assert layout["details_tab"] == "tool"


def test_ui_layout_persists_sidebar_and_textbox_sizes(tmp_path):
    saved = save_ui_layout(
        {
            "sidebar_width": 420,
            "bottom_extra": 90,
            "details_text_size": 18,
            "system_prompt_height": 180,
            "initial_user_message_height": 160,
            "details_tab": "response",
        }
    )
    assert saved["saved"] is True
    assert saved["sidebar_width"] == 420
    assert saved["system_prompt_height"] == 180
    assert saved["initial_user_message_height"] == 160
    assert saved["details_tab"] == "response"

    close_db()
    reset_db_for_tests(tmp_path / "data" / "framepilot.db")
    loaded = load_ui_layout()
    assert loaded["saved"] is True
    assert loaded["sidebar_width"] == 420
    assert loaded["bottom_extra"] == 90
    assert loaded["details_text_size"] == 18
    assert loaded["system_prompt_height"] == 180
    assert loaded["initial_user_message_height"] == 160
    assert loaded["details_tab"] == "response"


def test_ui_layout_clamps_out_of_range_values():
    saved = save_ui_layout(
        {
            "sidebar_width": 40,
            "bottom_extra": -12,
            "details_text_size": 21,
            "system_prompt_height": 12,
            "initial_user_message_height": 5000,
            "details_tab": "not-a-tab",
        }
    )
    assert saved["sidebar_width"] == 200
    assert saved["bottom_extra"] == 0
    assert saved["details_text_size"] == 20
    assert saved["system_prompt_height"] == 48
    assert saved["initial_user_message_height"] == 800
    assert saved["details_tab"] == "tool"
