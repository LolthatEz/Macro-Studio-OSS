# Macro Studio Smoke Test Checklist

Use this checklist on the packaged `MacroStudio.exe` before sharing a release.

## 1) Launch & Basic UI

- [ ] App launches without crash.
- [ ] Header, three-pane layout, and tabs render correctly.
- [ ] Theme switch works (`Light Productivity` and `Dark Pro`).
- [ ] App can close and reopen cleanly.

## 2) Macro CRUD

- [ ] Create a new macro.
- [ ] Rename, duplicate, and delete a macro.
- [ ] Import a macro JSON file.
- [ ] Settings persist after restart (profile, selected macro, theme).

## 3) Recording & Playback

- [ ] Record mouse click + key press sequence.
- [ ] Stop recording and verify steps were added.
- [ ] Play macro once.
- [ ] Play macro with loop count > 1.
- [ ] Press stop playback while running; playback should stop promptly.

## 4) Advanced Steps

- [ ] Add `image_wait` and verify timeout behavior.
- [ ] Add `image_click` and verify `on_fail` actions (`stop`, `continue`, `skip`).
- [ ] Add `window_focus` step and verify behavior when title exists / missing.
- [ ] Add `loop_begin`/`loop_end` and verify loop execution.

## 5) Scheduling & Hotkeys

- [ ] Configure interval schedule and verify trigger.
- [ ] Configure daily schedule and verify one run per day behavior.
- [ ] Set app hotkeys (`record`, `stop`, `play`, `stop playback`) and verify.
- [ ] Set macro-level hotkey and verify it runs the selected macro.

## 6) Reliability & Recovery

- [ ] Kill app during save and relaunch; macros should still load.
- [ ] Corrupt a macro JSON intentionally; app should recover from `.bak` when available.
- [ ] Check run log for dependency diagnostics (OCR/window feature availability).

## 7) OCR Path (if installed)

- [ ] Verify run log detects Tesseract path.
- [ ] Add `text_click` step and confirm OCR click works.

