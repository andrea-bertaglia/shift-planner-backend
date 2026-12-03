# 05 · Gestione degli errori ("errori parlanti")

## Formato unico

**Ogni** risposta di errore del backend ha questa forma, qualunque sia la causa:

```json
{
  "errore": {
    "codice": "MATRICOLA_GIA_USATA",
    "messaggio": "La matricola D001 è già assegnata a Mario Rossi.",
    "dettagli": { "matricola": "D001", "dipendente_id": 1 }
  }
}
```

| Campo | Per chi | Regola |
|---|---|---|
| `codice` | il **codice** (frontend, test) | MAIUSCOLO_CON_UNDERSCORE, stabile: non cambia mai una volta scelto. I test controllano il codice, non il messaggio. |
| `messaggio` | l'**utente** | Italiano, frase completa, con nomi e orari veri. Mai dettagli tecnici (stack trace, SQL). |
| `dettagli` | il **frontend** | Dati strutturati facoltativi (es. elenco `problemi`, campi non validi). Può essere `{}`. |

## Codici HTTP: quale usare

| HTTP | Quando | Esempio |
|---|---|---|
| **401** | Non sei autenticato (token assente, scaduto, non valido) o credenziali errate | `NON_AUTENTICATO`, `CREDENZIALI_ERRATE` |
| **403** | Sei autenticato ma non hai il permesso | `PERMESSO_NEGATO` |
| **404** | La risorsa non esiste | `DIPENDENTE_NON_TROVATO` |
| **409** | Conflitto con lo stato dei dati / regola di business | `TURNO_NON_VALIDO`, `MATRICOLA_GIA_USATA` |
| **422** | I dati inviati sono malformati o fuori dai limiti | `DATI_NON_VALIDI`, `DATA_NON_LUNEDI` |
| **500** | Bug nel server | `ERRORE_INTERNO` |

> **Perché 409 e non 422 per le regole di business?** FastAPI usa già 422 per i dati
> malformati (es. una stringa al posto di un numero). Usando **409** per le regole di business i due casi
> restano distinguibili: 422 = "hai mandato dati sbagliati", 409 = "i dati sono giusti ma violano una regola".

## Catalogo dei codici

