# Dialogue & Speech Bubble Presentation Report (Phase 5)

## 1. Design Goal

Transform Engawa's responses from a generic messaging-app box into **natural in-scene speech** synchronized with character expressions, rhythm, and physical presence — without modifying the underlying conversation/cognition engine (`Ai.java`, `CompanionPolicy`) and with **0 additional paid LLM calls**.

## 2. Implementation Architecture

- **`SpeechBubbleStyle.java`**: 11 semantic emotion styles (`NORMAL`, `JOY`, `SURPRISE`, `SAD`, `CONFUSED`, `INSIGHT`, `EXASPERATED`, `TSUKKOMI`, `SHY`, `RECALL`, `URGENT`).
  - **Non-color accessibility cues**: Every style combines a distinct accent bar, subtle symbol badge (`♪ わくわく`, `✦ 考察`, `> ちょっと！`, `▲ お知らせ`, etc.), and theme-adaptive high-contrast ink/surface colors (so colorblind users never rely on hue alone).
- **`SpeechBubbleView.java`**:
  - **Natural pacing without annoying slow typewriter delays**: Crisp entrance + reading-time-aware auto-dismiss (`calculateDisplayDurationMs`: scales smoothly by character count, clamping short exclamations so they don't linger and giving long insights comfortable reading time).
  - **Long-text readability**: Long insights collapse gracefully with an explicit expand/collapse control and `履歴` (history) shortcut, never silently truncating or altering generated text.
  - **Dedupe & anti-spam**: Suppresses accidental duplicate consecutive lines and coalesces rapid bursts cleanly.
  - **Immediate user control**: Dismiss button (`×`), tap-to-expand, and immediate clear on emergency observation stop (`Veranda.onEmergencyStop()`).
- **`SpeechExpressionDirector.java`**:
  - Coordinates **pre-speech reaction beat** → **speech bubble + lip-sync** → **post-speech afterglow**, allowing silent body reactions to precede or replace speech during quiet viewing/study scenarios.
  - **No exposed internal chain-of-thought**: Thinking/insight states are expressed via attentive posture, gaze, and the calm `✦ 考察` badge rather than dumping raw model reasoning or model IDs.

## 3. Overlay & Game/Video Non-Intrusion

- `MuseOverlay.java` and `Veranda.java` position speech bubbles relative to the character anchor with screen-edge clamping so bottom game controls and subtitle zones remain unobstructed.
- Single tap on character opens standard Android IME input (`Composer.java`), sends via existing `ChatPanel` / `Ai` pathway, closes IME, and returns focus cleanly to the host app on overlay dismissal.
- During active user speech or emergency stop, delayed responses/bubbles are suppressed so stale lines never pop up after the user stops observation.

## 4. Real Android 15 Rendered Evidence

| Emotion / Mode | Screenshot | Verified Behavior |
|---|---|---|
| Sad (game loss) | `SCENARIO_SCREENSHOTS/sc03a_game_loss.png` | Calm muted tone, legible text |
| Joy (comeback win) | `SCENARIO_SCREENSHOTS/sc03b_game_comeback_win.png` | Bright accent + `♪ わくわく` cue |
| Insight (anime foreshadowing) | `SCENARIO_SCREENSHOTS/sc04_anime_tense_insight.png` | `✦ 考察` cue + warm evening harmony |
| Silent companion (reading in rain) | `SCENARIO_SCREENSHOTS/sc05_reading_rain_quiet.png` | Speech suppressed; quiet presence only |
| Recall / encouragement (study) | `SCENARIO_SCREENSHOTS/sc06_study_encouragement.png` | Gentle warm cue without clutter |
| Tsukkomi (Stage 4 mesh humor) | `SCENARIO_SCREENSHOTS/sc07_humor_stage4_mesh_itako.png` | `> ちょっと！` crimson bar + half-lidded side-eye |
| Night Normal | `SCENARIO_SCREENSHOTS/sc08_night_rest.png` | Dark translucent slate surface, glare-free white text |
| Urgent Stop Confirmation | `SCENARIO_SCREENSHOTS/sc10_stop_interrupt_resume.png` | `▲ お知らせ` immediate stop feedback |
