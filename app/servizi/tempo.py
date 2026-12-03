"""Regole sul tempo. Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI.

Contiene il controllo "fine dopo inizio" (T09), la sovrapposizione di due fasce e il nome dei giorni (T10),
il fuso orario italiano, i limiti della settimana e la durata reale dei turni (T11).
"""

from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

# Il fuso di tutto ciò che l'utente vede (docs/04, "Regole sul tempo"): +01:00 d'inverno, +02:00 d'estate.
ROMA = ZoneInfo("Europe/Rome")


def fine_dopo_inizio(inizio: time | datetime, fine: time | datetime) -> bool:
    """True se la fascia è valida, cioè se `fine` viene strettamente DOPO `inizio`.

    Vale per gli orari ricorrenti (indisponibilità, fabbisogno: `time`) e per i turni (`datetime`).
    Esempi: 14:00 → 18:00 valida; 14:00 → 14:00 (durata zero) e 14:00 → 09:00 non valide.
    """
    return fine > inizio


def si_sovrappongono(
    inizio_a: time | datetime, fine_a: time | datetime, inizio_b: time | datetime, fine_b: time | datetime
) -> bool:
    """True se le fasce [inizio_a, fine_a) e [inizio_b, fine_b) hanno almeno un istante in comune.

    Le fasce sono "semiaperte": l'inizio è compreso, la fine no (docs/04). Per questo due fasce che si
    TOCCANO soltanto non si sovrappongono: 12:00–15:00 e 15:00–18:00 → False (alle 15:00 la prima è già finita).
    Esempi: 12:00–15:00 e 14:00–16:00 → True; 12:00–15:00 e 13:00–14:00 (contenuta) → True.

    Vale per gli orari ricorrenti (fabbisogno: `time`) e servirà per i turni (`datetime`).
    """
    return inizio_a < fine_b and inizio_b < fine_a


# Nomi dei giorni nell'ordine del database: indice 0 = lunedì ... 6 = domenica.
GIORNI_SETTIMANA = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def nome_giorno(giorno_settimana: int) -> str:
    """Il nome italiano del giorno, per i messaggi: 0 → "lunedì", 6 → "domenica"."""
    return GIORNI_SETTIMANA[giorno_settimana]


def giorno_con_articolo(giorno_settimana: int) -> str:
    """Il giorno con l'articolo giusto, per i messaggi: 0 → "il lunedì", 5 → "il sabato", 6 → "la domenica".

    Domenica è femminile ("la domenica"), tutti gli altri giorni sono maschili ("il lunedì").
    """
    articolo = "la" if giorno_settimana == 6 else "il"
    return f"{articolo} {nome_giorno(giorno_settimana)}"


# --- Fuso, settimana e durata (T11) --------------------------------------------------------------------


def in_ora_italiana(momento: datetime) -> datetime:
    """Restituisce lo stesso istante espresso in ora italiana (fuso `Europe/Rome`).

    - Datetime SENZA fuso ("naive"): è l'ora italiana inviata dal frontend (D07), es. "2026-12-07T09:00"
      → 2026-12-07 09:00+01:00.
    - Datetime CON fuso ("aware"): si converte, es. 08:00 UTC del 07/12 → 09:00+01:00.

    Cambio ora (solo per i datetime senza fuso, scelta semplice):
    - ora che NON esiste (28/03/2027, le lancette saltano dalle 02:00 alle 03:00): 02:30 diventa 03:30+02:00;
    - ora che esiste DUE volte (25/10/2026, dalle 03:00 si torna alle 02:00): 02:30 è la PRIMA volta, cioè
      ancora ora legale (+02:00). È il default di Python, `fold=0`; `fold=1` indicherebbe la seconda volta.
    """
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=ROMA)  # fold=0: in caso di ora doppia, la prima
    # Il passaggio da UTC "normalizza" le ore inesistenti: 02:30+01:00 è 01:30 UTC, cioè 03:30+02:00.
    return momento.astimezone(timezone.utc).astimezone(ROMA)


