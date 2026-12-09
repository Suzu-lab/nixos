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
