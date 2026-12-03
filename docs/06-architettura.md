# 06 · Architettura del backend

## Visione d'insieme

```
 Browser                Next.js (porta 3000)              FastAPI (porta 8000)            PostgreSQL
┌────────┐   pagine    ┌──────────────────────┐  fetch   ┌───────────────────────┐  SQL  ┌──────────┐
│ utente │ ──────────▶ │ pagine 'use client'  │ ───────▶ │ rotte → servizi       │ ────▶ │ shift_   │
│        │ ◀────────── │ services/ → lib/api  │ ◀─────── │ (validazione, ore,    │ ◀──── │ planner  │
└────────┘             └──────────────────────┘   JSON   │  copertura)           │       └──────────┘
                         token JWT in localStorage        └───────────────────────┘
```

- **Next.js** si usa in modo semplice: ogni pagina è un componente client (`'use client'`) che chiama
  il backend con `fetch`. Nessuna logica nei componenti server, nessuna API route di Next.
- **FastAPI** contiene **tutte** le regole. Il frontend mostra, non decide.
- Backend e frontend sono **due repository separate**: `shift-planner-backend` (questa) e `shift-planner-frontend`.

## Backend

```
shift-planner-backend/
├── app/
│   ├── __init__.py
│   ├── main.py            # crea l'app FastAPI, CORS, gestori degli errori, include i router
│   ├── config.py          # legge il .env (DATABASE_URL, JWT_SECRET, …) in un unico punto
│   ├── database.py        # engine SQLAlchemy, SessionLocal, dipendenza get_db()
│   ├── modelli.py         # classi SQLAlchemy 2 (Mapped) che rispecchiano schema.sql
│   ├── schemi.py          # modelli Pydantic per richieste e risposte (…Crea, …Modifica, …Risposta)
│   ├── sicurezza.py       # hash password (pwdlib), creazione e lettura del JWT
│   ├── dipendenze.py      # utente_corrente(), solo_responsabile(), solo_dipendente()
│   ├── errori.py          # ErroreApp e funzioni di supporto (vedi 05-errori.md)
│   ├── rotte/
│   │   ├── autenticazione.py   # /login, /me, /me/turni
│   │   ├── dipendenti.py
│   │   ├── competenze.py
│   │   ├── indisponibilita.py  # /dipendenti/{id}/indisponibilita, /indisponibilita/{id}
│   │   ├── fabbisogno.py
│   │   ├── settimane.py        # include /pubblica
│   │   └── turni.py
│   └── servizi/           # FUNZIONI PURE: niente DB, niente FastAPI (vedi 04)
│       ├── problemi.py         # dataclass Problema
│       ├── tempo.py            # fuso orario, sovrapposizioni, limiti settimana, durata
│       ├── validazione.py
│       ├── riepilogo_ore.py
│       ├── copertura.py
│       ├── settimane.py        # lunedì, pubblicazione, "modificato dopo la pubblicazione"
│       ├── dipendenti.py       # matricola già usata, competenze inesistenti
│       ├── competenze.py       # nome duplicato, competenza in uso
│       └── fabbisogno.py       # fasce sovrapposte
├── tests/
│   ├── conftest.py        # fixture: database di test, client, token responsabile/dipendente
│   ├── test_tempo.py, test_validazione.py, test_copertura.py, test_riepilogo_ore.py, …   # funzioni pure
│   ├── test_rotte_*.py, test_me_turni.py, test_pubblicazione.py   # API con il database di test
│   └── test_autenticazione.py, test_permessi.py, test_errori.py, …
├── schema.sql             # crea le tabelle (fonte di verità)
├── seed.py                # dati di prova
├── requirements.txt
├── .env.example           # modello del .env, SENZA segreti veri (va su git)
└── .env                   # i tuoi valori (NON va su git)
```

### Responsabilità dei livelli

| Livello | Fa | Non fa |
|---|---|---|
| `rotte/` | riceve la richiesta, controlla i permessi (con `Depends`), carica dati, chiama i servizi, salva, risponde | calcoli e regole di business |
| `servizi/` | regole e calcoli su dati già caricati | query al DB, `ErroreApp`, `HTTPException` |
| `modelli.py` | descrive le tabelle | logica |
| `schemi.py` | valida forma e limiti dei dati in ingresso/uscita | accesso al DB |

### Librerie (requirements.txt)

`fastapi[standard]` (include `uvicorn` e il comando `fastapi dev`), `sqlalchemy>=2`, `psycopg[binary]`, `pydantic-settings`, `pyjwt`,
`pwdlib[argon2]`, `pytest`, `httpx` (per il `TestClient`). In `requirements.txt` le versioni sono fissate con `==`
(vedi [D18](09-decisioni.md#d18)). Nuove dipendenze vanno motivate in `09-decisioni.md`.

### Configurazione e CORS

- `config.py` ha una classe `Impostazioni` (pydantic-settings) con i campi di `.env.example`; i default sono quelli
  di `.env.example`, così l'app parte in locale anche senza `.env` (vedi [D17](09-decisioni.md#d17)).
- `main.py` aggiunge `CORSMiddleware` con `allow_origins=[impostazioni.frontend_url]`: il browser accetta le
  risposte del backend solo per le pagine servite dal frontend.

### Autenticazione in breve

1. `POST /login` → verifica la password con pwdlib → crea un JWT con `sub` = id utente, `ruolo` e scadenza 8 h.
2. Le rotte protette usano `Depends(utente_corrente)` (che usa `HTTPBearer`) per leggere il token e caricare l'utente.
3. `Depends(solo_responsabile)` aggiunge il controllo del ruolo → altrimenti `403 PERMESSO_NEGATO`.
4. Per `/me/turni` il dipendente è preso **dal token**, mai da un parametro della richiesta.

## Frontend

Repository separata `shift-planner-frontend`: struttura in [`docs/02-architettura.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/02-architettura.md).
