# Presets & Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Day/Night combo presets, sun/moon tray icon from warmth, ramp/logging hardening, unified tests + Windows CI, and docs cleanup — no slider.

**Architecture:** Keep the single-file app. Add pure module-level helpers (`PRESETS`, `mode_from_warmth`, `matching_preset`, `nearest_brightness_step`, `_log`) unit-tested first; rewrite `_make_tray_icon_image` and tray menu; wire left-click via pystray `MenuItem(..., default=True)`.

**Tech Stack:** Python 3.11+, ctypes GDI, pystray, Pillow, pytest, GitHub Actions `windows-latest`.

**Spec:** `docs/superpowers/specs/2026-08-01-presets-and-polish-design.md`

## Global Constraints

- No slider UI or “Open sliders…” menu entry.
- Day apply = brightness 100, warmth 0; Night apply = brightness 80, warmth 25.
- Icon mode: `warmth == 0` → Day/sun; `warmth != 0` → Night/moon. Brightness never picks the glyph.
- Tray icon never draws a percentage number.
- Quit does not restore identity gamma.
- Stay in `nvidia_brightness_tray.py` (no package split).
- TDD: failing test before production code for each pure helper and icon behavior.
- Platform: Windows only for the app; pytest pure logic runs on Windows CI.

## File Structure

| File | Role |
|------|------|
| `nvidia_brightness_tray.py` | All app code: helpers, gamma, icon, tray, entry |
| `tests/test_brightness_logic.py` | Ramp, settings, presets, mode, icon tests |
| `tests/test_hotkeys.py` | Hotkey table tests (moved from repo root) |
| `test_hotkeys.py` | Delete after move |
| `requirements.txt` | Runtime deps with lower bounds |
| `requirements-dev.txt` | Runtime + pytest |
| `.github/workflows/test.yml` | Windows pytest CI |
| `.gitignore` | Cache/venv noise |
| `README.md` | Match shipped behavior |
| `docs/superpowers/specs/2026-05-28-brightness-tray-improvements-design.md` | Status banner only |
| `docs/superpowers/plans/2026-05-28-brightness-tray-improvements.md` | Status banner only |

---

### Task 1: Pure preset / mode helpers (TDD)

**Files:**
- Modify: `nvidia_brightness_tray.py` (after `STEP = 10` config block, ~line 44)
- Test: `tests/test_brightness_logic.py`

**Interfaces:**
- Produces:
  - `PRESETS: tuple[tuple[str, int, int], ...]` = `(("Day", 100, 0), ("Night", 80, 25))`
  - `nearest_brightness_step(brightness: int, step: int = STEP) -> int`
  - `matching_preset(brightness: int, warmth: int) -> str | None`
  - `mode_from_warmth(warmth: int) -> str`  # `"Day"` or `"Night"`

- [ ] **Step 1: Write failing tests**

Append to `tests/test_brightness_logic.py`:

```python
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
```

- [ ] **Step 2: Run tests — expect FAIL**

Run: `python -m pytest tests/test_brightness_logic.py -k "presets_locked or nearest_brightness or matching_preset or mode_from_warmth" -v`

Expected: FAIL with `AttributeError` (names missing).

- [ ] **Step 3: Minimal implementation**

In `nvidia_brightness_tray.py`, immediately after `STEP = 10`:

```python
PRESETS = (
    ("Day", 100, 0),
    ("Night", 80, 25),
)


def nearest_brightness_step(brightness: int, step: int = STEP) -> int:
    """Clamp brightness to 10..100, snap to nearest step for menu radios."""
    b = max(10, min(100, int(brightness)))
    step = max(1, int(step))
    # Snap within 10..100 inclusive
    snapped = int(round(b / step) * step)
    return max(10, min(100, snapped))


def matching_preset(brightness: int, warmth: int):
    """Exact pair match → 'Day' / 'Night' / None."""
    b = max(10, min(100, int(brightness)))
    w = max(0, min(100, int(warmth)))
    for name, pb, pw in PRESETS:
        if b == pb and w == pw:
            return name
    return None


def mode_from_warmth(warmth: int) -> str:
    """warmth == 0 → Day; any warmth → Night."""
    w = max(0, min(100, int(warmth)))
    return "Day" if w == 0 else "Night"
```

