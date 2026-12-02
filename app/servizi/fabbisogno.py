"""Regole sul fabbisogno (US-06). Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI."""

from datetime import time

from app.modelli import Fabbisogno
from app.servizi.tempo import si_sovrappongono


def trova_sovrapposto(
    competenza_id: int,
    giorno_settimana: int,
    inizio: time,
    fine: time,
    esistenti: list[Fabbisogno],
    escludi_id: int | None = None,
) -> Fabbisogno | None:
    """Cerca tra le righe esistenti una che entra in conflitto con la nuova fascia.

    C'è conflitto se la riga ha la STESSA competenza, lo STESSO giorno e una fascia che si sovrappone.
    `escludi_id` serve nella modifica: la riga che sto modificando non è in conflitto con se stessa.
    Restituisce la prima riga in conflitto (per il messaggio di errore), oppure None se non ce ne sono.
    """
    for riga in esistenti:
        if riga.id == escludi_id:
            continue
        if riga.competenza_id != competenza_id or riga.giorno_settimana != giorno_settimana:
            continue
        if si_sovrappongono(inizio, fine, riga.inizio, riga.fine):
            return riga
    return None
