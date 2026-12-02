"""Rotte delle indisponibilità (US-05): fasce ricorrenti in cui un dipendente NON può lavorare.

- GET/POST /dipendenti/{id}/indisponibilita  → le fasce di UN dipendente (rotta "annidata": la fascia appartiene a lui)
- PATCH/DELETE /indisponibilita/{id}         → una fascia già esistente, che si riconosce dal suo id

Le rotte caricano e salvano i dati; la regola "fine dopo inizio" la decide app/servizi/tempo.py.
Permessi: tutte le rotte di questo file sono solo per il responsabile (dependencies= sul router).
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import non_trovato, orario_non_valido
from app.modelli import Indisponibilita
from app.rotte.dipendenti import carica_dipendente
from app.schemi import IndisponibilitaCrea, IndisponibilitaModifica, IndisponibilitaRisposta
from app.servizi.tempo import fine_dopo_inizio

# Un solo router per tutte e quattro le rotte: parlano della stessa cosa (le indisponibilità), quindi stanno
# in un solo file e il permesso si scrive una volta sola. Niente prefix perché i percorsi iniziano in due
# modi diversi (/dipendenti/... e /indisponibilita/...): il percorso completo è scritto in ogni rotta.
router = APIRouter(tags=["Indisponibilità"], dependencies=[Depends(solo_responsabile)])


def carica_indisponibilita(db: Session, indisponibilita_id: int) -> Indisponibilita:
    """Legge la fascia dal DB oppure lancia 404 INDISPONIBILITA_NON_TROVATA."""
    indisponibilita = db.get(Indisponibilita, indisponibilita_id)
    if indisponibilita is None:
        raise non_trovato("indisponibilita", indisponibilita_id)
    return indisponibilita


@router.get("/dipendenti/{dipendente_id}/indisponibilita", response_model=list[IndisponibilitaRisposta])
def elenco_indisponibilita(dipendente_id: int, db: Session = Depends(get_db)) -> list[Indisponibilita]:
    """Le fasce del dipendente, ordinate per giorno della settimana e ora di inizio."""
    carica_dipendente(db, dipendente_id)  # 404 DIPENDENTE_NON_TROVATO se non esiste (invece di un elenco vuoto)
    query = (
        select(Indisponibilita)
        .where(Indisponibilita.dipendente_id == dipendente_id)
        .order_by(Indisponibilita.giorno_settimana, Indisponibilita.inizio)
    )
    return list(db.scalars(query))


@router.post(
    "/dipendenti/{dipendente_id}/indisponibilita", response_model=IndisponibilitaRisposta, status_code=201
)
def crea_indisponibilita(
    dipendente_id: int, dati: IndisponibilitaCrea, db: Session = Depends(get_db)
) -> Indisponibilita:
    carica_dipendente(db, dipendente_id)
    if not fine_dopo_inizio(dati.inizio, dati.fine):
        raise orario_non_valido(dati.inizio, dati.fine)

    indisponibilita = Indisponibilita(
        dipendente_id=dipendente_id, giorno_settimana=dati.giorno_settimana, inizio=dati.inizio, fine=dati.fine
    )
    db.add(indisponibilita)
    db.commit()
    db.refresh(indisponibilita)  # rilegge dal DB l'id appena assegnato
    return indisponibilita


@router.patch("/indisponibilita/{indisponibilita_id}", response_model=IndisponibilitaRisposta)
def modifica_indisponibilita(
    indisponibilita_id: int, dati: IndisponibilitaModifica, db: Session = Depends(get_db)
) -> Indisponibilita:
    indisponibilita = carica_indisponibilita(db, indisponibilita_id)

    # PATCH parziale: un campo non inviato (None) mantiene il valore salvato.
    # Il controllo va fatto sui valori FINALI: se invio solo {"fine": "10:00"} e la fascia salvata
    # inizia alle 14:00, la fascia risultante 14:00–10:00 non è valida anche se "10:00" da solo lo sarebbe.
    nuovo_inizio = dati.inizio if dati.inizio is not None else indisponibilita.inizio
    nuova_fine = dati.fine if dati.fine is not None else indisponibilita.fine
    if not fine_dopo_inizio(nuovo_inizio, nuova_fine):
        raise orario_non_valido(nuovo_inizio, nuova_fine)

    if dati.giorno_settimana is not None:
        indisponibilita.giorno_settimana = dati.giorno_settimana
    indisponibilita.inizio = nuovo_inizio
    indisponibilita.fine = nuova_fine

    db.commit()
    db.refresh(indisponibilita)
    return indisponibilita


@router.delete("/indisponibilita/{indisponibilita_id}", status_code=204)
def elimina_indisponibilita(indisponibilita_id: int, db: Session = Depends(get_db)) -> Response:
    indisponibilita = carica_indisponibilita(db, indisponibilita_id)
    db.delete(indisponibilita)
    db.commit()
    return Response(status_code=204)  # 204 = "fatto, nessun contenuto da restituire"