- [ ] **Step 4: Run tests — expect PASS**

Run: `python -m pytest tests/test_brightness_logic.py -k "presets_locked or nearest_brightness or matching_preset or mode_from_warmth" -v`

Expected: PASS (all selected).

- [ ] **Step 5: Commit**

```bash
git add nvidia_brightness_tray.py tests/test_brightness_logic.py
git commit -m "feat: add Day/Night preset and warmth mode helpers"
```

---

### Task 2: Array-backed `_compute_ramp` (TDD keep-green)

**Files:**
- Modify: `nvidia_brightness_tray.py` (`_compute_ramp`, ~lines 97–118)
- Test: existing ramp tests in `tests/test_brightness_logic.py` (no new cases required beyond re-run)

**Interfaces:**
- Consumes: none new
- Produces: `_compute_ramp(brightness_pct: int, warmth_pct: int = 0) -> bytes` same contract

- [ ] **Step 1: Run existing ramp tests (baseline green)**

Run: `python -m pytest tests/test_brightness_logic.py -k "ramp or identity or warmth_zero or warmth_orders or values_in or compute_ramp" -v`

Expected: PASS before edit.

- [ ] **Step 2: Rewrite `_compute_ramp` body**

Replace the function body packing loop. Keep the docstring and clamps. Full function:

```python
def _compute_ramp(brightness_pct: int, warmth_pct: int = 0) -> bytes:
    """
    Build a 3×256 uint16 gamma ramp from brightness (10-100) and warmth (0-100).
    Red is untouched; green and blue are scaled down as warmth rises (blue most),
    producing an amber, lower-blue-light tint. At warmth=0 all channels are equal
    (matches the original single-channel ramp). At brightness=100, warmth=0 the
    ramp is identity. Matches roughly what NVIDIA CP does with its brightness slider.
    """
    import array
    brightness_pct = max(10, min(100, int(brightness_pct)))
    warmth_pct = max(0, min(100, int(warmth_pct)))
    b_scale = brightness_pct / 100.0
    green_scale = 1.0 - 0.20 * (warmth_pct / 100.0)
    blue_scale = 1.0 - 0.55 * (warmth_pct / 100.0)
    channel_scales = (1.0, green_scale, blue_scale)  # R, G, B order
    buf = array.array("H")
    for cs in channel_scales:
        for i in range(256):
            val = int(i * b_scale * cs * 257)  # 257 = 65535/255
            if val < 0:
                val = 0
            elif val > 65535:
                val = 65535
            buf.append(val)
    return buf.tobytes()
```

Prefer `import array` at module top next to other imports instead of inside the function if the file already groups stdlib imports — put `import array` with `import struct`.

- [ ] **Step 3: Re-run ramp tests**

Run: `python -m pytest tests/test_brightness_logic.py -k "ramp or identity or warmth_zero or warmth_orders or values_in or compute_ramp" -v`

Expected: PASS (same assertions).

- [ ] **Step 4: Commit**

```bash
git add nvidia_brightness_tray.py
git commit -m "perf: build gamma ramp with array buffer"
```

---

### Task 3: Console logging helpers

**Files:**
- Modify: `nvidia_brightness_tray.py` (add helpers near config; use in settings/autostart/theme)
- Test: `tests/test_brightness_logic.py` (optional small unit test with monkeypatch)

**Interfaces:**
- Produces:
  - `_console_attached() -> bool`
  - `_log(msg: str) -> None`
  - `_log_exc(prefix: str, exc: BaseException) -> None`

- [ ] **Step 1: Write failing tests**

```python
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
```

- [ ] **Step 2: Run — expect FAIL**

Run: `python -m pytest tests/test_brightness_logic.py -k "test_log" -v`

Expected: FAIL (`_log` missing).

- [ ] **Step 3: Implement logging + wire failure paths**

Add near top (after imports / config):

