# Shift Planner · Backend

API FastAPI per pianificare a mano i turni settimanali di un piccolo punto vendita (~20 dipendenti).
Il sistema non genera i turni: controlla conflitti, indisponibilità, monte ore e copertura.
Il frontend è nella repository `shift-planner-frontend` (in locale: `../shift-planner-frontend`).

## Documentazione

`docs/` è la fonte di verità: leggi le sezioni che servono al task. Se codice e documenti non coincidono, segnalalo.

| File | Contenuto |
|---|---|
| `docs/01-specifiche.md` | Obiettivo, glossario, permessi, priorità, user story con criteri di accettazione |
| `docs/02-database.md` | Schema, `schema.sql`, tipi, seed |
| `docs/03-api.md` | Contratto delle API (lo consuma anche il frontend) |
| `docs/04-motore-validazione.md` | Regole bloccanti/avvisi, regole sul tempo, copertura, test obbligatori |
| `docs/05-errori.md` | Formato unico degli errori e catalogo dei codici |
| `docs/06-architettura.md` | Struttura delle cartelle, responsabilità dei livelli, librerie |
| `docs/07-roadmap.md` | Task del backend con "Fatto quando" e file di test |
| `docs/08-convenzioni.md` | Nomi, stile, test, git |
| `docs/09-decisioni.md` | Motivazioni delle scelte |

## Stack

Python 3.12, FastAPI, SQLAlchemy 2 (stile `Mapped`, sincrono), psycopg 3, PostgreSQL, Pydantic,
pyjwt + `HTTPBearer`, pwdlib, pytest. Database creato con `schema.sql` (niente Alembic, niente `create_all`).

## Comandi

```bash
# dalla root della repository, con .venv attivo
fastapi dev app/main.py                # http://localhost:8000/docs
pytest                                 # tutti i test
pytest tests/test_validazione.py       # i test di un file
psql -h localhost -U postgres -d shift_planner -f schema.sql    # ricrea le tabelle (CANCELLA i dati)
python seed.py                         # dati di prova
```

## Regole

1. Le regole di business stanno **solo** in `app/servizi/`, come **funzioni pure** (niente DB, niente FastAPI).
2. Ogni errore usa il formato `{"errore": {"codice", "messaggio", "dettagli"}}` tramite `ErroreApp`.
   Messaggi in italiano con nomi, giorni e orari veri. 409 per le regole di business, 422 per i dati malformati.
3. Orari: intervalli `[inizio, fine)`, fuso `Europe/Rome` via `zoneinfo`, mai datetime senza fuso nella logica.
4. Nomi di dominio in italiano, senza accenti nel codice. Termini del glossario: **competenza** (non "ruolo"), **indisponibilità**, **responsabile**.
5. Permessi controllati con `Depends`. Il dipendente si identifica dal token, mai da un parametro.
6. Mai leggere, stampare o mettere su git `.env`. I valori di esempio vanno in `.env.example`.
7. I dipendenti non si cancellano: si disattivano.
8. Ogni modifica al contratto delle API va riportata in `docs/03-api.md` e segnalata, perché richiede un task nel frontend.
9. Codice semplice, solo quello che serve al task. Nuove librerie solo se motivate in `docs/09-decisioni.md`.
10. Ogni funzione in `servizi/` ha i suoi test; un bug corretto ha un test che lo riproduce.

## Git

- Un task della roadmap = un branch (`t15-crud-turni`) = una pull request verso `main`, merge con squash.
- **Commit, push, apertura e merge delle pull request solo dopo conferma esplicita dell'utente.**
