# 03 · Contratto delle API

> Contratto tra backend e frontend: ogni modifica va riportata anche nel frontend
> (repository `shift-planner-frontend`, servizi in `services/`).
> La documentazione interattiva di FastAPI è su `http://localhost:8000/docs`.

## Regole generali

- **Base URL:** `http://localhost:8000`. Rotte e campi JSON in italiano, `snake_case`.
- **Autenticazione:** header `Authorization: Bearer <token>` su tutte le rotte tranne `POST /login` e `GET /salute`.
  Token JWT con scadenza di 8 ore (`HTTPBearer` lato FastAPI).
- **Permessi:** 🔒R = solo responsabile · 🔒D = solo dipendente · 🔒 = qualunque utente autenticato.
- **Date e orari** (vedi [09-decisioni.md](09-decisioni.md#d07)):
  - nelle **richieste** gli orari dei turni si inviano **senza fuso**, in ora italiana: `"2026-12-07T09:00"`.
    Il backend li interpreta come `Europe/Rome`.
  - nelle **risposte** arrivano con il fuso: `"2026-12-07T09:00:00+01:00"`.
  - date: `"2026-12-07"` · orari ricorrenti: `"14:00"` · giorni della settimana: `0` = lunedì … `6` = domenica.
- **Errori:** sempre nel formato unico descritto in [05-errori.md](05-errori.md):
  ```json
  { "errore": { "codice": "DIPENDENTE_NON_TROVATO", "messaggio": "Il dipendente con id 99 non esiste.", "dettagli": {} } }
  ```
- **PATCH** = aggiornamento parziale: si inviano solo i campi da cambiare.

## Riepilogo rotte

| Metodo e rotta | Permesso | Scopo | Priorità |
|---|---|---|---|
| `GET /salute` | pubblico | Controllo che il backend sia acceso → `{"stato": "ok"}` | MVP |
| `POST /login` | pubblico | Login, restituisce il token | MVP |
| `GET /me` | 🔒 | Utente collegato | MVP |
| `GET /dipendenti` · `POST /dipendenti` | 🔒R | Elenco (filtro `?attivo=true`) e creazione | MVP |
| `GET /dipendenti/{id}` · `PATCH /dipendenti/{id}` | 🔒R | Dettaglio e modifica (anche disattivazione) | MVP |
| `GET /competenze` · `POST /competenze` | 🔒R | Elenco e creazione | MVP |
| `PATCH /competenze/{id}` · `DELETE /competenze/{id}` | 🔒R | Modifica, eliminazione se non usata | MVP |
| `GET /dipendenti/{id}/indisponibilita` · `POST …` | 🔒R | Indisponibilità di un dipendente | MVP |
| `PATCH /indisponibilita/{id}` · `DELETE /indisponibilita/{id}` | 🔒R | Modifica ed eliminazione | MVP |
| `GET /fabbisogno` · `POST /fabbisogno` | 🔒R | Elenco e creazione | MVP |
| `PATCH /fabbisogno/{id}` · `DELETE /fabbisogno/{id}` | 🔒R | Modifica ed eliminazione | MVP |
| `GET /settimane` · `POST /settimane` | 🔒R | Elenco e creazione | MVP |
| `GET /settimane/{data_inizio}` | 🔒R | Tutto per timeline e vista settimanale: turni, problemi, ore, copertura | MVP |
| `POST /turni` · `GET/PATCH/DELETE /turni/{id}` | 🔒R | CRUD turni | MVP |
| `POST /settimane/{data_inizio}/pubblica` | 🔒R | Pubblicazione | Alta |
| `GET /me/turni` | 🔒D | I miei turni pubblicati | Alta |
| `POST /settimane/{data_inizio}/duplica` | 🔒R | Copia turni su un'altra settimana | Estensione |
| `POST /settimane/{data_inizio}/valida` | 🔒R | Controlla un turno senza salvarlo | Estensione |

---

## Accesso

### `POST /login`
```json
// richiesta
{ "email": "responsabile@demo.it", "password": "demo1234" }

// 200
{
  "access_token": "eyJhbGciOi...",
  "token_type": "bearer",
  "utente": { "id": 1, "email": "responsabile@demo.it", "ruolo_accesso": "responsabile", "dipendente": null }
}
```
Errori: `401 CREDENZIALI_ERRATE` (stesso messaggio per email e password sbagliate).

### `GET /me`
Restituisce l'oggetto `utente` come sopra. Per un dipendente `dipendente` contiene
`{ "id": 1, "matricola": "D001", "nome": "Mario", "cognome": "Rossi" }`.

### `GET /me/turni` 🔒D · priorità alta
Parametro facoltativo `?da=2026-12-07` (default: lunedì della settimana corrente). Restituisce i turni
del dipendente collegato nelle **settimane pubblicate** a partire da quella data.
```json
[
  {
    "id": 12, "inizio": "2026-12-07T09:00:00+01:00", "fine": "2026-12-07T14:00:00+01:00",
    "competenza": { "id": 1, "nome": "Cassa" },
    "modificato_dopo_pubblicazione": true, "aggiornato_il": "2026-12-09T10:31:00+01:00"
  }
]
```

---

## Dipendenti

### Oggetto `Dipendente`
```json
{
  "id": 1, "matricola": "D001", "nome": "Mario", "cognome": "Rossi",
  "monte_ore": 40, "attivo": true,
  "competenze": [ { "id": 1, "nome": "Cassa" }, { "id": 3, "nome": "Sala" } ]
}
```

### `POST /dipendenti` → 201
```json
{ "matricola": "D021", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24, "competenze_ids": [2] }
```
Errori: `409 MATRICOLA_GIA_USATA`, `404 COMPETENZA_NON_TROVATA`, `422 DATI_NON_VALIDI`.

### `PATCH /dipendenti/{id}` → 200
Qualunque sottoinsieme di `matricola, nome, cognome, monte_ore, attivo, competenze_ids`.
`competenze_ids`, se presente, **sostituisce** l'intero elenco. Disattivare = `{ "attivo": false }`.

---

## Competenze

`Competenza` = `{ "id": 1, "nome": "Cassa" }`

- `POST /competenze` `{ "nome": "Cucina" }` → 201 · errore `409 COMPETENZA_GIA_ESISTENTE`
- `PATCH /competenze/{id}` `{ "nome": "Cucina calda" }` → 200
- `DELETE /competenze/{id}` → 204 · errore `409 COMPETENZA_IN_USO` con
  `dettagli: { "dipendenti": 4, "turni": 12, "fabbisogno": 2 }`

---

## Indisponibilità

`Indisponibilita` = `{ "id": 5, "dipendente_id": 1, "giorno_settimana": 1, "inizio": "14:00", "fine": "18:00" }`

- `GET /dipendenti/{id}/indisponibilita` → elenco ordinato per giorno e ora
- `POST /dipendenti/{id}/indisponibilita` `{ "giorno_settimana": 1, "inizio": "14:00", "fine": "18:00" }` → 201
- `PATCH /indisponibilita/{id}` · `DELETE /indisponibilita/{id}` → 200 / 204

Errori: `422 ORARIO_NON_VALIDO` (fine ≤ inizio), `422 DATI_NON_VALIDI` (giorno fuori 0–6).

---

## Fabbisogno

`Fabbisogno` = `{ "id": 3, "giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza": { "id": 2, "nome": "Cucina" }, "minimo": 2 }`

- `GET /fabbisogno` (filtro facoltativo `?giorno_settimana=0`)
- `POST /fabbisogno` `{ "giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza_id": 2, "minimo": 2 }` → 201
- `PATCH /fabbisogno/{id}` · `DELETE /fabbisogno/{id}`

Errori: `422 ORARIO_NON_VALIDO`, `409 FABBISOGNO_SOVRAPPOSTO` (stessa competenza, stesso giorno, fasce che si sovrappongono).

---

## Settimane

`Settimana` = `{ "id": 4, "data_inizio": "2026-12-07", "stato": "bozza", "pubblicata_il": null }`

- `GET /settimane` → elenco, più recenti prima
- `POST /settimane` `{ "data_inizio": "2026-12-07" }` → 201
  Errori: `422 DATA_NON_LUNEDI`, `409 SETTIMANA_GIA_ESISTENTE`.

### `GET /settimane/{data_inizio}` — la rotta principale della pianificazione
Errori: `404 SETTIMANA_NON_TROVATA` se non esiste (il frontend mostra "Crea settimana"); `422 DATA_NON_LUNEDI` se `data_inizio` non è un lunedì.
```json
{
  "settimana": { "id": 4, "data_inizio": "2026-12-07", "stato": "bozza", "pubblicata_il": null },
  "turni": [
    {
      "id": 12, "settimana_id": 4,
      "inizio": "2026-12-07T09:00:00+01:00", "fine": "2026-12-07T14:00:00+01:00",
      "dipendente": { "id": 1, "matricola": "D001", "nome": "Mario", "cognome": "Rossi" },
      "competenza": { "id": 1, "nome": "Cassa" },
      "aggiornato_il": "2026-12-05T18:02:00+01:00",
      "modificato_dopo_pubblicazione": false
    }
  ],
  "problemi": [
    {
      "codice": "MONTE_ORE_SUPERATO", "gravita": "avviso",
      "messaggio": "Mario Rossi (D001) ha 43 ore pianificate su 40 di contratto (+3).",
      "turno_id": null, "dipendente_id": 1, "dettagli": { "ore_pianificate": 43, "monte_ore": 40 }
    }
  ],
  "riepilogo_ore": [
    { "dipendente_id": 1, "matricola": "D001", "nome_completo": "Mario Rossi", "ore_pianificate": 43, "monte_ore": 40, "differenza": 3 }
  ],
  "copertura": [
    {
      "giorno_settimana": 0, "data": "2026-12-07", "inizio": "12:00", "fine": "12:30",
      "competenza": { "id": 2, "nome": "Cucina" }, "minimo": 2, "presenti": 1, "scoperta": true
    }
  ]
}
```
`copertura` contiene una riga per ogni slot di 30 minuti coperto da un fabbisogno (vedi [04](04-motore-validazione.md)).

### `POST /settimane/{data_inizio}/pubblica` · priorità alta
```json
// richiesta
{ "conferma_avvisi": false }
```
- se esistono problemi **bloccanti** → `409 SETTIMANA_CON_ERRORI` (con `dettagli.problemi`)
- se esistono **avvisi** e `conferma_avvisi` è `false` → `409 AVVISI_DA_CONFERMARE` (con `dettagli.problemi`);
  il frontend chiede conferma e rimanda con `true`
- altrimenti → 200 con la `Settimana` aggiornata (`stato: "pubblicata"`, `pubblicata_il` valorizzato).
  Ripubblicare una settimana già pubblicata aggiorna `pubblicata_il`.

---

## Turni

### `POST /turni` → 201
```json
{
  "settimana_id": 4,
  "dipendente_id": 1,            // facoltativo: null = da assegnare
  "competenza_id": 1,
  "inizio": "2026-12-07T09:00",  // ora italiana, senza fuso
  "fine": "2026-12-07T14:00"
}
```
Risposta 201/200: il turno salvato **più** gli avvisi che lo riguardano:
```json
{
  "turno": { "id": 12, "...": "come in GET /settimane" },
  "avvisi": [
    { "codice": "DIPENDENTE_INDISPONIBILE", "gravita": "avviso",
      "messaggio": "Mario Rossi (D001) non è disponibile il lunedì dalle 08:00 alle 10:00.",
      "turno_id": 12, "dipendente_id": 1, "dettagli": {} }
  ]
}
```
Se ci sono problemi **bloccanti** il turno non viene salvato →
`409 TURNO_NON_VALIDO` con `dettagli.problemi` = elenco dei problemi bloccanti.

Altri errori: `404 SETTIMANA_NON_TROVATA`, `404 DIPENDENTE_NON_TROVATO`, `404 COMPETENZA_NON_TROVATA`,
`422 TURNO_FUORI_SETTIMANA` (l'inizio non cade tra il lunedì e la domenica di quella settimana).

### `GET /turni/{id}` · `PATCH /turni/{id}` · `DELETE /turni/{id}`
- `GET` → 200 con il solo turno (stessa forma di `turni` in `GET /settimane`), **senza** avvisi:
  i problemi aggiornati si leggono da `GET /settimane/{data_inizio}`.
- `avvisi` in `POST`/`PATCH` = gli avvisi del turno stesso più `MONTE_ORE_SUPERATO` del suo dipendente;
  `COPERTURA_INSUFFICIENTE` non è incluso (riguarda una fascia, non il turno): si legge da `GET /settimane/{data_inizio}`.
- `PATCH` accetta `dipendente_id, competenza_id, inizio, fine` (stesse regole e stessa risposta di `POST`).
  Il turno modificato **non** viene confrontato con sé stesso. Per togliere l'assegnazione: `{ "dipendente_id": null }`.
- Ogni salvataggio aggiorna `aggiornato_da` e `aggiornato_il`.
- `DELETE` → 204.

---

## Estensioni

- `POST /settimane/{data_inizio}/duplica` `{ "data_destinazione": "2026-12-14" }` → crea la settimana di
  destinazione (se manca) e copia i turni spostati di N settimane; i turni che produrrebbero problemi
  bloccanti vengono saltati e restituiti in un elenco.
- `POST /settimane/{data_inizio}/valida` con lo stesso corpo di `POST /turni` → restituisce
  `{ "problemi": [...] }` senza salvare (serve per la validazione in tempo reale nel form).