```python
def _console_attached() -> bool:
    try:
        return sys.stdout is not None and sys.stdout.isatty()
    except Exception:
        return False


def _log(msg: str) -> None:
    if _console_attached():
        print(msg)


def _log_exc(prefix: str, exc: BaseException) -> None:
    if _console_attached():
        print(f"{prefix}: {exc}")
```

Note: under `python` redirected (pytest), `isatty()` is often False so tests monkeypatch `_console_attached`. That is intentional.

Wire:

1. `_load_settings` — in `except Exception as e:`, call `_log_exc("settings load failed", e)` before return defaults.
2. `_write_settings_raw_unlocked` — on failure `_log_exc("settings write failed", e)`.
3. `_enable_system_theme_menus` — replace `print(f"Could not...")` with `_log_exc(...)`.
4. `enable_autostart` / `disable_autostart` — success and failure messages via `_log` / `_log_exc`.
5. Hotkey registration line in listener — use `_log(...)`.

Keep the existing `_apply` status `print(...)` as-is (user-visible when debugging with `python`).

- [ ] **Step 4: Run log tests + full logic tests**

Run: `python -m pytest tests/test_brightness_logic.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add nvidia_brightness_tray.py tests/test_brightness_logic.py
git commit -m "feat: console-gated log helpers on failure paths"
```

---

### Task 4: Sun / moon tray icon (TDD)

**Files:**
- Modify: `nvidia_brightness_tray.py` (`_make_tray_icon_image`, ~171–227)
- Test: `tests/test_brightness_logic.py` (replace old bar/number-era tests)

**Interfaces:**
- Consumes: `mode_from_warmth(warmth) -> str`
- Produces: `_make_tray_icon_image(brightness: int, warmth: int = 0) -> Image.Image` (64×64 RGBA; sun if Day mode, moon if Night)

- [ ] **Step 1: Replace icon tests (fail against old number icon)**

Remove `test_tray_icon_no_warmth_bar_when_zero`. Replace icon section with:

```python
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
    assert list(day.getdata()) != list(night.getdata())


def test_tray_icon_any_warmth_matches_night_glyph_family():
    """warmth>0 icons should match each other more than day (same moon path)."""
    w1 = app._make_tray_icon_image(50, 1)
    w2 = app._make_tray_icon_image(90, 80)
    day = app._make_tray_icon_image(50, 0)
    # Both warm icons identical in glyph (brightness must not change which glyph;
    # if lightness tweak exists they may differ slightly — require both != day).
    assert list(w1.getdata()) != list(day.getdata())
    assert list(w2.getdata()) != list(day.getdata())


def test_tray_icon_has_visible_glyph():
    for w in (0, 25):
        img = app._make_tray_icon_image(80, w)
        assert _nonzero_alpha_bbox(img) is not None
```

- [ ] **Step 2: Run icon tests — expect FAIL or weak pass**

Run: `python -m pytest tests/test_brightness_logic.py -k tray_icon -v`

Expected: at least `test_tray_icon_day_and_night_differ` may still pass on old code (number color changes). If all pass accidentally, add a stronger check after implement: sample that day image has ray-like bright pixels outside the core circle. Minimum gate: rewrite implementation regardless so no digits are drawn — add:

```python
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
```

Run until this fails on the old number icon (thin strokes → low fill count).

- [ ] **Step 3: Implement sun/moon drawer**

Replace `_make_tray_icon_image` entirely:

