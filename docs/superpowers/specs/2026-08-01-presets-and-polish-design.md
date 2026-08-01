# NVIDIA Brightness Tray — Presets & Polish

**Date:** 2026-08-01  
**Status:** Draft (revised — awaiting re-approval)  
**Scope:** Extend `nvidia_brightness_tray.py` in place. No slider UI.

## Goal

Ship combo presets and polish items 7–10 from the project review:

1. **Hardening** — faster ramp build, clearer failure logs, keep gamma on quit.
2. **Tests & CI** — unify tests under `tests/`, pin deps, Windows pytest CI.
3. **Docs** — README and old plan/spec drift fixed (slider cancelled).
4. **UX** — Day / Night apply-only presets; left-click toggles Day ↔ Night.
5. **Icon** — tray glyph is sun / moon / neutral, not a brightness number.

## Decisions (locked)

| Topic | Choice |
|--------|--------|
| Slider | Removed / not useful — do not implement |
| Presets | Built-in **Day** and **Night** only |
| Preset model | Apply-only fixed pairs; no “Save current as…” |
| Separate Brightness / Warmth menus | Keep (fine control + status line still show %) |
| Day | brightness 100, warmth 0 |
| Night | brightness 80, warmth 25 |
| Tray icon primary signal | **Mode glyph**, not percentage digits |
| Icon states | Exact Day → **sun**; exact Night → **moon**; any other pair → **neutral** |
| Exact numbers | Tooltip + “Current:” menu line only |
| Quit | Keep current ramp (no identity restore) |
| Admin | Console note only; no auto-elevate |
| Layout | Stay single-file |

## Out of scope

- Multi-monitor gamma
- Time-based warmth schedule
- Warmth hotkeys / custom hotkeys
- OSD / toast
- User-defined preset editor
- `.exe` packaging
- Module package split
- Scroll-wheel on tray icon
- Number badge on the tray icon (removed on purpose)

## Architecture

Still one file with pure helpers at module level:

- **Gamma** — `_compute_ramp`, `set_brightness` (array-backed ramp build).
- **Presets** — `PRESETS`, `nearest_brightness_step`, `matching_preset`, `icon_mode`.
- **Icon** — `_make_tray_icon_image` draws sun / moon / neutral from `icon_mode`.
- **Settings** — unchanged schema `{brightness, warmth}`; optional log on failure.
- **Logging** — `_log` / `_log_exc` for console-attached runs.
- **BrightnessApp** — menu + left-click toggle + existing hotkeys / power listener.

## Detailed design

### 1. Ramp build

Replace byte-string concatenation in `_compute_ramp` with a single `array('H')` (or equivalent) filled in the double loop, then `tobytes()`.

Invariants unchanged (existing ramp tests must stay green):

- Length 1536 bytes
- `brightness=100, warmth=0` → identity
- `warmth=0` → R=G=B
- `warmth>0` → per index `B <= G <= R`
- Values in `0..65535`; inputs clamped

### 2. Logging

```text
_log(msg)       → print when a console is usable
_log_exc(prefix, exc) → log prefix + exception
```

Use on:

- Settings load/save failure (replace silent bare except where useful)
- Autostart enable/disable failure (already prints; route through `_log`)
- System-theme menu opt-in failure
- Hotkey registration summary (keep)

Do not spam on the hot path of every successful `_apply` beyond the existing status line.

Detection rule: try writing to `sys.stdout` / check it is not `None`; on `pythonw` failures stay quiet if print is useless. Prefer simple and boring over a logging framework.

### 3. Presets (pure)

```python
PRESETS = (
    ("Day", 100, 0),
    ("Night", 80, 25),
)
```

```python
def nearest_brightness_step(brightness: int, step: int = STEP) -> int:
    """Clamp brightness to 10..100, snap to nearest step for menu radio checks."""

def matching_preset(brightness: int, warmth: int) -> str | None:
    """Return preset name if (b, w) equals a built-in pair exactly, else None."""

def icon_mode(brightness: int, warmth: int) -> str:
    """'day' | 'night' | 'neutral' from exact preset match only."""
```

`icon_mode` rules (exact match only — no nearest-preset snap):

| State | Result |
|--------|--------|
| `(100, 0)` Day | `"day"` |
| `(80, 25)` Night | `"night"` |
| Anything else (hotkeys, manual menu) | `"neutral"` |

Apply path: menu or left-click calls existing `_apply(brightness=…, warmth=…)`.

### 4. Tray icon (redesign)

**Replace** the large percentage digit + warmth bar as the primary tray art.

`_make_tray_icon_image(brightness, warmth)` stays a pure 64×64 RGBA drawer. Internally:

1. `mode = icon_mode(brightness, warmth)`
2. Dark rounded square background (keep current chrome so the tray still reads as this app).
3. Draw one glyph:

| Mode | Glyph | Intent |
|------|--------|--------|
| `day` | Sun — filled circle + short rays | Cool / full / Day preset |
| `night` | Crescent moon | Warm / Night preset |
| `neutral` | Plain filled circle, no rays, muted | Custom mix; not lying as Day/Night |

Color guidance (drawn, not loaded PNGs):

- **Day:** cool light yellow / soft white sun on dark field.
- **Night:** pale amber / soft gold crescent on dark field.
- **Neutral:** mid gray disk; optional very subtle warmth bias in fill is allowed only if it stays obviously “neither sun nor moon.” Prefer flat muted gray for honesty.

