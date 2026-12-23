from framepilot.desktop.geometry import FrameGeometry, capture_size, map_point, normalize_absolute


def test_1080p_from_4k():
    assert capture_size(3840, 2160, "1080p") == (1920, 1080)


def test_low_presets_from_1080p():
    assert capture_size(1920, 1080, "360p") == (640, 360)
    assert capture_size(1920, 1080, "480p") == (853, 480)
    assert capture_size(1920, 1080, "540p") == (960, 540)


def test_low_presets_from_4k():
    assert capture_size(3840, 2160, "360p") == (640, 360)
    assert capture_size(3840, 2160, "480p") == (853, 480)
    assert capture_size(3840, 2160, "540p") == (960, 540)


def test_portrait_swaps_box():
    width, height = capture_size(1080, 1920, "1080p")
    assert height >= width
    assert width <= 1080
    assert height <= 1920


def test_native_keeps_size():
    assert capture_size(2560, 1440, "native") == (2560, 1440)


def test_spec_example_mapping():
    geom = FrameGeometry("DISPLAY2", -3840, 0, 3840, 2160, 1920, 1080, "rev", "1080p")
    assert map_point(960, 540, geom) == (-1920, 1080)


def test_edges_stay_inside():
    geom = FrameGeometry("D", 0, 0, 1920, 1080, 1920, 1080, "rev", "native")
    assert map_point(0, 0, geom) == (0, 0)
    assert map_point(1919, 1079, geom) == (1919, 1079)


def test_rejects_out_of_bounds():
    geom = FrameGeometry("D", 0, 0, 100, 100, 100, 100, "rev", "native")
    try:
        map_point(100, 0, geom)
        assert False
    except ValueError:
        pass


def test_normalize_uses_virtual_desktop():
    nx, ny = normalize_absolute(0, 0, -3840, 0, 7680, 2160)
    assert 0 <= nx <= 65535
    assert 0 <= ny <= 65535
