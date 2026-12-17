# Synchroniseren met vast ritme — bouwplan
**Spec:** `docs/superpowers/specs/2026-12-17-sync-ritme-design.md` · Uitvoering volgens skill taken-verdelen.

### Task 1 (Claude zelf: telefoon en proef/uitvoeren-logica)
- `kern/synclog.py`: `noteer(werkmap, soort, **aantallen)`, `laatste(werkmap) -> {"ophalen": {...}|None, "naar_telefoon": {...}|None}` (elk met `"wanneer"` ISO).
- `kern/telefoon.py`: `verwijder(pad)` (rm -f, daarna controle); `tests/nep_adb.py` kent `rm -f`.
- `acties/alle.py` Bijwerken: geen weigering meer; waarschuwing `{"tekst", "bevestig": True, "knop"?}`; uitkomsten
  `verwijderen op telefoon` / `alleen op telefoon`; gewijzigd via `.ltcnieuw`; synclog. Ophalen: waarschuwing als de laptop
  nog wijzigingen heeft voor de telefoon; synclog.
- `kern/taken.py`: `start_uitvoeren(plan_id, bevestigd=False)` weigert een plan met `waarschuwing.bevestig` zonder bevestigd.
- `app.py`: `/api/uitvoeren` geeft `bevestigd` door; `GET /api/synclog`.
- Tests: `tests/test_vangnet.py`, `tests/test_review.py` (gedrag aangepast), nieuwe `tests/test_sync.py`.

### Task 2 (Sonnet: scherm)
- Bij een waarschuwing met `bevestig`: vinkje "Toch doorgaan" dat Uitvoeren pas aanzet; POST `/api/uitvoeren` met `bevestigd: true`.
- Naar telefoon en Nieuwe foto's tonen "Laatst opgehaald: …" / "Laatst naar telefoon: …" uit `/api/synclog`.
- Proef-samenvatting toont "verwijderen" en "alleen op telefoon". UI-test uitbreiden.
