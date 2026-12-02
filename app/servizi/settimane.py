"""Regole sulle settimane (T14). Funzioni pure: niente DB e niente FastAPI.

- una settimana deve iniziare di lunedì (422 DATA_NON_LUNEDI nelle rotte);
- un turno è "modificato dopo la pubblicazione" se è stato salvato dopo l'ultima pubblicazione (D09).
"""

from datetime import date, datetime

from app.servizi.tempo import nome_giorno


def e_lunedi(giorno: date) -> bool:
    """True se `giorno` è un lunedì. `weekday()` di Python: 0 = lunedì ... 6 = domenica (come nel database)."""
    return giorno.weekday() == 0


def messaggio_data_non_lunedi(giorno: date) -> str:
    """Il messaggio di 422 DATA_NON_LUNEDI (docs/05), es. per il 09/12/2026:
    "La settimana deve iniziare di lunedì: il 09/12/2026 è un mercoledì."
    La domenica è femminile: "il 13/12/2026 è una domenica".
    """
    nome = nome_giorno(giorno.weekday())
    articolo = "una" if nome == "domenica" else "un"
    return f"La settimana deve iniziare di lunedì: il {giorno:%d/%m/%Y} è {articolo} {nome}."


def modificato_dopo_pubblicazione(stato: str, pubblicata_il: datetime | None, aggiornato_il: datetime) -> bool:
    """True se il turno è cambiato DOPO l'ultima pubblicazione della settimana (D09).

    Serve al dipendente per vedere "Modificato il …". Una settimana in bozza non è mai stata vista dai dipendenti,
    quindi lì è sempre False. Il confronto tra datetime con fuso confronta gli istanti (vale anche tra UTC e +01:00).
    """
    if stato != "pubblicata" or pubblicata_il is None:
        return False
    return aggiornato_il > pubblicata_il
