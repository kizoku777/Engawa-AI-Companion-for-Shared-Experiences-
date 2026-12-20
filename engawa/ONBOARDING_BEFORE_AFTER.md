# First-Launch Onboarding & Tutorial — Before vs. After (Phase 4)

## 1. Objective

Reduce first-launch abandonment while **preserving 100% of privacy, consent, and safety guarantees** (zero forced permissions, zero silent observation, zero unconsented cloud transmission).

## 2. Adopted 6-Step Companion Flow (`OnboardingState`, `OnboardingView`, `VerandaTutorial`)

1. **Step 1 — はじめまして (`sc01a_onboarding_welcome.png`)**: Character greets warmly on the sunlit veranda; 3 concise bullet lines explain what Engawa does without a wall of text; top-level Skip is always available.
2. **Step 2 — あなたのことを教えてください**: Optional nickname, tone, and interests (0 required fields; skip or edit anytime later).
3. **Step 3 — どんなふうに過ごしましょうか？ (`sc01b_onboarding_preview.png`)**: Talk frequency, thinking depth, reaction style, overlay size — with **immediate live character reaction preview** using existing 53-action animations.
4. **Step 4 — 会話の準備**: Simplified DeepSeek API key entry + budget cap explanation. API registration is completely optional; **on-device mock/offline mode works immediately**, and live connection testing only runs when explicitly tapped by the user (with cost disclosure).
5. **Step 5 — 一緒に見るための準備 (`sc01c_onboarding_privacy.png`)**: Plain-language explanation of overlay permission rationale, observation scope, confidential app exclusion list, and **separate opt-in switches** for screen observation, audio observation, memory storage, and cloud sending.
6. **Step 6 — これからよろしくお願いしますね**: Warm farewell into the Veranda, followed by non-blocking one-time contextual coachmarks (`VerandaTutorial`: tap to chat, start co-viewing, drag to move, stop observation, view/delete memories) — re-enableable from Settings.

## 3. Quantitative Before vs. After Comparison

| UX Metric | Before (`main 0aef4e9`) | After (`feature/character-experience-and-portable-animation`) | Delta / Effect |
|---|---|---|---|
| Mandatory input fields at first launch | 0 (but user dropped onto unguided screen; API & privacy scattered in Settings) | **0** (all profile/API/consent fields optional or skippable) | Zero friction, clear guidance |
| Taps to reach Veranda (Skip path) | 0 (no onboarding) | **1 tap** (`スキップ` on Step 1) | Instant opt-out preserved |
| Taps from first launch to safe "一緒に過ごす" with clear consent understanding | ~7–10 taps (hunting through Settings + API + Privacy toggles) | **2 taps (skip → 一緒に過ごす)** or **6 guided taps** with live preview & explicit separate consents | Guided clarity without bloat |
| Estimated time to first meaningful interaction (guided, excluding API typing) | Unstructured (~60–120s hunting settings) | **~25–45s** (6 concise cards, measured via UI flow walkthrough; real-user timing pending human study) | Lower cognitive load |
| Usable without API key (device-only mode) | Partially unclear | **Explicitly supported & verified** (`sc01a` → `sc02` works with 0 API key) | Zero paywall drop-off |
| Interrupt / Resume / Rotation preservation | N/A | **Persisted step index & partial inputs** (`OnboardingState`, verified in `ImmersiveVerandaUxTest`) | Safe against backgrounding |
| Existing user upgrade safety | N/A | Existing preference keys & memories **100% untouched**; onboarding never replays after completion | Zero data loss |

## 4. Safety & Privacy Non-Regression Check

- Completing or skipping onboarding **never** turns on screen capture, audio capture, or cloud transmission (`ConsentDeviceTest` & `ImmersiveVerandaUxTest` PASS).
- `PrivacySanitizer` and confidential-app exclusion rules remain untouched and authoritative.
- Declining overlay or MediaProjection permission keeps all non-observation veranda/chat features fully functional.