**Must not draw:** decimal/percentage text on the icon.

**Exact numbers live in:**

- Tooltip / `icon.title` — e.g. `Day · 100% · warm 0%` or `Night · 80% · warm 25%` or `Custom · 70% · warm 40%`
- Disabled menu line `Current: N% · warm N%`

Optional later: bake PNG assets under `assets/icon-final/`; v1 is Pillow vector-ish draw so tests need no binary fixtures.

### 5. Tray menu

```text
☀ Brightness ▸  100 / 90 / … / 10   (radio via nearest_brightness_step)
🌅 Warmth    ▸  Off / Low / Medium / High / Max
────────────────
Day                                 (checked iff matching_preset == "Day")
Night                               (checked iff matching_preset == "Night")
────────────────
Current: N% · warm N%               (disabled)
────────────────
Brighter  (Ctrl+Alt +)
Dimmer    (Ctrl+Alt -)
Reset display (100%, no warmth)
────────────────
Start with Windows
Quit
```

No “Open sliders…”. Reset remains 100/0 (same values as Day; keep both — Reset is recovery wording, Day is mode wording).

### 6. Left-click UX

On tray **default (left) click**:

- If current state matches Night exactly → apply Day
- Else → apply Night

So left-click always lands on a named mode (icon becomes sun or moon). Right-click keeps the full menu. No new window.

Implementation: pystray `default=True` on a default action, or platform click hook. Prefer `default=True` menu item if that is the reliable Windows path. Verify manually on Windows after implement.

### 7. Quit / admin

- Quit: stop icon only; do **not** call `set_brightness(100, 0)`.
- Non-admin: keep startup print note only.

### 8. Tests

| Area | Location |
|------|----------|
| Ramp, settings, icon | `tests/test_brightness_logic.py` (extend / rewrite icon cases) |
| Hotkey table | move `test_hotkeys.py` → `tests/test_hotkeys.py` |
| Presets / icon_mode | same logic test module |

New / updated cases:

- `nearest_brightness_step(47) == 50`, `nearest_brightness_step(100) == 100`, clamp below 10 / above 100
- `matching_preset(100, 0) == "Day"`, `matching_preset(80, 25) == "Night"`, `matching_preset(80, 0) is None`
- `icon_mode(100, 0) == "day"`, `icon_mode(80, 25) == "night"`, `icon_mode(70, 0) == "neutral"`
- `PRESETS` contains exactly Day/Night with locked values
- Icon: size 64×64 RGBA for all modes; **no** dependence on digit glyphs
- Replace `test_tray_icon_no_warmth_bar_when_zero` (bar removed) with mode-distinguishable pixel checks, e.g. day vs night vs neutral differ; optional center-luminance / non-empty alpha in glyph region
- Existing ramp tests still pass after array implementation

### 9. Dependencies & CI

- `requirements.txt` — pin `pystray` and `Pillow` to current known-good minimums (or `>=` lower bounds after checking installed versions).
- `requirements-dev.txt` — `-r requirements.txt` + `pytest`.
- `.github/workflows/test.yml` — `windows-latest`, setup Python 3.11+, pip install dev, `python -m pytest -v`.
- `.gitignore` — add `.pytest_cache/`, `*.egg-info/`, `.venv/` as needed.

### 10. Docs drift

- **README** — features/menu/hotkeys match code; Day/Night; sun/moon/neutral icon; no slider; no “number in tray”; RegisterHotKey not `keyboard`; test paths under `tests/`.
- **Old design/plan (2026-05-28)** — add a short status banner: slider cancelled 2026-08-01; number tray icon superseded by mode glyphs in this spec. Do not rewrite the whole historical plan.
- Screenshots: regenerate `assets/tray-icon.png` / menu shot after implement (manual).

## Testing notes

**Sandbox / CI:** pure helpers, settings, icon pixels only.

**Manual (Windows display):**

1. Day menu → sun icon; Night menu → moon icon; Brighter/Dimmer off-preset → neutral icon.
2. Tooltip still shows exact brightness and warmth.
3. Left-click toggles Night ↔ Day and icon follows.
4. Hotkeys, sleep/resume re-apply, autostart toggle still work.
5. Quit leaves ramp unchanged; relaunch restores from settings and correct glyph.

## Risks

| Risk | Mitigation |
|------|------------|
| Sun/moon unreadable at 16–20px tray size | Bold simple shapes, high contrast, manual check on taskbar |
| Neutral confused with Day | No rays on neutral; Day always has rays |
| pystray left-click API differs by backend | Prefer `default=True` menu item; manual verify |
| Old icon tests assert warmth bar / number era | Rewrite those tests in the same change |
| Pinning deps too tight | Use lower bounds if exact pins unknown |
| Logging on pythonw | Guard prints; no new dependency |

## Success criteria

1. `python -m pytest -v` passes on Windows (local + CI).
2. Day applies 100/0; Night applies 80/25.
3. Left-click toggles Day ↔ Night as specified.
4. Tray icon is sun / moon / neutral — **never** a brightness number.
5. Exact Day → sun; exact Night → moon; any other pair → neutral.
6. Tooltip and Current line still show numeric brightness and warmth.
7. No slider code or menu entry.
8. README matches shipped behavior.
9. Ramp output identical in meaning to pre-change tests.