def in_utc(momento: datetime) -> datetime:
    """Lo stesso istante in UTC. I datetime senza fuso sono intesi in ora italiana (come in `in_ora_italiana`).

    Si usa per confrontare istanti (sovrapposizioni, copertura): vedi il commento in cima a validazione.py.
    """
    return in_ora_italiana(momento).astimezone(timezone.utc)


def lunedi_della_settimana(giorno: date) -> date:
    """Il lunedì della settimana che contiene `giorno`: mercoledì 09/12/2026 → 07/12/2026; un lunedì → sé stesso.

    "Oggi" arriva come parametro invece di essere letto qui dentro: così la funzione resta pura e si prova
    con qualunque data.
    """
    return giorno - timedelta(days=giorno.weekday())  # weekday(): 0 = lunedì ... 6 = domenica


def limiti_settimana(data_inizio: date) -> tuple[datetime, datetime]:
    """Inizio e fine della settimana che parte da `data_inizio`, in ora italiana: [lunedì 00:00, lunedì dopo 00:00).

    Esempio: 07/12/2026 → (2026-12-07 00:00+01:00, 2026-12-14 00:00+01:00). Fine esclusa (semiaperto).
    Nella settimana del cambio ora la settimana dura 167 o 169 ore reali, non 168.

    Solleva `ValueError` se `data_inizio` non è un lunedì: è un errore di chi chiama la funzione, perché le rotte
    (T14) devono già aver risposto 422 DATA_NON_LUNEDI. Meglio fermarsi che calcolare in silenzio una settimana
    sbagliata (es. da mercoledì a mercoledì).
    """
    if data_inizio.weekday() != 0:
        raise ValueError(f"La settimana deve iniziare di lunedì, non il {data_inizio.isoformat()}.")
    inizio = datetime.combine(data_inizio, time(0, 0), tzinfo=ROMA)
    fine = datetime.combine(data_inizio + timedelta(days=7), time(0, 0), tzinfo=ROMA)
    return inizio, fine


def appartiene_alla_settimana(inizio_turno: datetime, data_inizio: date) -> bool:
    """True se il turno INIZIA nella settimana del lunedì `data_inizio` (docs/04, regola 4).

    Esempio: il turno domenica 13/12/2026 22:00 → lunedì 14/12 02:00 appartiene alla settimana del 07/12
    (tutte e 4 le ore contano lì), anche se finisce nella settimana del 14/12.
    """
    inizio_settimana, fine_settimana = limiti_settimana(data_inizio)
    return inizio_settimana <= in_ora_italiana(inizio_turno) < fine_settimana


def durata_ore(inizio: datetime, fine: datetime) -> Decimal:
    """Durata reale in ore, minuti come frazione: 09:00–13:30 → Decimal("4.50"). Nessuna pausa sottratta (D11).

    ATTENZIONE: se i due datetime hanno lo STESSO fuso (es. entrambi `ROMA`), Python li sottrae come ore
    "da orologio" e ignora il cambio ora: 28/03/2027 00:00–06:00 darebbe 6 ore. Per questo si convertono
    prima in UTC: così la sottrazione dà la durata reale (5 ore; il 25/10/2026 invece 7 ore).

    Arrotondamento a 2 decimali: 20 minuti sono 0,333… ore e diventano 0.33. Con turni a mezz'ore o
    quarti d'ora (0.5, 0.25, 0.75) il valore è esatto.
    """
    secondi = (fine.astimezone(timezone.utc) - inizio.astimezone(timezone.utc)).total_seconds()
    ore = Decimal(int(secondi)) / Decimal(3600)
    return ore.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fascia_del_giorno(giorno: date, inizio: time, fine: time) -> tuple[datetime, datetime]:
    """Fascia ricorrente (indisponibilità, fabbisogno) → intervallo concreto in una data (docs/04, regola 6).

    Esempio: indisponibilità del martedì 14:00–18:00, per martedì 08/12/2026
    → (2026-12-08 14:00+01:00, 2026-12-08 18:00+01:00), da confrontare con i turni tramite `si_sovrappongono`.
    """
    return datetime.combine(giorno, inizio, tzinfo=ROMA), datetime.combine(giorno, fine, tzinfo=ROMA)
