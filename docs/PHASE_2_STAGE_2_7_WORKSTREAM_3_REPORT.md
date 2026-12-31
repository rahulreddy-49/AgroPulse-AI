# AgroPulse-AI — Phase 2 Stage 2.7 Workstream 3 Report

**Stage / Workstream:** Phase 2 Stage 2.7 — Workstream 3 (`Legacy Tutor Alignment, Accessibility, Security & End-to-End Quality Assurance`)  
**Starting Git Baseline:** `90951cb0469a3555270f0a0efc5b7e477a7c9084` (`main == origin/main`)  
**Status:** **Workstream 3 Complete (Workstream 4 Gated; Figma Pages 09 & 18–20 Deferred)**  

---

## 1. Legacy `AITutor` Audit & Alignment

- **Entry Points Audited (`frontend/src/pages/Dashboard.tsx:1356, 1383`, `AITutor.tsx`):**
  - Previously, `Dashboard.tsx` mounted `<AITutor mode="floating" />` (`fixed bottom-3 right-3 z-40`), overlapping the sticky mobile navigation bar on `320px`/`390px` viewports and opening a duplicate freeform chatbot drawer, while `/dashboard?tab=tutor` mounted `<AITutor mode="embedded" />`.
- **Focused Fixes Applied (`frontend/src/components/AITutor.tsx`):**
  - **Removed Floating Modal Drawer:** Replaced the floating modal chat drawer in `mode="floating"` with a single lightweight launcher `<Link to="/assistant">` (`Grounded Assistant`, `fixed bottom-20 md:bottom-6 right-4 z-30`), clearing the mobile bottom bar cleanly (`01_legacy_tutor_alignment.png`) with zero competing overlay.
  - **Embedded Transition Banner:** Retained clean `/dashboard?tab=tutor` compatibility while adding a top migration banner routing users primarily to `/assistant` and preserving valid `<textarea>` keyboard shortcuts and inline-markdown safety.
  - **No Broad Dashboard Refactor:** `Dashboard.tsx` structure remained untouched.

---

## 2. Accessibility Audit & Targeted Improvements

- **`DetailSheet` Focus Management (`frontend/src/components/ui/StateViews.tsx`):**
  - Added capture-phase `Escape` handler, initial focus placement onto `panelRef`, `Tab`/`Shift+Tab` keyboard focus trap across sheet controls (preventing focus escape onto background inputs identified during live mobile Dark QA), and focus restoration to `previousFocusRef` on close.
- **`GroundedAssistantView.tsx`, `GroundedConsentPanel.tsx`, `GroundedResponseCard.tsx`:**
  - Removed sticky positioning below `sm` (`sm:sticky sm:bottom-4`) so the composer never floats over content on `320px`/`390px` screens.
  - Added polite screen-reader live region (`role="status" aria-live="polite" aria-atomic="true"`) announcing response arrival, cancellation, errors, and session reset.
  - Added `aria-hidden="true"` to all decorative Lucide icons across the Assistant components and added `[overflow-wrap:anywhere]` on provenance metadata lines.
- **Boundary:** Formal WCAG certification is **not** claimed without a complete third-party conformance audit.

---

## 3. Consent & Privacy Security Verification (Live Payload Inspection)

- **`sessionEpochRef` & In-Flight Consent Lock (`GroundedAssistantView.tsx`):**
  - Prevents stale/aborted or pre-reset async promises from updating session state (`if (requestEpoch !== sessionEpochRef.current) return`) and displays `inFlightConsentCount` separately when a query is running.
- **DevTools `get_network_request` Payload Proof:**
  - **Journey A (`0/7` Default, `reqid=1245`, HTTP `200`):** Verified `consent` booleans all `false`, zero `crop`/`location`/`soil`/`economics` keys sent.
  - **Journey B (`Market Only`, `reqid=1247`, HTTP `200`):** Verified `market_context: true`, all 6 other booleans `false`, zero unrelated context attached, honest `CONSENT OFF` / `Crop Context required` gap.
  - **Journey C (Schemes `PM-KISAN, PMFBY, KCC, PM-KUSUM`, `reqid=1248`, HTTP `200`):** Verified separate `PORTAL: VERIFIED`, `ELIGIBILITY: NEEDS REVIEW`, `REQUIRED DOCS: NEEDS REVIEW`, and `NO LIVE STATUS API` badges plus unavailable ops disclosures; `Disable All Scopes` reset cleanly to `0/7`.
  - **Journey D (Hindi `हिन्दी`, `reqid=1249`, HTTP `200`):** Verified `"language":"hi"` transmitted and localized Hindi 4-part output rendered.
  - **Journey E (`Offline`, `Retry`, `New Session`, `Escape`):** Verified offline `net::ERR_INTERNET_DISCONNECTED` alert + `Retry` recovery (`reqid=1607`, HTTP `200`), `New Session` clearing session state (`0` `localStorage`/`sessionStorage`/DB persistence).

---

## 4. Verification, Build & Browser Evidence

- **Frontend Unit & Regression Tests (`node --test tests/*.test.mjs`):** **`105 / 105` passed** (`1954.37ms`, `0` failed, `0` skipped — includes new Workstream 3 assertions in `phase2Stage27Assistant.test.mjs`).
- **TypeScript (`npx tsc --noEmit`):** **`0` errors**.
- **ESLint (`npm run lint`):** **`0` errors**.
- **Vite Build (`npm run build`):** **Passed (`20.80s`)**.
- **Production Dependency Audit (`npm audit --omit=dev`):** **`0` vulnerabilities**.
- **Browser QA Captures (`docs/evidence/phase_2/stage_2_7/workstream_3/`):** `7` verified PNGs covering legacy `AITutor` alignment (`390x844`), Journeys A/C/D, Mobile Dark `390x844`, Narrow Mobile `320x700`, and Offline Error/Retry (`0` uncaught JS console errors).
- **Protected Assets (`6/6` SHA-256) & Phase 2C Docs (`6/6`):** Verified intact.
- **Figma (`DEFERRED`) & Exclusions:** Pages `09` and `18–20` remain `DEFERRED`; zero chat persistence, voice STT/TTS, CV disease diagnosis, Admin UI, cron jobs, or backend endpoints added.
