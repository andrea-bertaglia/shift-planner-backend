"""Rotte delle settimane (T14) e pubblicazione (T23).

- GET/POST /settimane          → elenco (più recenti prima) e creazione in stato "bozza"
- GET /settimane/{data_inizio} → la rotta principale della pianificazione: turni, problemi, riepilogo ore, copertura
- POST /settimane/{data_inizio}/pubblica → rende i turni visibili ai dipendenti (US-13)

Qui si caricano i dati e si mette insieme la risposta; i calcoli li fanno le funzioni pure di app/servizi/
(validazione, riepilogo_ore, copertura, settimane). Permessi: solo il responsabile (dependencies= sul router).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import ErroreApp
from app.modelli import Dipendente, Fabbisogno, Indisponibilita, Settimana, Turno
from app.schemi import (
    ProblemaRisposta,
    PubblicazioneRichiesta,
    SettimanaCrea,
    SettimanaDettaglio,
    SettimanaRisposta,
    TurnoRisposta,
)
from app.servizi.copertura import calcola_copertura
from app.servizi.riepilogo_ore import calcola_riepilogo_ore
from app.servizi.settimane import (
    e_lunedi,
    messaggio_data_non_lunedi,
    modificato_dopo_pubblicazione,
    rifiuto_pubblicazione,
)
from app.servizi.tempo import appartiene_alla_settimana, in_utc, limiti_settimana
from app.servizi.validazione import controlla_settimana

router = APIRouter(prefix="/settimane", tags=["Settimane"], dependencies=[Depends(solo_responsabile)])

# docs/04 punto 5: un turno dura al massimo 8 ore, quindi un turno di un'altra settimana può toccare questa
# solo se inizia fino a 8 ore prima del lunedì 00:00 o finisce fino a 8 ore dopo il lunedì successivo.
MARGINE_TURNI_VICINI = timedelta(hours=8)


# --- Funzioni di supporto (alcune le usano anche le rotte dei turni) --------------------------------------


def controlla_lunedi(data_inizio: date) -> None:
    """Lancia 422 DATA_NON_LUNEDI se la data non è un lunedì (la regola sta in servizi/settimane.py)."""
    if not e_lunedi(data_inizio):
        raise ErroreApp(422, "DATA_NON_LUNEDI", messaggio_data_non_lunedi(data_inizio),
                        {"data_inizio": data_inizio.isoformat()})


def carica_settimana(db: Session, data_inizio: date) -> Settimana:
    """Legge la settimana dal DB. Lancia 422 DATA_NON_LUNEDI se la data non è un lunedì
    (una settimana così non può esistere) e 404 SETTIMANA_NON_TROVATA se non è ancora stata creata.
    """
    controlla_lunedi(data_inizio)
    settimana = db.scalars(select(Settimana).where(Settimana.data_inizio == data_inizio)).one_or_none()
    if settimana is None:
        raise ErroreApp(404, "SETTIMANA_NON_TROVATA",
                        f"La settimana del {data_inizio:%d/%m/%Y} non è ancora stata creata.",
                        {"data_inizio": data_inizio.isoformat()})
    return settimana


@dataclass
class DatiSettimana:
    """Tutto quello che serve al motore di validazione per una settimana, già caricato dal DB."""

    turni: list[Turno]  # quelli della settimana PIÙ i "vicini" delle settimane accanto (±8 ore)
    dipendenti: list[Dipendente]  # gli attivi più quelli assegnati ai turni, con le competenze
    indisponibilita: list[Indisponibilita]  # di quei dipendenti
    fabbisogno: list[Fabbisogno]  # tutte le righe, con la competenza


def carica_dati_settimana(db: Session, settimana: Settimana) -> DatiSettimana:
    """Carica dal DB i dati per `controlla_settimana`, `calcola_riepilogo_ore` e `calcola_copertura`.

    `selectinload` carica le relazioni (competenza, dipendente, competenze del dipendente) con UNA query in più
    per relazione, invece di una query per ogni turno quando il codice le legge (il "problema N+1").
    """
    inizio_settimana, fine_settimana = limiti_settimana(settimana.data_inizio)

    # Turni che si sovrappongono alla settimana allargata di 8 ore per parte:
    # così ci sono anche il turno di domenica notte della settimana prima e quello di lunedì mattina dopo.
    turni = list(db.scalars(
        select(Turno)
        .where(Turno.inizio < fine_settimana + MARGINE_TURNI_VICINI,
               Turno.fine > inizio_settimana - MARGINE_TURNI_VICINI)
        .options(selectinload(Turno.competenza), selectinload(Turno.dipendente))
    ))

    # Tutti gli attivi (servono al riepilogo ore, anche con 0 ore) più gli eventuali inattivi con turni.
    ids_assegnati = {turno.dipendente_id for turno in turni if turno.dipendente_id is not None}
    dipendenti = list(db.scalars(
        select(Dipendente)
        .where(or_(Dipendente.attivo.is_(True), Dipendente.id.in_(ids_assegnati)))
        .options(selectinload(Dipendente.competenze))
    ))

    ids_dipendenti = [dipendente.id for dipendente in dipendenti]
    indisponibilita = list(db.scalars(select(Indisponibilita).where(Indisponibilita.dipendente_id.in_(ids_dipendenti))))
    fabbisogno = list(db.scalars(select(Fabbisogno).options(selectinload(Fabbisogno.competenza))))
    return DatiSettimana(turni, dipendenti, indisponibilita, fabbisogno)


def turno_in_risposta(turno: Turno, settimana: Settimana) -> TurnoRisposta:
    """Il turno nella forma di docs/03, con `modificato_dopo_pubblicazione` calcolato dalla funzione pura."""
    return TurnoRisposta(
        id=turno.id,
        settimana_id=turno.settimana_id,
        inizio=turno.inizio,
        fine=turno.fine,
        dipendente=turno.dipendente,
        competenza=turno.competenza,
        aggiornato_il=turno.aggiornato_il,
        modificato_dopo_pubblicazione=modificato_dopo_pubblicazione(
            settimana.stato, settimana.pubblicata_il, turno.aggiornato_il
        ),
    )


def adesso() -> datetime:
    """L'istante attuale con il fuso (mai datetime.now() senza fuso). Si salva in `aggiornato_il` e `pubblicata_il`.

    Non usiamo `func.now()` di PostgreSQL perché restituisce l'ora di INIZIO della transazione: dentro i test
    (una transazione sola per test) creazione, modifica e pubblicazione avrebbero lo stesso orario.
    """
    return datetime.now(timezone.utc)


# --- Rotte -------------------------------------------------------------------------------------------


@router.get("", response_model=list[SettimanaRisposta])
def elenco_settimane(db: Session = Depends(get_db)) -> list[Settimana]:
    """Tutte le settimane, la più recente per prima."""
    return list(db.scalars(select(Settimana).order_by(Settimana.data_inizio.desc())))


@router.post("", response_model=SettimanaRisposta, status_code=201)
def crea_settimana(dati: SettimanaCrea, db: Session = Depends(get_db)) -> Settimana:
    """Crea una settimana vuota in bozza. 422 DATA_NON_LUNEDI, 409 SETTIMANA_GIA_ESISTENTE."""
    controlla_lunedi(dati.data_inizio)
    esistente = db.scalars(select(Settimana).where(Settimana.data_inizio == dati.data_inizio)).one_or_none()
    if esistente is not None:
        raise ErroreApp(409, "SETTIMANA_GIA_ESISTENTE", f"La settimana del {dati.data_inizio:%d/%m/%Y} esiste già.",
                        {"settimana_id": esistente.id, "data_inizio": dati.data_inizio.isoformat()})

    settimana = Settimana(data_inizio=dati.data_inizio, stato="bozza")
    db.add(settimana)
    db.commit()
    db.refresh(settimana)  # rilegge dal DB l'id appena assegnato
    return settimana


@router.get("/{data_inizio}", response_model=SettimanaDettaglio)
def dettaglio_settimana(data_inizio: date, db: Session = Depends(get_db)) -> SettimanaDettaglio:
    """Tutto per la vista settimanale. Una rotta che mette insieme più servizi:

    1. carica la settimana (422 se la data non è un lunedì, 404 se non esiste) e i dati per il motore;
    2. chiede ai servizi problemi, riepilogo ore e copertura;
    3. restituisce solo i turni che INIZIANO nella settimana (i "vicini" servono solo ai calcoli).
    """
    settimana = carica_settimana(db, data_inizio)
    dati = carica_dati_settimana(db, settimana)

    problemi = controlla_settimana(dati.turni, dati.dipendenti, dati.indisponibilita, dati.fabbisogno, data_inizio)
    riepilogo = calcola_riepilogo_ore(dati.turni, dati.dipendenti, data_inizio)
    copertura = calcola_copertura(dati.turni, dati.fabbisogno, data_inizio)

    turni_settimana = [t for t in dati.turni if appartiene_alla_settimana(t.inizio, data_inizio)]
    turni_settimana.sort(key=lambda t: (in_utc(t.inizio), t.id))  # come il calendario; a parità decide l'id

    return SettimanaDettaglio.model_validate({
        "settimana": settimana,
        "turni": [turno_in_risposta(turno, settimana) for turno in turni_settimana],
        "problemi": problemi,
        "riepilogo_ore": riepilogo,
        "copertura": copertura,
    }, from_attributes=True)


@router.post("/{data_inizio}/pubblica", response_model=SettimanaRisposta)
def pubblica_settimana(data_inizio: date, dati: PubblicazioneRichiesta, db: Session = Depends(get_db)) -> Settimana:
    """Pubblica la settimana. 409 SETTIMANA_CON_ERRORI o AVVISI_DA_CONFERMARE se non si può (ancora) fare.

    I problemi si ricalcolano qui, anche se il frontend li ha già mostrati: nel frattempo i dati possono essere cambiati.
    Ripubblicare è permesso e aggiorna `pubblicata_il` (D09).
    """
    settimana = carica_settimana(db, data_inizio)
    dati_settimana = carica_dati_settimana(db, settimana)
    problemi = controlla_settimana(dati_settimana.turni, dati_settimana.dipendenti, dati_settimana.indisponibilita,
                                   dati_settimana.fabbisogno, data_inizio)

    rifiuto = rifiuto_pubblicazione(problemi, dati.conferma_avvisi)
    if rifiuto is not None:
        # Stessa forma dei problemi di GET /settimane/{data}: il frontend li mostra allo stesso modo.
        raise ErroreApp(409, rifiuto.codice, rifiuto.messaggio,
                        {"problemi": [ProblemaRisposta.model_validate(p).model_dump() for p in rifiuto.problemi]})

    settimana.stato = "pubblicata"
    settimana.pubblicata_il = adesso()
    db.commit()
    return settimana
