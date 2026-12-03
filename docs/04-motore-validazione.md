# 04 · Motore di validazione

## Principio: funzioni pure

Le regole stanno in `app/servizi/` e sono **funzioni Python pure**:
ricevono dati (liste di oggetti semplici), restituiscono una lista di `Problema`.
**Non** leggono il database, **non** conoscono FastAPI, **non** lanciano eccezioni HTTP.

```
rotta (turni.py)
  1. carica dal DB i dati che servono (turni della settimana ± 1 giorno, dipendente, indisponibilità, fabbisogno)
  2. chiama  servizi.validazione.controlla_turno(...)   →  list[Problema]
  3. se ci sono bloccanti → raise ErroreApp(409, "TURNO_NON_VALIDO", ...)
  4. altrimenti salva e restituisce turno + avvisi
```

Motivazione: si testano con `pytest` **senza database**, in pochi millisecondi, e
React non deve duplicare nessuna regola: mostra solo i problemi che arrivano dal backend.

## La struttura `Problema`

```python
# app/servizi/problemi.py
from dataclasses import dataclass, field
from typing import Literal

@dataclass
class Problema:
    codice: str                                  # es. "TURNO_SOVRAPPOSTO"
    gravita: Literal["bloccante", "avviso"]
    messaggio: str                               # frase in italiano, completa, leggibile dall'utente
    turno_id: int | None = None
    dipendente_id: int | None = None
    dettagli: dict = field(default_factory=dict) # dati utili al frontend (orari, numeri…)
```

## Le regole

### Bloccanti (il turno non si salva)

| Codice | Quando | Esempio di messaggio |
|---|---|---|
| `ORARIO_NON_VALIDO` | `fine <= inizio` | "L'orario di fine (09:00) deve essere successivo all'inizio (14:00)." |
| `DURATA_ECCESSIVA` | durata > 8 ore | "Il turno di lunedì 07/12 dalle 09:00 alle 18:00 dura 9 ore: il massimo consentito è 8." |
| `TURNO_SOVRAPPOSTO` | lo stesso dipendente ha già un turno che si sovrappone | "Mario Rossi (D001) ha già un turno lunedì 07/12 dalle 09:00 alle 14:00." |
| `DIPENDENTE_INATTIVO` | il dipendente assegnato ha `attivo = false` | "Luca Verdi (D007) non è più attivo e non può ricevere turni." |
| `COMPETENZA_NON_POSSEDUTA` | il dipendente non ha la competenza del turno | "Mario Rossi (D001) non ha la competenza Cucina." |

### Avvisi (il turno si salva, ma il responsabile viene informato)

| Codice | Quando | Esempio di messaggio |
|---|---|---|
| `DIPENDENTE_INDISPONIBILE` | il turno si sovrappone a una sua indisponibilità | "Mario Rossi (D001) non è disponibile il martedì dalle 14:00 alle 18:00." |
| `MONTE_ORE_SUPERATO` | ore pianificate nella settimana > monte ore | "Mario Rossi (D001) ha 43 ore pianificate su 40 di contratto (+3)." |
| `COPERTURA_INSUFFICIENTE` | in uno slot ci sono meno persone del minimo | "Lunedì 07/12 dalle 12:00 alle 13:30 in Cucina c'è 1 persona su 2 richieste." |
| `TURNO_NON_ASSEGNATO` | `dipendente_id` è null | "Turno di Cassa lunedì 07/12 09:00–14:00 ancora da assegnare." |
| `RIPOSO_INSUFFICIENTE` *(estensione)* | meno di 11 ore tra due turni dello stesso dipendente | "Mario Rossi (D001) ha solo 8 ore di riposo tra domenica e lunedì." |