| Codice | HTTP | Messaggio tipo |
|---|---|---|
| `NON_AUTENTICATO` | 401 | "Devi effettuare l'accesso." |
| `TOKEN_SCADUTO` | 401 | "La sessione è scaduta: effettua di nuovo l'accesso." |
| `CREDENZIALI_ERRATE` | 401 | "Email o password non corretti." |
| `PERMESSO_NEGATO` | 403 | "Non hai i permessi per questa operazione." |
| `RISORSA_NON_TROVATA` | 404 | "La pagina richiesta non esiste." (rotta inesistente) |
| `DIPENDENTE_NON_TROVATO` | 404 | "Il dipendente con id 99 non esiste." |
| `COMPETENZA_NON_TROVATA` | 404 | "La competenza con id 7 non esiste." |
| `INDISPONIBILITA_NON_TROVATA` | 404 | "L'indisponibilità con id 3 non esiste." |
| `FABBISOGNO_NON_TROVATO` | 404 | "La riga di fabbisogno con id 3 non esiste." |
| `SETTIMANA_NON_TROVATA` | 404 | "La settimana del 07/12/2026 non è ancora stata creata." |
| `TURNO_NON_TROVATO` | 404 | "Il turno con id 42 non esiste." |
| `DATI_NON_VALIDI` | 422 | "Alcuni dati non sono validi: il monte ore deve essere maggiore o uguale a 0." |
| `ORARIO_NON_VALIDO` | 422 | "L'orario di fine (09:00) deve essere successivo all'inizio (14:00)." |
| `DATA_NON_LUNEDI` | 422 | "La settimana deve iniziare di lunedì: il 09/12/2026 è un mercoledì." |
| `TURNO_FUORI_SETTIMANA` | 422 | "Il turno inizia il 15/12/2026, fuori dalla settimana dal 07/12 al 13/12." |
| `MATRICOLA_GIA_USATA` | 409 | "La matricola D001 è già assegnata a Mario Rossi." |
| `COMPETENZA_GIA_ESISTENTE` | 409 | "Esiste già una competenza chiamata «Cassa»." |
| `COMPETENZA_IN_USO` | 409 | "La competenza «Cassa» è usata da 4 dipendenti e 12 turni: non può essere eliminata." |
| `FABBISOGNO_SOVRAPPOSTO` | 409 | "Esiste già un fabbisogno per Cucina il lunedì dalle 12:00 alle 15:00." |
| `SETTIMANA_GIA_ESISTENTE` | 409 | "La settimana del 07/12/2026 esiste già." |
| `TURNO_NON_VALIDO` | 409 | "Il turno non può essere salvato: Mario Rossi (D001) ha già un turno lunedì 07/12 dalle 09:00 alle 14:00." (`dettagli.problemi` = elenco bloccanti) |
| `SETTIMANA_CON_ERRORI` | 409 | "La settimana contiene 2 problemi bloccanti: correggili prima di pubblicare." |
| `AVVISI_DA_CONFERMARE` | 409 | "La settimana contiene 3 avvisi. Confermi la pubblicazione?" |
| `METODO_NON_CONSENTITO` | 405 | "Questa operazione non è disponibile per l'indirizzo richiesto." (metodo HTTP sbagliato) |
| `ERRORE_HTTP` | altro | "La richiesta non può essere completata." (altri errori HTTP di FastAPI, rari) |
| `ERRORE_INTERNO` | 500 | "Si è verificato un errore imprevisto. Riprova; se il problema continua contatta l'assistenza." |

I codici dei **problemi** del motore di validazione (`TURNO_SOVRAPPOSTO`, `MONTE_ORE_SUPERATO`…) sono
in [04-motore-validazione.md](04-motore-validazione.md); compaiono dentro `dettagli.problemi`.

## Implementazione nel backend

```python
# app/errori.py
class ErroreApp(Exception):
    """Errore previsto dall'applicazione: diventa una risposta JSON nel formato unico."""
    def __init__(self, status: int, codice: str, messaggio: str, dettagli: dict | None = None):
        self.status = status
        self.codice = codice
        self.messaggio = messaggio
        self.dettagli = dettagli or {}
```

In `main.py` si registrano **quattro** gestori (`@app.exception_handler`):

1. `ErroreApp` → risposta con `status` e il formato unico.
2. `RequestValidationError` (errori di Pydantic) → `422 DATI_NON_VALIDI`, con `dettagli.campi` =
   `[{ "campo": "monte_ore", "messaggio": "deve essere maggiore o uguale a 0" }]` e un `messaggio` in italiano.
   In `campo` c'è il nome tecnico (per il frontend), nel `messaggio` quello leggibile ("il monte ore", da `NOMI_CAMPI`).
3. `StarletteHTTPException` (es. 404 di rotta inesistente, 401/403 di `HTTPBearer`) → tradurre nel
   formato unico (`RISORSA_NON_TROVATA`, `NON_AUTENTICATO`, …).
4. `Exception` generica → `500 ERRORE_INTERNO`, e **scrivere l'errore completo nel log** del server
   (l'utente vede il messaggio generico, lo stack trace resta nel log del server).

Nelle rotte si usa sempre `raise ErroreApp(...)`, mai `HTTPException` direttamente.

Funzioni di supporto per i casi ricorrenti, es.
```python
def non_trovato(entita: str, id: int) -> ErroreApp: ...
# raise non_trovato("dipendente", 99)  →  404 DIPENDENTE_NON_TROVATO "Il dipendente con id 99 non esiste."
```

## Gestione nel frontend

Descritta nella repository frontend, [`docs/02-architettura.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/02-architettura.md#gestione-degli-errori).
