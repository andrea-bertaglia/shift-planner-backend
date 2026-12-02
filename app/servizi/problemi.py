"""La struttura `Problema` (docs/04) e i piccoli aiuti per scrivere i messaggi sempre nello stesso modo.

Un `Problema` è il risultato di un controllo del motore di validazione: non è un errore HTTP.
Sono le rotte (T15) a decidere cosa farne: se c'è almeno un bloccante → 409 TURNO_NON_VALIDO,
altrimenti salvano il turno e restituiscono gli avvisi.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Literal

from app.modelli import Dipendente, Turno
from app.servizi.tempo import in_ora_italiana, nome_giorno


@dataclass
class Problema:
    codice: str  # es. "TURNO_SOVRAPPOSTO"
    gravita: Literal["bloccante", "avviso"]
    messaggio: str  # frase in italiano, completa, leggibile dall'utente
    turno_id: int | None = None
    dipendente_id: int | None = None
    dettagli: dict = field(default_factory=dict)  # dati utili al frontend (orari, numeri…)


def bloccanti(problemi: list[Problema]) -> list[Problema]:
    """Solo i problemi bloccanti: se la lista non è vuota il turno non si salva."""
    return [problema for problema in problemi if problema.gravita == "bloccante"]


# --- Formattazione per i messaggi ("chi", "quando", "cosa") ---------------------------------------------


def chi(dipendente: Dipendente) -> str:
    """Il dipendente come appare nei messaggi: "Mario Rossi (D001)"."""
    return f"{dipendente.nome} {dipendente.cognome} ({dipendente.matricola})"


def ora(momento: datetime) -> str:
    """L'orario in ora italiana, "09:00". Vale anche per i datetime in UTC: prima si convertono."""
    return in_ora_italiana(momento).strftime("%H:%M")


def giorno_e_data(momento: datetime) -> str:
    """Il giorno in ora italiana con la data, "lunedì 07/12"."""
    momento = in_ora_italiana(momento)
    return f"{nome_giorno(momento.weekday())} {momento.strftime('%d/%m')}"


def ore(valore: Decimal) -> str:
    """Un numero di ore senza zeri inutili e con la virgola: 9.00 → "9", 8.50 → "8,5"."""
    testo = f"{valore.normalize():f}"  # ":f" evita la notazione "1E+1" che normalize() dà per 10
    return testo.replace(".", ",")


def nome_competenza(turno: Turno) -> str:
    """Il nome della competenza del turno ("Cassa").

    La rotta deve passare il turno con la relazione `competenza` caricata. Se manca (es. turno appena
    costruito con il solo `competenza_id`) si ripiega sull'id, così il messaggio resta comunque leggibile.
    """
    if turno.competenza is not None:
        return turno.competenza.nome
    return f"con id {turno.competenza_id}"