```python
def _make_tray_icon_image(brightness: int, warmth: int = 0) -> "Image.Image":
    """
    64×64 tray icon: sun when warmth==0 (Day mode), moon when warmth!=0 (Night).
    No percentage digits. Brightness does not choose the glyph.
    """
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [1, 1, 62, 62],
        radius=11,
        fill=(26, 26, 26, 245),
        outline=(45, 45, 45, 200),
        width=1,
    )

    mode = mode_from_warmth(warmth)
    cx, cy = 32, 32

    if mode == "Day":
        # Cool sun disk + short rays
        sun = (255, 220, 90, 255)
        ray = (255, 200, 70, 255)
        radius = 12
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=sun)
        import math
        for ang_deg in range(0, 360, 45):
            ang = math.radians(ang_deg)
            x0 = cx + int(math.cos(ang) * (radius + 3))
            y0 = cy + int(math.sin(ang) * (radius + 3))
            x1 = cx + int(math.cos(ang) * (radius + 10))
            y1 = cy + int(math.sin(ang) * (radius + 10))
            draw.line([(x0, y0), (x1, y1)], fill=ray, width=3)
    else:
        # Amber crescent: full moon disk minus offset disk
        moon = (255, 190, 90, 255)
        radius = 14
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=moon)
        # Cutout toward upper-right to form crescent
        cut = (26, 26, 26, 245)
        ox, oy = cx + 6, cy - 4
        cr = 12
        draw.ellipse([ox - cr, oy - cr, ox + cr, oy + cr], fill=cut)

    return img
```

Add `import math` at module top with other stdlib imports (do not leave inline if you prefer consistency).

- [ ] **Step 4: Run icon + full logic tests**

Run: `python -m pytest tests/test_brightness_logic.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add nvidia_brightness_tray.py tests/test_brightness_logic.py
git commit -m "feat: sun/moon tray icon from warmth mode"
```

---

### Task 5: Menu presets, checkmarks, tooltip, left-click toggle

**Files:**
- Modify: `nvidia_brightness_tray.py` (`BrightnessApp._create_icon`, `_commit_state_locked`, add `_toggle_day_night`)

**Interfaces:**
- Consumes: `PRESETS`, `matching_preset`, `mode_from_warmth`, `nearest_brightness_step`
- Produces:
  - `BrightnessApp._toggle_day_night(icon=None, item=None) -> None`
  - Menu Day/Night items; default action for left-click
  - Tooltip: `f"{mode_from_warmth(w)} · {b}% · warm {w}% {status}"`
  - Brightness radio uses `nearest_brightness_step(self.brightness) == v`

- [ ] **Step 1: Add `_toggle_day_night` method on `BrightnessApp`**

```python
def _toggle_day_night(self, icon=None, item=None):
    """Left-click / default action: jump to full Day or Night preset."""
    with self._state_lock:
        warmth = self.warmth
    if mode_from_warmth(warmth) == "Night":
        self._apply(brightness=100, warmth=0)
    else:
        self._apply(brightness=80, warmth=25)
```

- [ ] **Step 2: Rewrite menu in `_create_icon`**

Replace menu construction with:

```python
        BRIGHTNESS_STEPS = list(range(100, 0, -10))
        WARMTH_PRESETS = [("Off", 0), ("Low", 25), ("Medium", 50),
                          ("High", 75), ("Max", 100)]

        def make_b_handler(val):
            return lambda i, it: self._apply(brightness=val)

        def make_w_handler(val):
            return lambda i, it: self._apply(warmth=val)

        def make_preset_handler(b, w):
            return lambda i, it: self._apply(brightness=b, warmth=w)

        brightness_items = [
            item(
                f"{v}%",
                make_b_handler(v),
                checked=lambda it, v=v: nearest_brightness_step(self.brightness) == v,
                radio=True,
            )
            for v in BRIGHTNESS_STEPS
        ]
        warmth_items = [
            item(
                f"{label} ({v}%)",
                make_w_handler(v),
                checked=lambda it, v=v: self.warmth == v,
                radio=True,
            )
            for label, v in WARMTH_PRESETS
        ]
        preset_items = [
            item(
                name,
                make_preset_handler(pb, pw),
                checked=lambda it, n=name: matching_preset(self.brightness, self.warmth) == n,
                radio=True,
            )
            for name, pb, pw in PRESETS
        ]

        menu = pystray.Menu(
            item("☀ Brightness", pystray.Menu(*brightness_items)),
            item("🌅 Warmth", pystray.Menu(*warmth_items)),
            pystray.Menu.SEPARATOR,
            *preset_items,
            pystray.Menu.SEPARATOR,
            item(
                lambda _: f"Current: {self.brightness}% · warm {self.warmth}%",
                lambda i, it: None,
                enabled=False,
            ),
            pystray.Menu.SEPARATOR,
            item("Brighter  (Ctrl+Alt +)", lambda i, it: self._step(+STEP)),
            item("Dimmer    (Ctrl+Alt -)", lambda i, it: self._step(-STEP)),
            item(
                "Reset display (100%, no warmth)",
                lambda i, it: self._apply(brightness=100, warmth=0),
            ),
            pystray.Menu.SEPARATOR,
            item(
                "Start with Windows",
                self._toggle_autostart,
                checked=lambda it: is_autostart_enabled(),
            ),
            # default=True → Windows left-click activates this action
            item(
                "Toggle Day/Night",
                self._toggle_day_night,
                default=True,
                visible=False,
            ),
            item("Quit", on_quit),
        )
```

