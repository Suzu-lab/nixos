# Credits

## clawd-desktop-buddy

Source: `github:elf178174-maker/clawd-desktop-buddy` @ `21248d9b8a8d893d467bf6eeb1ffe24265612e0e`.
MIT License, Copyright (c) 2026 Computerbror. Full text: `modules/ai/hermes/reika-guard/LICENSE.clawd`.

Ported (logic, re-written in Python), with the notice kept in each file's header:

| Ours | From |
|---|---|
| `modules/ai/hermes/reika-guard/wrap.py` `wrap_untrusted` | `src/brain/agent/prompt.ts` `wrapUntrusted` |
| `modules/ai/hermes/reika-guard/urls.py` `URL_RE`, `norm_url`, `urls_in_text` | `src/brain/agent/runner.ts` `URL_RE`, `normUrl`, `collectUrls` |

Seeding seen URLs from summon context (page, draft, selection) follows `runner.ts:189`.

Phase 4 (JavaScript, adapted to a Firefox WebExtension; licence copy in
`modules/ai/reika-desktopd/zen-extension/LICENSE.clawd`):

| Ours | From |
|---|---|
| `modules/ai/reika-desktopd/zen-extension/background.js` (`pageExtract`, `pageWriteField`, focused-field lookup through shadow roots, Reddit extractor) | `resources/extension/background.js` (`extractPage`, `writeDraft`, `readDraft`) |
| `modules/ai/reika-desktopd/zen-extension/popup.*` (structure) | `resources/extension/popup.*` |
| `tests/companion/phase4/fixtures/reddit-thread.html` (thread content) | `tests/e2e/fixtures/reddit-thread.html` |

Phase 6 (prompt text, adapted to Hermes' skill format and tools; licence copy in
`modules/ai/hermes/skills/LICENSE.clawd`):

| Ours | From |
|---|---|
| `modules/ai/hermes/skills/{comment-refine,writing-polish,web-research,build-triage,file-organizer}/SKILL.md` | `resources/skills/<same>/SKILL.md` |
| `modules/ai/reika-desktopd/reika_ctl.py` `ACTIONS` prompts | `src/shared/quick-actions.ts` |

## Mozilla Readability

`modules/ai/reika-desktopd/zen-extension/vendor/Readability.js`, copied byte-for-byte from Clawd's
`resources/extension/vendor/`. Apache License 2.0, Copyright (c) 2010 Arc90 Inc; licence file
alongside (`Readability.LICENSE.md`).
