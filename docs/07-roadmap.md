# 07 · Roadmap del backend

> Prima uno scheletro che funziona, poi una funzione alla volta.
> La numerazione dei task è comune alle due repository: i task del frontend (T16–T22 e la parte FE di T23–T26)
> sono nella roadmap della repository frontend,
> [`docs/03-roadmap.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/03-roadmap.md).
> Spunta la casella quando il task rispetta il "Fatto quando".

## Come si lavora un task

1. Branch dedicato da `main` aggiornato (`t15-crud-turni`).
2. Implementazione a piccoli passi, test scritti insieme al codice.
3. `pytest` verde e prova manuale da `http://localhost:8000/docs`.
4. Casella del task spuntata qui sotto, commit, push e pull request verso `main` (cosa cambia, come provarlo).
5. Revisione della PR e merge con squash: un commit per task su `main`.

Ogni task indica il **file di test** che lo verifica: `pytest tests/<file>` esegue solo quei test, `pytest` tutti.

---

## Fase 0 · Preparazione

- [x] **T00 · Repository**
  Python 3.12+, PostgreSQL, git, GitHub CLI (`gh auth login`). Repository GitHub `shift-planner-backend` collegata come `origin`;
  `git init -b main`, primo commit con `docs/`, `README.md`, `CLAUDE.md`, `.gitignore`, `.env.example`.
  *Fatto quando:* `git push` funziona; `git status` non mostra file `.env`.

## Fase 1 · Scheletro e database

- [x] **T01 · Scheletro FastAPI** — `app/main.py` con `GET /salute` e CORS per `FRONTEND_URL`, `config.py`, `requirements.txt` (versioni fissate), `.venv`.
  *Fatto quando:* `fastapi dev app/main.py` parte e `/docs` si apre. *Test:* `tests/test_salute.py`.
- [x] **T02 · Database e modelli** — `schema.sql` (da docs/02), `database.py`, `modelli.py`, fixture del database di test in `tests/conftest.py`.
  *Fatto quando:* `psql -h localhost -U postgres -d shift_planner -f schema.sql` crea le tabelle. *Test:* `tests/test_modelli.py` (inserisce e rilegge un dipendente).
- [x] **T03 · Errori parlanti** — `errori.py` + i 4 gestori in `main.py` (docs/05).
  *Fatto quando:* una rotta inesistente risponde `404` nel formato unico. *Test:* `tests/test_errori.py`.
- [x] **T04 · Seed** — `seed.py` secondo docs/02 (le password si aggiungono in T07).
  *Fatto quando:* dopo il seed ci sono 20 dipendenti e la settimana demo ha i turni. *Test:* `tests/test_seed.py`.
- [x] **T05 · CRUD competenze** (US-04)
  *Fatto quando:* le rotte di docs/03 sezione Competenze funzionano, inclusi `COMPETENZA_GIA_ESISTENTE` e `COMPETENZA_IN_USO`. *Test:* `tests/test_rotte_competenze.py`.
- [x] **T06 · CRUD dipendenti** (US-02, US-03) — con matricola e `competenze_ids`.
  *Fatto quando:* creo, modifico, disattivo; `MATRICOLA_GIA_USATA` funziona. *Test:* `tests/test_rotte_dipendenti.py`.

## Fase 2 · Login e anagrafica completa

- [x] **T07 · Login JWT** (US-01) — `sicurezza.py` (pwdlib, pyjwt), `dipendenze.py`, `rotte/autenticazione.py` (`/login`, `/me`), password nel seed.
  *Fatto quando:* login con gli account demo funziona; `/me` senza token → 401 nel formato unico. *Test:* `tests/test_autenticazione.py`.
- [x] **T08 · Proteggere le rotte** — `solo_responsabile` sulle rotte gestionali; fixture con i due token.
  *Fatto quando:* senza token 401, con token dipendente 403, con token responsabile 200. *Test:* `tests/test_permessi.py`.
- [x] **T09 · Indisponibilità** (US-05). *Test:* `tests/test_rotte_indisponibilita.py`.
- [x] **T10 · Fabbisogno** (US-06) con `FABBISOGNO_SOVRAPPOSTO`. *Test:* `tests/test_rotte_fabbisogno.py`.

## Fase 3 · Turni e motore di validazione

- [x] **T11 · Servizi sul tempo** — `servizi/tempo.py`. Solo funzioni pure.
  *Test:* `tests/test_tempo.py` (adiacenti, sovrapposti, mezzanotte, cambio ora).
- [x] **T12 · Validazione del singolo turno** — `servizi/problemi.py`, `servizi/validazione.controlla_turno`.
  *Test:* `tests/test_validazione.py` (tutti i bloccanti, indisponibilità, non assegnato).
- [x] **T13 · Ore e copertura** — `riepilogo_ore.py`, `copertura.py`, `controlla_settimana`.
  *Test:* `tests/test_riepilogo_ore.py`, `tests/test_copertura.py`.
- [x] **T14 · Settimane** — `POST/GET /settimane`, `GET /settimane/{data_inizio}` con turni, problemi, ore, copertura.
  *Test:* `tests/test_rotte_settimane.py`.
- [x] **T15 · CRUD turni** (US-08) — `POST/GET/PATCH/DELETE /turni` che usano i servizi; `409 TURNO_NON_VALIDO`; `TURNO_FUORI_SETTIMANA`.
  *Fatto quando:* da `/docs` si può provocare ogni bloccante e ogni avviso di docs/04. *Test:* `tests/test_rotte_turni.py`.

> 🎯 **Traguardo backend MVP:** tutte le rotte MVP funzionano da `/docs` e `pytest` è tutto verde.
> Da qui si può lavorare sul frontend (T16–T22).

## Fase 5 · Priorità alta (parte backend)

- [x] **T23-BE · Pubblicazione** (US-13) — `POST /settimane/{data_inizio}/pubblica` con conferma avvisi. *Test:* `tests/test_pubblicazione.py`.
- [x] **T24-BE · I miei turni** (US-14) — `GET /me/turni`, solo settimane pubblicate, `modificato_dopo_pubblicazione`. *Test:* `tests/test_me_turni.py`.

## Fase 6 · Rifinitura

- [x] **T25-BE · Pulizia** — README aggiornato, nessun `print` di debug, test verdi, nomi coerenti.
- [ ] **T26-BE · Prova generale** — database ricreato da zero seguendo solo il README.

## Estensioni (parte backend)

- [ ] E1 · Duplicazione settimana (`POST /settimane/{data}/duplica`)
- [ ] E2 · Riposo minimo 11 ore (avviso `RIPOSO_INSUFFICIENTE`)
- [ ] E3 · Validazione senza salvataggio (`POST /settimane/{data}/valida`)
- [ ] E4 · Il dipendente modifica le proprie indisponibilità
- [ ] E5 · Indisponibilità su data specifica (tabella `eccezioni_indisponibilita`)
- [ ] E6 · Vincolo di esclusione PostgreSQL (docs/02)
- [ ] E8 · Creazione account dipendente dal responsabile
