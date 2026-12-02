# Shift Planner · Backend

API per la pianificazione settimanale dei turni di lavoro di un piccolo team (es. un negozio o un fast food con ~20 dipendenti).

Il **responsabile** costruisce i turni giorno per giorno; il backend controlla in automatico sovrapposizioni,
indisponibilità, competenze, monte ore e copertura del fabbisogno, distinguendo **errori bloccanti** e **avvisi**.
Il **dipendente** consulta i propri turni pubblicati. La pianificazione resta manuale: il software non genera i turni,
aiuta a costruirli correttamente.

**Stack:** Python · FastAPI · SQLAlchemy · PostgreSQL · JWT · pytest

**Frontend:** [shift-planner-frontend](https://github.com/il-tuo-username/shift-planner-frontend) (Next.js).

> Progetto finale del corso di coding.

## Requisiti

- Python 3.12+
- PostgreSQL 15+

## Avvio in locale

```bash
createdb shift_planner
createdb shift_planner_test            # per i test
psql -d shift_planner -f schema.sql
# se il tuo utente del sistema non è un ruolo PostgreSQL, indica host e utente:
# PGPASSWORD=postgres psql -h localhost -U postgres -d shift_planner -f schema.sql

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                   # poi modifica i valori
python seed.py                         # dati di prova
fastapi dev app/main.py                # http://localhost:8000/docs
```

### Test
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
