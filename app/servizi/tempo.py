"""Regole sul tempo. Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI.

Contiene il controllo "fine dopo inizio" (T09), la sovrapposizione di due fasce e il nome dei giorni (T10);
in T11 si aggiungeranno fuso orario, limiti della settimana e durata.
"""

from datetime import datetime, time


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
