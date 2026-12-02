"""Regole sulle competenze. Funzioni pure: lavorano su dati già caricati, niente DB e niente FastAPI."""


def stesso_nome(nome_a: str, nome_b: str) -> bool:
    """Due nomi di competenza sono "lo stesso" se differiscono solo per maiuscole o spazi ai bordi.

    Esempio: "Cassa", "cassa" e " CASSA " sono la stessa competenza.
    """
    return nome_a.strip().casefold() == nome_b.strip().casefold()


def trova_omonima(nome: str, esistenti: list[tuple[int, str]], escludi_id: int | None = None) -> str | None:
    """Cerca tra le competenze esistenti, date come coppie (id, nome), una con lo stesso nome.

    `escludi_id` serve nella modifica: la competenza che sto rinominando non conta come duplicato
    (posso rinominare "cassa" in "Cassa"). Restituisce il nome dell'omonima trovata, oppure None.
    """
    for id_esistente, nome_esistente in esistenti:
        if id_esistente != escludi_id and stesso_nome(nome, nome_esistente):
            return nome_esistente
    return None


def descrivi_utilizzi(dipendenti: int, turni: int, fabbisogno: int) -> str | None:
    """Dice dove è usata una competenza, es. "4 dipendenti e 12 turni". None se non è usata da nessuna parte.

    Se il risultato non è None la competenza NON può essere eliminata.
    """
    parti = []
    if dipendenti:
        parti.append(f"{dipendenti} dipendente" if dipendenti == 1 else f"{dipendenti} dipendenti")
    if turni:
        parti.append(f"{turni} turno" if turni == 1 else f"{turni} turni")
    if fabbisogno:
        parti.append(
            f"{fabbisogno} riga di fabbisogno" if fabbisogno == 1 else f"{fabbisogno} righe di fabbisogno"
        )
    if not parti:
        return None
    if len(parti) == 1:
        return parti[0]
    # "a, b e c": virgole tra le prime parti, "e" prima dell'ultima
    return ", ".join(parti[:-1]) + " e " + parti[-1]