Initial title when creating icon:

```python
        mode = mode_from_warmth(self.warmth)
        title = f"{mode} · {self.brightness}% · warm {self.warmth}%"
        return pystray.Icon("nvidia_brightness", img, title, menu)
```

- [ ] **Step 3: Update `_commit_state_locked` title**

```python
    def _commit_state_locked(self):
        _save_settings(self.brightness, self.warmth)
        status = "✓" if self._last_apply_ok else "✗ GDI failed"
        mode = mode_from_warmth(self.warmth)
        self.icon.icon = self._make_icon_image(self.brightness, self.warmth)
        self.icon.title = (
            f"{mode} · {self.brightness}% · warm {self.warmth}% {status}"
        )
        try:
            self.icon.update_menu()
        except Exception:
            pass
        print(f"Brightness → {self.brightness}%  Warmth → {self.warmth}% ({status})")
```

Also update `_reapply_after_resume` title strings to the same `{mode} · {b}% · warm {w}%` pattern.

- [ ] **Step 4: Smoke import**

Run:

```bash
python -c "import nvidia_brightness_tray as a; print(a.mode_from_warmth(0), a.mode_from_warmth(25)); print(a.matching_preset(100,0), a.PRESETS); img=a._make_tray_icon_image(100,0); print(img.size, img.mode)"
```

Expected: `Day Night` then `Day` and preset tuple; `(64, 64) RGBA`.

- [ ] **Step 5: Full unit tests**

Run: `python -m pytest tests/test_brightness_logic.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add nvidia_brightness_tray.py
git commit -m "feat: Day/Night menu, tooltips, left-click toggle"
```

- [ ] **Step 7: Manual check (user machine)**

```bash
python nvidia_brightness_tray.py
```

Checklist:
1. Left-click toggles Day ↔ Night (sun ↔ moon).
2. Day menu → 100/0 sun; Night → 80/25 moon.
3. Warmth Low with non-Night brightness → moon; Warmth Off → sun.
4. Day/Night radio checks only on exact pairs.
5. Tooltip shows `Day|Night · N% · warm N%`.
6. Quit leaves ramp as-is.

---

### Task 6: Move hotkey tests; dev deps; CI; gitignore

**Files:**
- Create: `tests/test_hotkeys.py` (content from root `test_hotkeys.py`)
- Delete: `test_hotkeys.py`
- Create: `requirements-dev.txt`
- Modify: `requirements.txt`
- Create: `.github/workflows/test.yml`
- Modify: `.gitignore`

- [ ] **Step 1: Move hotkey tests**

Copy `test_hotkeys.py` to `tests/test_hotkeys.py`. Ensure import works the same way as logic tests (either package path or `sys.path.insert` like logic tests):

At top of `tests/test_hotkeys.py` if not already path-safe:

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import nvidia_brightness_tray as app
```

Keep existing test functions unchanged.

Delete root `test_hotkeys.py`.

- [ ] **Step 2: Requirements**

`requirements.txt`:

```text
pystray>=0.19.5
Pillow>=10.0.0
```

`requirements-dev.txt`:

```text
-r requirements.txt
pytest>=8.0.0
```

(Adjust lower bounds upward if install check shows older broken versions; local Pillow was 12.x.)

- [ ] **Step 3: GitHub Actions**

Create `.github/workflows/test.yml`:

```yaml
name: test

