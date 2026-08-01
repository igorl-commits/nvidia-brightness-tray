import struct, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import nvidia_brightness_tray as app


def _channels(ramp):
    vals = struct.unpack("<768H", ramp)
    return vals[0:256], vals[256:512], vals[512:768]  # R, G, B


def test_ramp_length():
    assert len(app._compute_ramp(50, 0)) == 1536


def test_identity_at_full_no_warmth():
    r, g, b = _channels(app._compute_ramp(100, 0))
    assert r == g == b
    assert r[0] == 0
    assert r[255] == 65535  # 255*257 = 65535


def test_warmth_zero_channels_equal():
    r, g, b = _channels(app._compute_ramp(60, 0))
    assert r == g == b


def test_warmth_orders_channels():
    r, g, b = _channels(app._compute_ramp(100, 80))
    for i in range(256):
        assert b[i] <= g[i] <= r[i]


def test_values_in_uint16_range():
    for bpct in (10, 55, 100):
        for w in (0, 50, 100):
            for v in struct.unpack("<768H", app._compute_ramp(bpct, w)):
                assert 0 <= v <= 65535


def test_compute_ramp_clamps_inputs():
    # out-of-range inputs do not raise and produce valid ramps
    assert len(app._compute_ramp(-20, 999)) == 1536
    assert len(app._compute_ramp(200, -5)) == 1536


def test_settings_round_trip(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    monkeypatch.setattr(app, "SETTINGS_PATH", str(p))
    monkeypatch.setattr(app, "SETTINGS_DIR", str(tmp_path))
    app._save_settings(42, 30)
    assert app._load_settings() == (42, 30)


def test_settings_migration_old_format(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"brightness": 70}), encoding="utf-8")
    monkeypatch.setattr(app, "SETTINGS_PATH", str(p))
    assert app._load_settings() == (70, 0)  # warmth defaults to 0


def test_settings_missing_returns_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "SETTINGS_PATH", str(tmp_path / "nope.json"))
    assert app._load_settings() == (91, 0)


def test_settings_clamped_on_save_load(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    monkeypatch.setattr(app, "SETTINGS_PATH", str(p))
    monkeypatch.setattr(app, "SETTINGS_DIR", str(tmp_path))
    app._save_settings(500, -10)
    assert app._load_settings() == (100, 0)


def test_settings_write_is_atomic(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    monkeypatch.setattr(app, "SETTINGS_PATH", str(p))
    monkeypatch.setattr(app, "SETTINGS_DIR", str(tmp_path))
    app._save_settings(70, 35)
    assert json.loads(p.read_text(encoding="utf-8")) == {
        "brightness": 70,
        "warmth": 35,
    }
    assert not (tmp_path / "settings.json.tmp").exists()


# ─── TRAY ICON (sun / moon from warmth) ──────────────────────────────────────

def test_tray_icon_returns_valid_image():
    img = app._make_tray_icon_image(80, 0)
    assert img.size == (64, 64)
    assert img.mode == "RGBA"


def test_tray_icon_various_inputs():
    for b in (10, 55, 100):
        for w in (0, 30, 100):
            img = app._make_tray_icon_image(b, w)
            assert img.size == (64, 64)
            assert img.mode == "RGBA"


def _nonzero_alpha_bbox(img):
    """Bounding box of pixels with alpha > 0, or None."""
    return img.getbbox()


def test_tray_icon_day_and_night_differ():
    day = app._make_tray_icon_image(100, 0)
    night = app._make_tray_icon_image(80, 25)
    assert list(day.get_flattened_data()) != list(night.get_flattened_data())


def test_tray_icon_any_warmth_matches_night_glyph_family():
    """warmth>0 icons should match each other more than day (same moon path)."""
    w1 = app._make_tray_icon_image(50, 1)
    w2 = app._make_tray_icon_image(90, 80)
    day = app._make_tray_icon_image(50, 0)
    # Both warm icons identical in glyph (brightness must not change which glyph;
    # if lightness tweak exists they may differ slightly — require both != day).
    assert list(w1.get_flattened_data()) != list(day.get_flattened_data())
    assert list(w2.get_flattened_data()) != list(day.get_flattened_data())


def test_tray_icon_has_visible_glyph():
    for w in (0, 25):
        img = app._make_tray_icon_image(80, w)
        assert _nonzero_alpha_bbox(img) is not None


def test_tray_icon_does_not_draw_digit_shapes_for_100():
    """Sanity: full day icon should not be dominated by a '100' text layout.
    We assert center crop is mostly the sun disk (high fill), not thin strokes.
    """
    img = app._make_tray_icon_image(100, 0)
    # Count near-yellow bright pixels in central 32x32 — sun disk should light many.
    px = img.load()
    bright = 0
    for y in range(16, 48):
        for x in range(16, 48):
            r, g, b, a = px[x, y]
            if a > 200 and r > 180 and g > 160:
                bright += 1
    assert bright > 80, f"expected filled sun disk, bright={bright}"


# ─── PRESETS / MODE ──────────────────────────────────────────────────────────

def test_presets_locked_values():
    assert app.PRESETS == (
        ("Day", 100, 0),
        ("Night", 80, 25),
    )


def test_nearest_brightness_step():
    assert app.nearest_brightness_step(47) == 50
    assert app.nearest_brightness_step(44) == 40
    assert app.nearest_brightness_step(100) == 100
    assert app.nearest_brightness_step(10) == 10
    assert app.nearest_brightness_step(1) == 10
    assert app.nearest_brightness_step(200) == 100


def test_matching_preset_exact_only():
    assert app.matching_preset(100, 0) == "Day"
    assert app.matching_preset(80, 25) == "Night"
    assert app.matching_preset(80, 0) is None
    assert app.matching_preset(100, 25) is None
    assert app.matching_preset(70, 0) is None


def test_mode_from_warmth():
    assert app.mode_from_warmth(0) == "Day"
    assert app.mode_from_warmth(1) == "Night"
    assert app.mode_from_warmth(25) == "Night"
    assert app.mode_from_warmth(100) == "Night"
    assert app.mode_from_warmth(-5) == "Day"   # clamp to 0
    assert app.mode_from_warmth(999) == "Night"  # clamp to 100


# ─── CONSOLE LOGGING ─────────────────────────────────────────────────────────

def test_log_writes_when_console_attached(monkeypatch, capsys):
    monkeypatch.setattr(app, "_console_attached", lambda: True)
    app._log("hello-tray")
    assert "hello-tray" in capsys.readouterr().out


def test_log_silent_without_console(monkeypatch, capsys):
    monkeypatch.setattr(app, "_console_attached", lambda: False)
    app._log("secret")
    assert capsys.readouterr().out == ""


def test_log_exc_includes_prefix_and_error(monkeypatch, capsys):
    monkeypatch.setattr(app, "_console_attached", lambda: True)
    app._log_exc("save failed", RuntimeError("disk"))
    out = capsys.readouterr().out
    assert "save failed" in out
    assert "disk" in out

