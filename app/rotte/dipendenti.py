"""Rotte dei dipendenti (US-02, US-03): elenco, dettaglio, creazione, modifica (anche disattivazione).

Non esiste DELETE: i dipendenti non si cancellano mai, si disattivano con PATCH {"attivo": false}.
Le rotte caricano e salvano i dati; le regole (matricola già usata, competenze inesistenti)
le decide app/servizi/dipendenti.py.
Permessi: tutte le rotte di questo file sono solo per il responsabile (dependencies= sul router).
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import ErroreApp, non_trovato
from app.modelli import Competenza, Dipendente
from app.schemi import DipendenteCrea, DipendenteModifica, DipendenteRisposta
from app.servizi.dipendenti import competenze_mancanti, nome_completo, trova_titolare_matricola

# dependencies=[Depends(solo_responsabile)]: il controllo vale per TUTTE le rotte del router,
# anche quelle aggiunte in futuro, senza ripeterlo in ogni funzione (e senza rischiare di dimenticarlo).
# Si usa dependencies= (e non un parametro della funzione) perché alle rotte non serve sapere chi è l'utente.
router = APIRouter(prefix="/dipendenti", tags=["Dipendenti"], dependencies=[Depends(solo_responsabile)])


def carica_dipendente(db: Session, dipendente_id: int) -> Dipendente:
    """Legge il dipendente dal DB oppure lancia 404 DIPENDENTE_NON_TROVATO."""
    dipendente = db.get(Dipendente, dipendente_id)
    if dipendente is None:
        raise non_trovato("dipendente", dipendente_id)
    return dipendente


def controlla_matricola_libera(db: Session, matricola: str, escludi_id: int | None = None) -> None:
    """Lancia 409 MATRICOLA_GIA_USATA se un altro dipendente ha già questa matricola."""
    esistenti = [(d.id, d.matricola) for d in db.scalars(select(Dipendente))]
    titolare_id = trova_titolare_matricola(matricola, esistenti, escludi_id)
    if titolare_id is not None:
        titolare = db.get(Dipendente, titolare_id)
        raise ErroreApp(
            409,
            "MATRICOLA_GIA_USATA",
            f"La matricola {matricola} è già assegnata a {nome_completo(titolare.nome, titolare.cognome)}.",
            {"matricola": matricola, "dipendente_id": titolare_id},
        )


def carica_competenze(db: Session, competenze_ids: list[int]) -> list[Competenza]:
    """Legge le competenze indicate. Se un id non esiste lancia 404 COMPETENZA_NON_TROVATA (sul primo mancante)."""
    trovate = list(db.scalars(select(Competenza).where(Competenza.id.in_(competenze_ids))))
    mancanti = competenze_mancanti(competenze_ids, {c.id for c in trovate})
    if mancanti:
        raise non_trovato("competenza", mancanti[0])
    return trovate


@router.get("", response_model=list[DipendenteRisposta])
def elenco_dipendenti(attivo: bool | None = None, db: Session = Depends(get_db)) -> list[Dipendente]:
    """Tutti i dipendenti in ordine di matricola. Con ?attivo=true (o false) solo gli attivi (o i disattivati)."""
    query = select(Dipendente).order_by(Dipendente.matricola)
    if attivo is not None:
        query = query.where(Dipendente.attivo == attivo)
    return list(db.scalars(query))


@router.get("/{dipendente_id}", response_model=DipendenteRisposta)
def dettaglio_dipendente(dipendente_id: int, db: Session = Depends(get_db)) -> Dipendente:
    return carica_dipendente(db, dipendente_id)


@router.post("", response_model=DipendenteRisposta, status_code=201)
def crea_dipendente(dati: DipendenteCrea, db: Session = Depends(get_db)) -> Dipendente:
    controlla_matricola_libera(db, dati.matricola)
    dipendente = Dipendente(
        matricola=dati.matricola,
        nome=dati.nome,
        cognome=dati.cognome,
        monte_ore=dati.monte_ore,
        competenze=carica_competenze(db, dati.competenze_ids),
    )
    db.add(dipendente)
    db.commit()
    db.refresh(dipendente)  # rilegge dal DB id, attivo (default true) e competenze in ordine
    return dipendente


@router.patch("/{dipendente_id}", response_model=DipendenteRisposta)
def modifica_dipendente(
    dipendente_id: int, dati: DipendenteModifica, db: Session = Depends(get_db)
) -> Dipendente:
    dipendente = carica_dipendente(db, dipendente_id)

    # Cambiamo solo i campi presenti nella richiesta (None = "non inviato", resta com'è).
    if dati.matricola is not None:
        controlla_matricola_libera(db, dati.matricola, escludi_id=dipendente.id)
        dipendente.matricola = dati.matricola
    if dati.nome is not None:
        dipendente.nome = dati.nome
    if dati.cognome is not None:
        dipendente.cognome = dati.cognome
    if dati.monte_ore is not None:
        dipendente.monte_ore = dati.monte_ore
    if dati.attivo is not None:
        dipendente.attivo = dati.attivo
    if dati.competenze_ids is not None:
        # L'elenco nuovo SOSTITUISCE quello vecchio: SQLAlchemy aggiorna da solo la tabella ponte.
        dipendente.competenze = carica_competenze(db, dati.competenze_ids)

    db.commit()
    db.refresh(dipendente)
    return dipendente