on:
  push:
    branches: [main, master]
  pull_request:

jobs:
  pytest:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install deps
        run: python -m pip install -r requirements-dev.txt
      - name: Run tests
        run: python -m pytest -v
```

- [ ] **Step 4: `.gitignore` additions**

```gitignore
__pycache__/
*.py[cod]
.claude/
.pytest_cache/
.venv/
venv/
*.egg-info/
```

Do not force-add `graphify-out/` unless already ignored by choice; optional line `graphify-out/` is fine.

- [ ] **Step 5: Run full suite**

Run: `python -m pip install -r requirements-dev.txt` then `python -m pytest -v`

Expected: all tests PASS (logic + hotkeys).

- [ ] **Step 6: Commit**

```bash
git add tests/test_hotkeys.py requirements.txt requirements-dev.txt .github/workflows/test.yml .gitignore
git add -u test_hotkeys.py
git commit -m "chore: unify tests under tests/, add Windows CI"
```

---

### Task 7: Docs drift cleanup

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-05-28-brightness-tray-improvements-design.md` (banner only)
- Modify: `docs/superpowers/plans/2026-05-28-brightness-tray-improvements.md` (banner only)
- Modify: `nvidia_brightness_tray.py` module docstring if it still implies number-only icon

- [ ] **Step 1: Update README**

Rewrite features/usage to match:

- Day / Night presets (100/0 and 80/25)
- Sun icon when warmth is 0; moon when warmth ≠ 0
- Left-click toggles Day ↔ Night
- Brightness / Warmth submenus + hotkeys still listed
- No slider
- Hotkeys via RegisterHotKey (not `keyboard` package)
- Tests: `python -m pytest -v`
- Menu table includes Day, Night, hidden default toggle not listed as visible row

- [ ] **Step 2: Banner on old 2026-05-28 docs**

Insert at top of both old design and plan files:

```markdown
> **Status (2026-08-01):** Slider UI cancelled. Tray percentage icon superseded by sun/moon from warmth. See `docs/superpowers/specs/2026-08-01-presets-and-polish-design.md`.
```

- [ ] **Step 3: Module docstring**

Ensure top-of-file docstring mentions Day/Night presets and sun/moon icon; no slider.

- [ ] **Step 4: Mark new spec Approved**

In `docs/superpowers/specs/2026-08-01-presets-and-polish-design.md`, set:

`**Status:** Approved`

- [ ] **Step 5: Final test run**

Run: `python -m pytest -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add README.md docs/superpowers nvidia_brightness_tray.py
git commit -m "docs: Day/Night sun-moon UX; retire slider notes"
```

---

## Self-Review (plan author)

**Spec coverage:**
| Spec item | Task |
|-----------|------|
| Array ramp | Task 2 |
| Logging | Task 3 |
| PRESETS / matching / mode_from_warmth / nearest step | Task 1 |
| Sun/moon icon, no number | Task 4 |
| Menu Day/Night, exact checks | Task 5 |
| Left-click toggle | Task 5 |
| Tooltip mode + numbers | Task 5 |
| Keep fine menus + hotkeys | Task 5 (unchanged paths) |
| Quit keeps ramp | no code change (verify manual Task 5.7) |
| Tests move + CI + deps | Task 6 |
| README + old doc banners | Task 7 |
| No slider | enforced all tasks |

**Placeholder scan:** none intentional.

**Type consistency:** `mode_from_warmth` → `"Day"`|`"Night"`; `matching_preset` → `str|None`; `PRESETS` names match menu; toggle applies (100,0)/(80,25).

---

## Execution handoff

Plan complete and saved to `docs/superpowers/plans/2026-08-01-presets-and-polish.md`.

**Two execution options:**

1. **Subagent-Driven (recommended)** — fresh subagent per task, review between tasks  
2. **Inline Execution** — this session with executing-plans and checkpoints  

Which approach?
