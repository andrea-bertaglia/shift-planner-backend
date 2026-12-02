"""Regole sul tempo. Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI.

Per ora contiene solo il controllo "fine dopo inizio" (T09); in T11 si aggiungeranno fuso orario,
sovrapposizioni, limiti della settimana e durata.
"""

from datetime import datetime, time


def fine_dopo_inizio(inizio: time | datetime, fine: time | datetime) -> bool:
    """True se la fascia è valida, cioè se `fine` viene strettamente DOPO `inizio`.

    Vale per gli orari ricorrenti (indisponibilità, fabbisogno: `time`) e per i turni (`datetime`).
    Esempi: 14:00 → 18:00 valida; 14:00 → 14:00 (durata zero) e 14:00 → 09:00 non valide.
    """
    return fine > inizio
