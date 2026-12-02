"""Regole sui dipendenti. Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI."""


def nome_completo(nome: str, cognome: str) -> str:
    """Nome da mostrare nei messaggi, es. "Mario Rossi"."""
    return f"{nome} {cognome}"


def trova_titolare_matricola(
    matricola: str, esistenti: list[tuple[int, str]], escludi_id: int | None = None
) -> int | None:
    """Cerca tra i dipendenti esistenti, dati come coppie (id, matricola), chi ha già questa matricola.

    `escludi_id` serve nella modifica: il dipendente che sto modificando non conta come duplicato
    (posso rimandare la sua stessa matricola). Restituisce l'id del titolare, oppure None se è libera.
    """
    for id_esistente, matricola_esistente in esistenti:
        if id_esistente != escludi_id and matricola_esistente == matricola:
            return id_esistente
    return None


def competenze_mancanti(richieste: list[int], esistenti: set[int]) -> list[int]:
    """Gli id di competenza richiesti che non esistono, nell'ordine della richiesta e senza ripetizioni.

    Esempio: richieste [2, 7, 7], esistenti {1, 2, 3} → [7]. Lista vuota = sono tutte valide.
    """
    mancanti = []
    for competenza_id in richieste:
        if competenza_id not in esistenti and competenza_id not in mancanti:
            mancanti.append(competenza_id)
    return mancanti