> I messaggi contengono sempre **chi**, **quando** e **cosa**: è questo che li rende "parlanti".
> Per la copertura, slot consecutivi con lo stesso problema vengono **uniti** in un solo messaggio
> (12:00–13:30 invece di tre messaggi da mezz'ora).

## Regole sul tempo

1. **Fuso orario:** tutto ciò che l'utente vede è in `Europe/Rome`. Nel codice usare
   `zoneinfo.ZoneInfo("Europe/Rome")`; mai `datetime.now()` senza fuso.
2. **Intervalli semiaperti `[inizio, fine)`:** due intervalli si sovrappongono se
   `a.inizio < b.fine and b.inizio < a.fine`. Quindi 09:00–14:00 e 14:00–18:00 **non** si sovrappongono.
3. **Durata reale:** si convertono `inizio` e `fine` in UTC e **poi** si sottraggono (lo fa `durata_ore`).
   Attenzione: se i due datetime hanno lo stesso fuso (es. entrambi `Europe/Rome`), Python sottrae l'ora
   "da orologio" e ignora il cambio ora. Così un turno 00:00–06:00 nella notte del cambio ora dura
   correttamente 5 ore (marzo) o 7 ore (ottobre), non 6. Nessuna pausa sottratta.
4. **Settimana:** dal lunedì 00:00 al lunedì successivo 00:00 (escluso), ora italiana.
   Un turno appartiene alla settimana in cui **inizia**.
5. **Turni oltre la mezzanotte:** (es. domenica 22:00 → lunedì 02:00)
   - **monte ore:** tutte le ore contano per la settimana di inizio;
   - **sovrapposizioni:** quando si controlla un turno, caricare anche i turni del dipendente fino a
     8 ore prima e dopo, anche se di un'altra settimana;
   - **indisponibilità e copertura:** il turno viene "tagliato" sui giorni che tocca.
6. **Indisponibilità ricorrente → intervallo concreto:** per il giorno `d` della settimana e una regola
   `(giorno_settimana, inizio, fine)` si costruisce `datetime.combine(d, inizio, tzinfo=Roma)` ecc.
   Senza regole il dipendente è sempre disponibile.

## Copertura (algoritmo)

1. Per ogni riga di `fabbisogno` e per ogni giorno della settimana corrispondente, dividere la fascia
   in **slot da 30 minuti** (12:00–15:00 → 6 slot).
2. Per ogni slot contare i turni **assegnati** (`dipendente_id` non null) con quella competenza che
   **coprono tutto lo slot** (`turno.inizio <= slot.inizio and turno.fine >= slot.fine`).
3. Se `presenti < minimo` → slot scoperto.
4. Unire gli slot scoperti consecutivi (stesso giorno e competenza) in un unico problema
   `COPERTURA_INSUFFICIENTE`. Si uniscono solo se hanno anche gli stessi `minimo` e `presenti`: con presenti
   diversi (12:00–13:00 0 su 2, 13:00–15:00 1 su 2) restano due avvisi, così ogni messaggio dice un numero vero.

I turni non assegnati non contano per la copertura (generano già il loro avviso).
I confronti si fanno in UTC. Una fascia non multipla di 30 minuti (12:00–12:45) ha l'ultimo slot più corto.

## Riepilogo ore

Contano le ore reali (`durata_ore`) dei turni **assegnati** che iniziano nella settimana. Nel riepilogo compaiono
tutti i dipendenti **attivi** (anche con 0 ore) più gli inattivi che hanno comunque turni nella settimana, in ordine
di matricola. `MONTE_ORE_SUPERATO` scatta solo se `ore_pianificate > monte_ore` (raggiunto esattamente = ok).

## Funzioni previste

```python
# servizi/tempo.py
ROMA = ZoneInfo("Europe/Rome")
def si_sovrappongono(inizio_a, fine_a, inizio_b, fine_b) -> bool
def limiti_settimana(data_inizio: date) -> tuple[datetime, datetime]      # lunedì 00:00 → lunedì dopo 00:00
def durata_ore(inizio: datetime, fine: datetime) -> Decimal

# servizi/validazione.py
def controlla_turno(turno, dipendente, altri_turni_dipendente, indisponibilita) -> list[Problema]
def controlla_settimana(turni, dipendenti, indisponibilita, fabbisogno, data_inizio) -> list[Problema]

# servizi/riepilogo_ore.py
def calcola_riepilogo_ore(turni, dipendenti, data_inizio) -> list[RigaOre]   # data_inizio: quali turni sono della settimana
def problemi_monte_ore(riepilogo: list[RigaOre]) -> list[Problema]

# servizi/copertura.py
def calcola_copertura(turni, fabbisogno, data_inizio) -> list[SlotCopertura]
def problemi_copertura(slot: list[SlotCopertura]) -> list[Problema]
```

`controlla_turno` lavora sul **singolo** turno (usato da `POST`/`PATCH /turni`, controlla bloccanti + indisponibilità
+ non assegnato); `controlla_settimana` riusa `controlla_turno` su tutti i turni e aggiunge monte ore e copertura
(usato da `GET /settimane/{data}` e dalla pubblicazione). Dopo il salvataggio di un turno gli avvisi che
lo riguardano si ottengono rieseguendo `controlla_settimana` e tenendo quelli con il suo `turno_id` più
`MONTE_ORE_SUPERATO` del suo dipendente. `COPERTURA_INSUFFICIENTE` riguarda una fascia, non un turno: si legge
solo da `GET /settimane/{data}`.

`controlla_settimana` restituisce solo la lista dei problemi, in quest'ordine: problemi dei singoli turni (per inizio
del turno), poi `MONTE_ORE_SUPERATO` (per matricola), poi `COPERTURA_INSUFFICIENTE` (per giorno, competenza, orario).
Controlla solo i turni che iniziano nella settimana; quelli a cavallo passati in ingresso servono per sovrapposizioni
e copertura. Per mostrare riepilogo e copertura la rotta chiama anche `calcola_riepilogo_ore` e `calcola_copertura`.

## Test obbligatori (`tests/test_validazione.py`, `test_copertura.py`, `test_tempo.py`, `test_riepilogo_ore.py`)

- [x] turni adiacenti (09–14 e 14–18) **non** sovrapposti
- [x] turni sovrapposti → `TURNO_SOVRAPPOSTO`
- [x] modificare un turno non lo fa entrare in conflitto con sé stesso
- [x] fine ≤ inizio → `ORARIO_NON_VALIDO`; 9 ore → `DURATA_ECCESSIVA`; 8 ore esatte → ok
- [x] dipendente inattivo, competenza non posseduta
- [x] turno a cavallo della mezzanotte (domenica → lunedì): ore alla settimana di inizio, conflitto rilevato con il turno del lunedì
- [x] cambio ora (ultima domenica di marzo e di ottobre): durata corretta
- [x] indisponibilità parzialmente sovrapposta → avviso; adiacente → nessun avviso
- [x] monte ore esattamente raggiunto → nessun avviso; superato → avviso
- [x] copertura: turno che copre metà slot non conta; turno non assegnato non conta; slot consecutivi uniti
- [x] turno non assegnato → avviso
- [x] autorizzazioni (in `test_permessi.py`): senza token 401, dipendente su rotta responsabile 403
