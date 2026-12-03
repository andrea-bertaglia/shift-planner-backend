# 08 · Convenzioni

## Lingua e nomi

- **Dominio in italiano**: tabelle, colonne, rotte, campi JSON, nomi di funzioni e variabili di dominio
  (`dipendente`, `turni_della_settimana`, `calcola_copertura`). Termini dal glossario di docs/01: sempre quelli.
- Parole tecniche standard restano in inglese quando è naturale (`router`, `session`, `token`, `fetch`).
- **Niente accenti nei nomi** di codice e file: `disponibilita`, `gravita`. Gli accenti vanno solo nei testi per l'utente.
- Commenti e messaggi di commit in italiano.

| Cosa | Stile | Esempio |
|---|---|---|
| Python: file, funzioni, variabili | `snake_case` | `riepilogo_ore.py`, `calcola_riepilogo_ore()` |
| Python: classi | `PascalCase` | `Dipendente`, `TurnoCrea`, `ErroreApp` |
| Schemi Pydantic | `<Entità><Uso>` | `DipendenteCrea`, `DipendenteModifica`, `DipendenteRisposta` |
| Tabelle SQL | plurale `snake_case` | `turni`, `dipendenti_competenze` |
| Rotte | plurale, minuscolo, trattino se serve | `/dipendenti/{id}/indisponibilita` |
| Codici errore/problema | `MAIUSCOLO_UNDERSCORE` | `TURNO_SOVRAPPOSTO` |
| JSON tra FE e BE | `snake_case` | `data_inizio` (anche il frontend lo usa così) |

## Python

- Type hint su tutte le funzioni (`def durata_ore(inizio: datetime, fine: datetime) -> Decimal:`).
- Funzioni corte con un solo compito; se superano ~30 righe, valutare di dividerle.
- Nessun `print` di debug nei commit (usare il debugger o `logging`).
- Mai SQL scritto concatenando stringhe.
- Le rotte non contengono regole di business: le chiedono a `servizi/`.

## Test

- `pytest` dalla root della repository. I test delle rotte usano un database separato `shift_planner_test`.
- Ogni funzione in `servizi/` ha i suoi test. Ogni bug trovato → prima un test che lo riproduce, poi la correzione.
- Nomi dei test che dicono il caso: `test_turni_adiacenti_non_si_sovrappongono`.
- I test controllano il `codice` di errore, non il testo del messaggio.

## Git

- Branch `main` sempre funzionante, si modifica solo tramite pull request.
- Un branch per task: `t15-crud-turni`. Una pull request per task, titolo `T15 · CRUD turni`,
  descrizione con cosa cambia e come provarlo.
- Messaggi di commit al presente: `T15: aggiunge controllo sovrapposizione in POST /turni`.
- Prima di ogni commit: test verdi e `git diff` riletto.
- Merge con **squash**: su `main` resta un commit per task.
- Mai su git: `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`.

## Documentazione

- Se una decisione cambia, si aggiorna **prima** il documento in `docs/` e poi il codice.
- Le nuove decisioni si registrano in `09-decisioni.md`.
- Le caselle della roadmap si spuntano a task completato.

Convenzioni JavaScript/React: repository frontend, [`docs/04-convenzioni.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/04-convenzioni.md).
