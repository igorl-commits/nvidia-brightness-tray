# NVIDIA Brightness Tray — Presets & Polish

**Date:** 2026-08-01  
**Status:** Approved design  
**Scope:** Extend `nvidia_brightness_tray.py` in place. No slider UI.

## Goal

Ship combo presets and polish items 7–10 from the project review:

1. **Hardening** — faster ramp build, clearer failure logs, keep gamma on quit.
2. **Tests & CI** — unify tests under `tests/`, pin deps, Windows pytest CI.
3. **Docs** — README and old plan/spec drift fixed (slider cancelled).
4. **UX** — Day / Night apply-only presets; left-click toggles Day ↔ Night.

## Decisions (locked)

| Topic | Choice |
|--------|--------|
| Slider | Removed / not useful — do not implement |
| Presets | Built-in **Day** and **Night** only |
| Preset model | Apply-only fixed pairs; no “Save current as…” |
| Separate Brightness / Warmth menus | Keep |
| Day | brightness 100, warmth 0 |
| Night | brightness 80, warmth 25 |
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

## Architecture

Still one file with pure helpers at module level:

- **Gamma** — `_compute_ramp`, `set_brightness` (array-backed ramp build).
- **Presets** — `PRESETS`, `nearest_brightness_step`, `matching_preset`.
- **Settings** — unchanged schema `{brightness, warmth}`; optional log on failure.
- **Logging** — `_log` / `_log_exc` for console-attached runs.
- **BrightnessApp** — menu + left-click toggle + existing hotkeys / power listener.

## Detailed design

### 1. Ramp build

Replace byte-string concatenation in `_compute_ramp` with a single `array('H')` (or equivalent) filled in the double loop, then `tobytes()`.

Invariants unchanged (existing tests must stay green):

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
```

```python
def matching_preset(brightness: int, warmth: int) -> str | None:
    """Return preset name if (b, w) equals a built-in pair exactly, else None."""
```

Apply path: menu or left-click calls existing `_apply(brightness=…, warmth=…)`.

### 4. Tray menu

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

No “Open sliders…”. Reset remains 100/0 (same as Day values; both stay as separate actions — Reset is explicit recovery wording).

### 5. Left-click UX

On tray **default (left) click**:

- If current state matches Night exactly → apply Day
- Else → apply Night

Right-click keeps the full menu. No new window.

Implementation: pystray `default=True` on a hidden or visible default action, or `icon.on_click` / menu item with `default=True` per pystray Windows behavior. Prefer one default menu action “Toggle Day/Night” marked `default=True` if that is the reliable Windows path; otherwise use the platform click hook. Verify manually on Windows after implement.

### 6. Quit / admin

- Quit: stop icon only; do **not** call `set_brightness(100, 0)`.
- Non-admin: keep startup print note only.

### 7. Tests

| Area | Location |
|------|----------|
| Ramp, settings, icon | `tests/test_brightness_logic.py` (extend) |
| Hotkey table | move `test_hotkeys.py` → `tests/test_hotkeys.py` |
| Presets / nearest step / match | `tests/test_brightness_logic.py` or `tests/test_presets.py` |

New cases:

- `nearest_brightness_step(47) == 50`, `nearest_brightness_step(100) == 100`, clamp below 10 / above 100
- `matching_preset(100, 0) == "Day"`, `matching_preset(80, 25) == "Night"`, `matching_preset(80, 0) is None`
- `PRESETS` contains exactly Day/Night with locked values
- Existing ramp tests still pass after array implementation

### 8. Dependencies & CI

- `requirements.txt` — pin `pystray` and `Pillow` to current known-good minimums (or `>=` lower bounds after checking installed versions).
- `requirements-dev.txt` — `-r requirements.txt` + `pytest`.
- `.github/workflows/test.yml` — `windows-latest`, setup Python 3.11+, pip install dev, `python -m pytest -v`.
- `.gitignore` — add `.pytest_cache/`, `*.egg-info/`, `.venv/` as needed.

### 9. Docs drift

- **README** — features/menu/hotkeys match code; Day/Night; no slider; RegisterHotKey not `keyboard`; test paths under `tests/`.
- **Old design/plan (2026-05-28)** — add a short status banner: slider cancelled 2026-08-01; superseded by this spec for UX direction. Do not rewrite the whole historical plan.

## Testing notes

**Sandbox / CI:** pure helpers and settings only.

**Manual (Windows display):**

1. Day / Night menu items apply both values and update icon + checkmarks.
2. Left-click toggles Night ↔ Day.
3. Brightness radio tracks nearest step after values that are multiples of 10.
4. Hotkeys, sleep/resume re-apply, autostart toggle still work.
5. Quit leaves ramp unchanged; relaunch restores from settings.

## Risks

| Risk | Mitigation |
|------|------------|
| pystray left-click API differs by backend | Prefer `default=True` menu item; manual verify on Windows |
| Pinning deps too tight | Use lower bounds if exact pins unknown |
| Logging on pythonw | Guard prints; no new dependency |

## Success criteria

1. `python -m pytest -v` passes on Windows (local + CI).
2. Day applies 100/0; Night applies 80/25.
3. Left-click toggles Day ↔ Night as specified.
4. No slider code or menu entry.
5. README matches shipped behavior.
6. Ramp output identical in meaning to pre-change tests.
