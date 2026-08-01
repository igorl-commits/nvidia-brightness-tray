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
5. **Icon** — tray glyph is **only sun or moon** (no number). Mode from warmth: any warmth means Night.

## Decisions (locked)

| Topic | Choice |
|--------|--------|
| Slider | Removed / not useful — do not implement |
| Presets | Built-in **Day** and **Night** only |
| Preset model | Apply-only fixed pairs; no “Save current as…” |
| Separate Brightness / Warmth menus | **Keep** (fine control) |
| Hotkeys Brighter / Dimmer | **Keep** |
| Day preset apply | brightness 100, warmth 0 |
| Night preset apply | brightness 80, warmth 25 |
| Tray icon | **Sun or moon only** — never a percentage |
| Icon / mode rule | **`warmth == 0` → Day (sun); `warmth != 0` → Night (moon)** |
| Exact numbers | Tooltip + “Current:” menu line only |
| Day/Night menu checkmarks | **Exact** pair match only |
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
- Number badge on the tray icon
- Neutral third icon state
- Distance / “nearer preset” icon math

## Architecture

Still one file with pure helpers at module level:

- **Gamma** — `_compute_ramp`, `set_brightness` (array-backed ramp build).
- **Presets** — `PRESETS`, `nearest_brightness_step`, `matching_preset`, `mode_from_warmth`.
- **Icon** — `_make_tray_icon_image` draws sun or moon from `mode_from_warmth(warmth)`.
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

### 3. Presets and mode (pure)

```python
PRESETS = (
    ("Day", 100, 0),
    ("Night", 80, 25),
)
```

```python
def nearest_brightness_step(brightness: int, step: int = STEP) -> int:
    """Clamp brightness to 10..100, snap to nearest step for Brightness menu radios."""

def matching_preset(brightness: int, warmth: int) -> str | None:
    """Exact pair match → 'Day' / 'Night' / None (menu checkmarks only)."""

def mode_from_warmth(warmth: int) -> str:
    """
    Display mode for icon and left-click toggle.
    warmth == 0 → 'Day'
    warmth != 0 → 'Night'   # any amber tint is night mode
    """
```

Clamp warmth to 0..100 before the test (same as settings). Brightness does **not** affect sun vs moon.

| warmth | mode_from_warmth | Icon |
|--------|------------------|------|
| 0 | Day | Sun |
| 1..100 | Night | Moon |

| (b, w) | matching_preset | mode_from_warmth |
|--------|-----------------|------------------|
| (100, 0) | Day | Day |
| (80, 25) | Night | Night |
| (70, 0) | None | Day |
| (100, 50) | None | Night |
| (80, 0) | None | Day |

Apply path: menu or left-click calls existing `_apply(brightness=…, warmth=…)`.

### 4. Tray icon (redesign)

**Replace** the large percentage digit + warmth bar.

`_make_tray_icon_image(brightness, warmth)` stays a pure 64×64 RGBA drawer:

1. `mode = mode_from_warmth(warmth)` → `"Day"` or `"Night"`
2. Dark rounded square background (keep current chrome).
3. Draw one glyph:

| mode | Glyph | Color intent |
|------|--------|----------------|
| Day | Sun — filled circle + short rays | Cool light yellow / soft white |
| Night | Crescent moon | Pale amber / soft gold |

Brightness may optionally scale sun/moon fill lightness slightly (readable range only); it must not change which glyph is drawn. Prefer simple fixed colors if lightness tuning is unclear.

**Must not draw:** percentage text, warmth bar, neutral disk.

**Exact numbers live in:**

- Tooltip / `icon.title` — `{mode} · {b}% · warm {w}%` plus apply status  
  (`mode` from `mode_from_warmth`; numbers are source of truth when not an exact preset).
- Disabled menu line `Current: N% · warm N%`

v1: Pillow draw (no PNG fixtures for tests). Optional later: `assets/icon-final/`.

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

Warmth **Off (0)** → sun icon. Any warmth preset above Off → moon icon, even if Night menu item is not checked.

