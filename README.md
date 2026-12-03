# Shift Planner · Backend

API per la pianificazione settimanale dei turni di lavoro di un piccolo team (es. un negozio o un fast food con ~20 dipendenti).

Il **responsabile** costruisce i turni giorno per giorno; il backend controlla in automatico sovrapposizioni,
indisponibilità, competenze, monte ore e copertura del fabbisogno, distinguendo **errori bloccanti** e **avvisi**.
Il **dipendente** consulta i propri turni pubblicati. La pianificazione resta manuale: il software non genera i turni,
aiuta a costruirli correttamente.

**Stack:** Python · FastAPI · SQLAlchemy · PostgreSQL · JWT · pytest

**Frontend:** [shift-planner-frontend](https://github.com/andrea-bertaglia/shift-planner-frontend) (Next.js).

> Progetto finale del corso di coding.

## Requisiti

- Python 3.12 (la versione con cui il progetto è provato)
- PostgreSQL 15 o successivo, avviato, con i comandi `psql` e `createdb` disponibili nel terminale

## Avvio in locale

I comandi sono per macOS e Linux e si eseguono nell'ordine, dalla cartella della repository.

### 1. Scaricare il progetto

```bash
git clone https://github.com/andrea-bertaglia/shift-planner-backend.git
cd shift-planner-backend
```

### 2. Utente PostgreSQL

Il progetto si collega al database con l'utente `postgres` e la password `postgres`. Controlla se esiste già:

```bash
psql -h localhost -U postgres -d postgres -c "SELECT 1"
```

- **Il comando funziona:** l'utente c'è già, vai al passo 3. Se la tua password non è `postgres`, al passo 5 scrivila nel `.env`.
- **Errore `role "postgres" does not exist`** (o «il ruolo "postgres" non esiste»): è normale su un Mac con PostgreSQL
  installato da Homebrew. Crea l'utente:

```bash
psql -d postgres -c "CREATE ROLE postgres WITH LOGIN CREATEDB PASSWORD 'postgres'"
```

### 3. Database

Uno per l'applicazione e uno per i test. Se viene chiesta una password, è quella dell'utente `postgres`.

```bash
createdb -h localhost -U postgres shift_planner
createdb -h localhost -U postgres shift_planner_test
psql -h localhost -U postgres -d shift_planner -f schema.sql
```

`schema.sql` crea le tabelle. Se esistono già le **elimina con tutti i dati** e le ricrea.
La prima volta `psql` avvisa che le tabelle «non esistono»: è normale.
Le tabelle del database di test le crea `pytest` da solo.

### 4. Ambiente Python

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Su Windows: `py -3.12 -m venv .venv` e poi `.venv\Scripts\activate`.

### 5. Configurazione

```bash
cp .env.example .env
```

In locale i valori vanno bene così. Cambia `DATABASE_URL` e `DATABASE_URL_TEST` solo se la password di `postgres` è diversa:
`postgresql+psycopg://postgres:LA_TUA_PASSWORD@localhost:5432/...`. Fuori dal tuo computer va cambiato anche `JWT_SECRET`.

### 6. Dati di prova e avvio

```bash
python seed.py
fastapi dev app/main.py
```

**Attenzione:** `seed.py` cancella tutti i dati presenti nel database e inserisce quelli di prova.

I turni di prova sono nella settimana in cui lanci `seed.py`. Se provi il progetto in una settimana successiva, rilancialo:
altrimenti la settimana in corso è vuota e il dipendente non vede turni.

L'API risponde su `http://localhost:8000`; la documentazione interattiva è su `http://localhost:8000/docs`.

### Test

Con il `.venv` attivo (i test usano solo il database `shift_planner_test`):

```bash
pytest
```

## Account di prova (solo dati fittizi)

| Ruolo | Email | Password |
|---|---|---|
| Responsabile | responsabile@demo.it | demo1234 |
| Dipendente (D001 Mario Rossi) | mario.rossi@demo.it | demo1234 |

## Documentazione

| | |
|---|---|
| [Specifiche](docs/01-specifiche.md) | [Database](docs/02-database.md) |
| [API](docs/03-api.md) | [Motore di validazione](docs/04-motore-validazione.md) |
| [Errori](docs/05-errori.md) | [Architettura](docs/06-architettura.md) |
| [Roadmap](docs/07-roadmap.md) | [Convenzioni](docs/08-convenzioni.md) |
| [Decisioni](docs/09-decisioni.md) | |

## Come è stato sviluppato

Il progetto è stato progettato e realizzato con un workflow assistito dall'AI (Claude Code). Specifiche, modello dei dati, contratto delle API e piano di lavoro (cartella docs/) sono stati definiti prima di scrivere codice. Ogni task della roadmap è stato sviluppato su un branch dedicato, verificato con test e prove manuali e integrato tramite pull request dopo la mia revisione.
