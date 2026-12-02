"""Rotte delle competenze (US-04): elenco, creazione, modifica, eliminazione.

Le rotte caricano e salvano i dati; le regole (nome duplicato, competenza in uso) le decide app/servizi/competenze.py.
Permessi: tutte le rotte di questo file sono solo per il responsabile (dependencies= sul router).
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import ErroreApp, non_trovato
from app.modelli import Competenza, Fabbisogno, Turno, dipendenti_competenze
from app.schemi import CompetenzaCrea, CompetenzaModifica, CompetenzaRisposta
from app.servizi.competenze import descrivi_utilizzi, trova_omonima

# APIRouter è un "pezzo" di app: raccoglie le rotte di un argomento; main.py lo aggiunge con include_router.
# dependencies=[Depends(solo_responsabile)]: il controllo vale per TUTTE le rotte del router,
# anche quelle aggiunte in futuro, senza ripeterlo in ogni funzione (e senza rischiare di dimenticarlo).
# Si usa dependencies= (e non un parametro della funzione) perché alle rotte non serve sapere chi è l'utente.
router = APIRouter(prefix="/competenze", tags=["Competenze"], dependencies=[Depends(solo_responsabile)])


def carica_competenza(db: Session, competenza_id: int) -> Competenza:
    """Legge la competenza dal DB oppure lancia 404 COMPETENZA_NON_TROVATA."""
    competenza = db.get(Competenza, competenza_id)
    if competenza is None:
        raise non_trovato("competenza", competenza_id)
    return competenza


def controlla_nome_libero(db: Session, nome: str, escludi_id: int | None = None) -> None:
    """Lancia 409 COMPETENZA_GIA_ESISTENTE se esiste già una competenza con lo stesso nome (maiuscole comprese)."""
    esistenti = [(c.id, c.nome) for c in db.scalars(select(Competenza))]
    omonima = trova_omonima(nome, esistenti, escludi_id)
    if omonima is not None:
        raise ErroreApp(
            409,
            "COMPETENZA_GIA_ESISTENTE",
            f"Esiste già una competenza chiamata «{omonima}».",
            {"nome": omonima},
        )


@router.get("", response_model=list[CompetenzaRisposta])
def elenco_competenze(db: Session = Depends(get_db)) -> list[Competenza]:
    """Tutte le competenze, in ordine alfabetico."""
    return list(db.scalars(select(Competenza).order_by(Competenza.nome)))


@router.post("", response_model=CompetenzaRisposta, status_code=201)
def crea_competenza(dati: CompetenzaCrea, db: Session = Depends(get_db)) -> Competenza:
    controlla_nome_libero(db, dati.nome)
    competenza = Competenza(nome=dati.nome)
    db.add(competenza)
    db.commit()
    db.refresh(competenza)  # rilegge dal DB l'id appena assegnato
    return competenza


@router.patch("/{competenza_id}", response_model=CompetenzaRisposta)
def modifica_competenza(
    competenza_id: int, dati: CompetenzaModifica, db: Session = Depends(get_db)
) -> Competenza:
    competenza = carica_competenza(db, competenza_id)
    if dati.nome is not None:
        controlla_nome_libero(db, dati.nome, escludi_id=competenza.id)
        competenza.nome = dati.nome
    db.commit()
    db.refresh(competenza)
    return competenza


@router.delete("/{competenza_id}", status_code=204)
def elimina_competenza(competenza_id: int, db: Session = Depends(get_db)) -> Response:
    competenza = carica_competenza(db, competenza_id)

    # Contiamo dove è usata: dipendenti che la sanno fare, turni e righe di fabbisogno che la richiedono.
    conteggi = {
        "dipendenti": db.scalar(
            select(func.count())
            .select_from(dipendenti_competenze)
            .where(dipendenti_competenze.c.competenza_id == competenza.id)
        ),
        "turni": db.scalar(select(func.count()).select_from(Turno).where(Turno.competenza_id == competenza.id)),
        "fabbisogno": db.scalar(select(func.count()).select_from(Fabbisogno).where(Fabbisogno.competenza_id == competenza.id)),
    }
    utilizzi = descrivi_utilizzi(**conteggi)
    if utilizzi is not None:
        raise ErroreApp(
            409,
            "COMPETENZA_IN_USO",
            f"La competenza «{competenza.nome}» è usata da {utilizzi}: non può essere eliminata.",
            conteggi,
        )

    db.delete(competenza)
    db.commit()
    return Response(status_code=204)  # 204 = "fatto, nessun contenuto da restituire"