### 6. Left-click UX

On tray **default (left) click**:

- If `mode_from_warmth(current_warmth) == "Night"` (warmth ≠ 0) → apply **Day** `(100, 0)`
- Else → apply **Night** `(80, 25)`

Left-click always jumps to a full named preset. Right-click keeps the full menu. No new window.

Implementation: pystray `default=True` on a default action, or platform click hook. Prefer `default=True` menu item if that is the reliable Windows path. Verify manually on Windows after implement.

### 7. Quit / admin

- Quit: stop icon only; do **not** call `set_brightness(100, 0)`.
- Non-admin: keep startup print note only.

### 8. Tests

| Area | Location |
|------|----------|
| Ramp, settings, icon | `tests/test_brightness_logic.py` (extend / rewrite icon cases) |
| Hotkey table | move `test_hotkeys.py` → `tests/test_hotkeys.py` |
| Presets / mode_from_warmth | same logic test module |

New / updated cases:

- `nearest_brightness_step(47) == 50`, clamp edges
- `matching_preset` exact Day/Night/None
- `mode_from_warmth(0) == "Day"`, `mode_from_warmth(1) == "Night"`, `mode_from_warmth(25) == "Night"`, `mode_from_warmth(100) == "Night"`
- Brightness ignored for mode: e.g. `mode_from_warmth` does not take brightness, or if it does, changing b alone never flips mode
- `PRESETS` locked values
- Icon: 64×64 RGBA; day (w=0) and night (w>0) images are not pixel-identical; no digit-based assertions
- Remove `test_tray_icon_no_warmth_bar_when_zero` (bar gone)
- Existing ramp tests still pass after array implementation

### 9. Dependencies & CI

- `requirements.txt` — pin or lower-bound `pystray` and `Pillow` after checking installed versions.
- `requirements-dev.txt` — `-r requirements.txt` + `pytest`.
- `.github/workflows/test.yml` — `windows-latest`, Python 3.11+, pip install dev, `python -m pytest -v`.
- `.gitignore` — add `.pytest_cache/`, `*.egg-info/`, `.venv/` as needed.

### 10. Docs drift

- **README** — Day/Night; sun when warmth 0, moon when warmth ≠ 0; fine menus kept; no slider; no tray number; RegisterHotKey; tests under `tests/`.
- **Old design/plan (2026-05-28)** — banner: slider cancelled; number icon superseded by sun/moon from warmth.
- Screenshots: regenerate after implement (manual).

## Testing notes

**Sandbox / CI:** pure helpers, settings, icon pixels only.

**Manual (Windows display):**

1. Day or any warmth-0 state → sun; any warmth > 0 → moon; tooltip shows real %.
2. Day/Night menu checks only on exact pairs (100/0 and 80/25).
3. Left-click: warmth>0 → Day 100/0; warmth=0 → Night 80/25.
4. Hotkeys, sleep/resume, autostart still work.
5. Quit leaves ramp unchanged; relaunch restores settings + correct glyph.

## Risks

| Risk | Mitigation |
|------|------------|
| Dim + cold (low b, w=0) still shows sun | Accept: user rule is warmth-defined night |
| Bright + warm shows moon | Accept: any tint is night |
| Sun/moon unreadable at tray size | Bold simple shapes; manual taskbar check |
| pystray left-click | `default=True` + manual verify |
| Old icon tests | Rewrite in same change |

## Success criteria

1. `python -m pytest -v` passes on Windows (local + CI).
2. Day applies 100/0; Night applies 80/25.
3. Left-click toggles full Day ↔ Night from warmth mode.
4. Tray icon is **only** sun or moon — never a number, never neutral.
5. Icon/mode: warmth == 0 → Day/sun; warmth != 0 → Night/moon.
6. Day/Night menu checks use exact `matching_preset` only.
7. Tooltip and Current line still show numeric brightness and warmth.
8. Fine Brightness/Warmth menus and hotkeys remain.
9. No slider code or menu entry.
10. README matches shipped behavior.
11. Ramp tests remain meaningful and green.
