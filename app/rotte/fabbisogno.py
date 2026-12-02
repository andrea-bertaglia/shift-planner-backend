"""Rotte del fabbisogno (US-06): quante persone servono, per competenza, in ogni fascia ricorrente della settimana.

- GET/POST /fabbisogno            → elenco (filtro facoltativo ?giorno_settimana=0) e creazione
- PATCH/DELETE /fabbisogno/{id}   → una riga già esistente

Le rotte caricano e salvano i dati; le regole ("fine dopo inizio", "fasce non sovrapposte") le decidono
app/servizi/tempo.py e app/servizi/fabbisogno.py. Permessi: solo il responsabile (dependencies= sul router).
"""

from datetime import time

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import ErroreApp, non_trovato, orario_non_valido
from app.modelli import Competenza, Fabbisogno
from app.rotte.competenze import carica_competenza
from app.schemi import FabbisognoCrea, GiornoSettimana, FabbisognoModifica, FabbisognoRisposta
from app.servizi.fabbisogno import trova_sovrapposto
from app.servizi.tempo import fine_dopo_inizio, giorno_con_articolo

router = APIRouter(prefix="/fabbisogno", tags=["Fabbisogno"], dependencies=[Depends(solo_responsabile)])


def carica_fabbisogno(db: Session, fabbisogno_id: int) -> Fabbisogno:
    """Legge la riga dal DB oppure lancia 404 FABBISOGNO_NON_TROVATO."""
    fabbisogno = db.get(Fabbisogno, fabbisogno_id)
    if fabbisogno is None:
        raise non_trovato("fabbisogno", fabbisogno_id)
    return fabbisogno


def controlla_fascia(
    db: Session,
    competenza_id: int,
    giorno_settimana: int,
    inizio: time,
    fine: time,
    escludi_id: int | None = None,
) -> None:
    """Controlla i valori FINALI di una riga prima di salvarla. Lancia:

    - 422 ORARIO_NON_VALIDO se fine ≤ inizio;
    - 409 FABBISOGNO_SOVRAPPOSTO se la stessa competenza ha già, nello stesso giorno, una fascia che si sovrappone.
    """
    if not fine_dopo_inizio(inizio, fine):
        raise orario_non_valido(inizio, fine)

    # Carichiamo solo le righe della stessa competenza e dello stesso giorno: le altre non possono essere in conflitto.
    # La decisione vera ("si sovrappongono?") la prende la funzione pura trova_sovrapposto.
    query = select(Fabbisogno).where(
        Fabbisogno.competenza_id == competenza_id, Fabbisogno.giorno_settimana == giorno_settimana
    )
    esistente = trova_sovrapposto(competenza_id, giorno_settimana, inizio, fine, list(db.scalars(query)), escludi_id)
    if esistente is not None:
        testo_inizio = esistente.inizio.strftime("%H:%M")
        testo_fine = esistente.fine.strftime("%H:%M")
        raise ErroreApp(
            409,
            "FABBISOGNO_SOVRAPPOSTO",
            f"Esiste già un fabbisogno per {esistente.competenza.nome} {giorno_con_articolo(esistente.giorno_settimana)} "
            f"dalle {testo_inizio} alle {testo_fine}.",
            {
                "fabbisogno_id": esistente.id,
                "competenza_id": esistente.competenza_id,
                "giorno_settimana": esistente.giorno_settimana,
                "inizio": testo_inizio,
                "fine": testo_fine,
            },
        )


@router.get("", response_model=list[FabbisognoRisposta])
def elenco_fabbisogno(
    giorno_settimana: GiornoSettimana | None = None, db: Session = Depends(get_db)
) -> list[Fabbisogno]:
    """Tutte le righe, ordinate per giorno, ora di inizio e nome della competenza.

    `?giorno_settimana=0` mostra solo il lunedì; un giorno fuori da 0–6 → 422 DATI_NON_VALIDI.
    """
    # join: serve per ordinare anche per il nome della competenza, che sta in un'altra tabella.
    query = (
        select(Fabbisogno)
        .join(Fabbisogno.competenza)
        .order_by(Fabbisogno.giorno_settimana, Fabbisogno.inizio, Competenza.nome)
    )
    if giorno_settimana is not None:
        query = query.where(Fabbisogno.giorno_settimana == giorno_settimana)
    return list(db.scalars(query))


@router.post("", response_model=FabbisognoRisposta, status_code=201)
def crea_fabbisogno(dati: FabbisognoCrea, db: Session = Depends(get_db)) -> Fabbisogno:
    carica_competenza(db, dati.competenza_id)  # 404 COMPETENZA_NON_TROVATA se non esiste
    controlla_fascia(db, dati.competenza_id, dati.giorno_settimana, dati.inizio, dati.fine)

    fabbisogno = Fabbisogno(
        competenza_id=dati.competenza_id,
        giorno_settimana=dati.giorno_settimana,
        inizio=dati.inizio,
        fine=dati.fine,
        minimo=dati.minimo,
    )
    db.add(fabbisogno)
    db.commit()
    db.refresh(fabbisogno)  # rilegge dal DB l'id appena assegnato
    return fabbisogno


@router.patch("/{fabbisogno_id}", response_model=FabbisognoRisposta)
def modifica_fabbisogno(fabbisogno_id: int, dati: FabbisognoModifica, db: Session = Depends(get_db)) -> Fabbisogno:
    fabbisogno = carica_fabbisogno(db, fabbisogno_id)

    # PATCH parziale: un campo non inviato (None) mantiene il valore salvato.
    # I controlli si fanno sui valori FINALI: se cambio solo il giorno, la fascia salvata potrebbe
    # sovrapporsi a un'altra riga del nuovo giorno.
    competenza_id = dati.competenza_id if dati.competenza_id is not None else fabbisogno.competenza_id
    giorno = dati.giorno_settimana if dati.giorno_settimana is not None else fabbisogno.giorno_settimana
    inizio = dati.inizio if dati.inizio is not None else fabbisogno.inizio
    fine = dati.fine if dati.fine is not None else fabbisogno.fine

    if dati.competenza_id is not None:
        carica_competenza(db, competenza_id)
    # escludi_id: la riga che sto modificando non deve risultare in conflitto con se stessa.
    controlla_fascia(db, competenza_id, giorno, inizio, fine, escludi_id=fabbisogno.id)

    fabbisogno.competenza_id = competenza_id
    fabbisogno.giorno_settimana = giorno
    fabbisogno.inizio = inizio
    fabbisogno.fine = fine
    if dati.minimo is not None:
        fabbisogno.minimo = dati.minimo

    db.commit()
    db.refresh(fabbisogno)  # rilegge anche la competenza, se è cambiata
    return fabbisogno


@router.delete("/{fabbisogno_id}", status_code=204)
def elimina_fabbisogno(fabbisogno_id: int, db: Session = Depends(get_db)) -> Response:
    fabbisogno = carica_fabbisogno(db, fabbisogno_id)
    db.delete(fabbisogno)
    db.commit()
    return Response(status_code=204)  # 204 = "fatto, nessun contenuto da restituire"
