"""Rotte dei turni (T15, US-08): POST /turni, GET/PATCH/DELETE /turni/{id}.

Qui si vede il principio di docs/04 "rotta → servizi": la rotta NON contiene regole di business.
Per salvare un turno (POST e PATCH):
  1. controlla che esistano settimana, dipendente, competenza (404) e che il turno inizi nella settimana (422);
  2. carica dal DB i turni vicini e chiede al motore `controlla_turno` i problemi del turno;
  3. se c'è almeno un problema bloccante → 409 TURNO_NON_VALIDO con l'elenco, e nel DB non si scrive niente;
  4. altrimenti salva e restituisce {"turno": ..., "avvisi": [...]}.
DELETE non chiede niente al motore: eliminare un turno non viola mai una regola bloccante.

Permessi: solo il responsabile (dependencies= sul router). POST e PATCH chiedono ANCHE l'utente come parametro
perché serve per `aggiornato_da`: FastAPI esegue `solo_responsabile` una volta sola per richiesta (mette in cache
il risultato di una dipendenza), quindi chiederla due volte non costa nulla.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import solo_responsabile
from app.errori import ErroreApp, non_trovato
from app.modelli import Competenza, Dipendente, Settimana, Turno, Utente
from app.rotte.competenze import carica_competenza
from app.rotte.dipendenti import carica_dipendente
from app.rotte.settimane import carica_dati_settimana, turno_in_risposta
from app.schemi import ProblemaRisposta, TurnoConAvvisi, TurnoCrea, TurnoModifica, TurnoRisposta
from app.servizi.problemi import Problema, bloccanti
from app.servizi.tempo import appartiene_alla_settimana, in_ora_italiana
from app.servizi.validazione import controlla_settimana, controlla_turno

router = APIRouter(prefix="/turni", tags=["Turni"], dependencies=[Depends(solo_responsabile)])


# --- Funzioni di supporto -----------------------------------------------------------------------------


def carica_turno(db: Session, turno_id: int) -> Turno:
    """Legge il turno dal DB oppure lancia 404 TURNO_NON_TROVATO."""
    turno = db.get(Turno, turno_id)
    if turno is None:
        raise non_trovato("turno", turno_id)
    return turno


def carica_settimana_per_id(db: Session, settimana_id: int) -> Settimana:
    """Legge la settimana dal DB oppure lancia 404 SETTIMANA_NON_TROVATA.

    In POST /turni la settimana arriva come id (non come data, come in GET /settimane/{data_inizio}):
    per questo il messaggio dice l'id, "La settimana con id 99 non esiste.".
    """
    settimana = db.get(Settimana, settimana_id)
    if settimana is None:
        raise non_trovato("settimana", settimana_id)
    return settimana


def controlla_nella_settimana(inizio: datetime, settimana: Settimana) -> None:
    """Lancia 422 TURNO_FUORI_SETTIMANA se il turno non INIZIA tra il lunedì e la domenica della settimana.

    Un turno domenica 22:00 → lunedì 02:00 va bene: conta il giorno di inizio (docs/04, regola 4).
    È un 422 e non un problema del motore: è un errore nei dati inviati (settimana sbagliata), non una regola.
    """
    if appartiene_alla_settimana(inizio, settimana.data_inizio):
        return
    domenica = settimana.data_inizio + timedelta(days=6)
    giorno_inizio = in_ora_italiana(inizio).date()
    raise ErroreApp(
        422,
        "TURNO_FUORI_SETTIMANA",
        f"Il turno inizia il {giorno_inizio:%d/%m/%Y}, fuori dalla settimana "
        f"dal {settimana.data_inizio:%d/%m} al {domenica:%d/%m}.",
        {"settimana_id": settimana.id, "data_inizio": settimana.data_inizio.isoformat(),
         "inizio_turno": in_ora_italiana(inizio).isoformat(timespec="minutes")},
    )


def controlla_prima_di_salvare(db: Session, settimana: Settimana, candidato: Turno, dipendente: Dipendente | None) -> None:
    """Fa controllare al motore il turno con i valori FINALI; se ci sono bloccanti lancia 409 TURNO_NON_VALIDO.

    `candidato` è un oggetto Turno costruito in memoria e NON aggiunto alla sessione del DB: anche se qualcosa
    va storto, SQLAlchemy non lo scriverà mai. Nel PATCH ha lo stesso id del turno salvato, così il motore
    lo riconosce tra gli "altri turni" e non lo considera in conflitto con sé stesso.
    """
    controlla_nella_settimana(candidato.inizio, settimana)

    # I turni della settimana più quelli a cavallo (±8 ore, docs/04 punto 5): servono per le sovrapposizioni.
    dati = carica_dati_settimana(db, settimana)
    if dipendente is None:
        altri_turni, indisponibilita = [], []
    else:
        altri_turni = [t for t in dati.turni if t.dipendente_id == dipendente.id]
        indisponibilita = list(dipendente.indisponibilita)

    problemi_bloccanti = bloccanti(controlla_turno(candidato, dipendente, altri_turni, indisponibilita))
    if problemi_bloccanti:
        # I messaggi del motore sono già frasi complete: le mettiamo una dopo l'altra.
        elenco = " ".join(problema.messaggio for problema in problemi_bloccanti)
        raise ErroreApp(
            409,
            "TURNO_NON_VALIDO",
            f"Il turno non può essere salvato: {elenco}",
            # Stessa forma dei problemi di GET /settimane/{data}: il frontend li mostra allo stesso modo.
            {"problemi": [ProblemaRisposta.model_validate(p).model_dump() for p in problemi_bloccanti]},
        )


def avvisi_del_turno(db: Session, turno: Turno, settimana: Settimana) -> list[Problema]:
    """Gli avvisi che riguardano il turno appena salvato (docs/04, ultimo paragrafo di "Funzioni previste").

    Si riesegue `controlla_settimana` (il turno ora è nel DB e ha il suo id) e si tengono:
    - gli avvisi del turno stesso (`turno_id` uguale): indisponibilità, turno non assegnato;
    - MONTE_ORE_SUPERATO del suo dipendente: dipende da tutti i suoi turni, quindi lo vede solo il controllo
      della settimana intera.
    COPERTURA_INSUFFICIENTE NON si include: riguarda una fascia della settimana, non il turno (quasi ogni turno
    salvato si porterebbe dietro gli stessi avvisi di copertura). Il frontend la legge da GET /settimane/{data}.
    """
    dati = carica_dati_settimana(db, settimana)
    problemi = controlla_settimana(dati.turni, dati.dipendenti, dati.indisponibilita, dati.fabbisogno,
                                   settimana.data_inizio)
    avvisi = []
    for problema in problemi:
        if problema.gravita != "avviso":
            continue
        del_turno = problema.turno_id == turno.id
        monte_ore_del_dipendente = (problema.codice == "MONTE_ORE_SUPERATO" and turno.dipendente_id is not None
                                    and problema.dipendente_id == turno.dipendente_id)
        if del_turno or monte_ore_del_dipendente:
            avvisi.append(problema)
    return avvisi


def risposta_turno_salvato(db: Session, turno: Turno, settimana: Settimana) -> TurnoConAvvisi:
    """La risposta di POST e PATCH: {"turno": ..., "avvisi": [...]}."""
    return TurnoConAvvisi.model_validate({
        "turno": turno_in_risposta(turno, settimana),
        "avvisi": avvisi_del_turno(db, turno, settimana),
    }, from_attributes=True)


def adesso() -> datetime:
    """L'istante attuale con il fuso (mai datetime.now() senza fuso). Si salva in `aggiornato_il`.

    Non usiamo `func.now()` di PostgreSQL perché restituisce l'ora di INIZIO della transazione: dentro i test
    (una transazione sola per test) creazione e modifica avrebbero lo stesso orario.
    """
    return datetime.now(timezone.utc)


# --- Rotte ---------------------------------------------------------------------------------------------


@router.post("", response_model=TurnoConAvvisi, status_code=201)
def crea_turno(
    dati: TurnoCrea, db: Session = Depends(get_db), utente: Utente = Depends(solo_responsabile)
) -> TurnoConAvvisi:
    """Crea un turno se il motore non trova problemi bloccanti (altrimenti 409 TURNO_NON_VALIDO)."""
    # 1. Esistenza (404), nell'ordine di docs/03.
    settimana = carica_settimana_per_id(db, dati.settimana_id)
    dipendente = carica_dipendente(db, dati.dipendente_id) if dati.dipendente_id is not None else None
    competenza: Competenza = carica_competenza(db, dati.competenza_id)

    # 2. Il turno in memoria con i valori della richiesta. Gli orari "senza fuso" diventano ora italiana (D07).
    #    competenza e dipendente servono al motore per scrivere i messaggi ("Mario Rossi (D001)…", "Cassa").
    turno = Turno(
        settimana_id=settimana.id,
        dipendente_id=dati.dipendente_id,
        competenza_id=competenza.id,
        inizio=in_ora_italiana(dati.inizio),
        fine=in_ora_italiana(dati.fine),
    )
    turno.competenza = competenza
    turno.dipendente = dipendente

    # 3. Il motore decide: se c'è un bloccante qui parte il 409 e la funzione si ferma.
    controlla_prima_di_salvare(db, settimana, turno, dipendente)

    # 4. Tutto ok: si salva, con chi l'ha fatto e quando.
    turno.aggiornato_da = utente.id
    turno.aggiornato_il = adesso()
    db.add(turno)
    db.commit()
    db.refresh(turno)  # rilegge l'id appena assegnato dal DB
    return risposta_turno_salvato(db, turno, settimana)


@router.get("/{turno_id}", response_model=TurnoRisposta)
def dettaglio_turno(turno_id: int, db: Session = Depends(get_db)) -> TurnoRisposta:
    """Il turno, nella stessa forma di GET /settimane/{data} (senza avvisi: quelli correnti li dà la settimana)."""
    turno = carica_turno(db, turno_id)
    return turno_in_risposta(turno, turno.settimana)


@router.patch("/{turno_id}", response_model=TurnoConAvvisi)
def modifica_turno(
    turno_id: int, dati: TurnoModifica, db: Session = Depends(get_db), utente: Utente = Depends(solo_responsabile)
) -> TurnoConAvvisi:
    """Modifica parziale. Stesse regole e stessa risposta di POST; il turno non è in conflitto con sé stesso.

    AUTOFLUSH: prima di ogni query SQLAlchemy scrive nel DB ("flush") le modifiche in sospeso degli oggetti
    della sessione. Se cambiassimo subito `turno.inizio` e poi caricassimo i turni vicini, il nuovo orario
    finirebbe nel DB prima di essere validato. Per questo il turno salvato si tocca solo alla fine, dopo il
    via libera del motore: fino ad allora i valori nuovi stanno in variabili e in un Turno "candidato" in memoria.
    """
    turno = carica_turno(db, turno_id)
    settimana = turno.settimana  # un turno non cambia settimana con PATCH (settimana_id non è accettato)

    # 1. Valori FINALI: quelli inviati, oppure quelli già salvati.
    # model_fields_set = i campi che il client ha scritto davvero nel JSON. Serve per dipendente_id:
    # {"dipendente_id": null} → il campo C'È e vale None → togliere l'assegnazione;
    # {} (campo assente)      → il campo NON c'è                → l'assegnazione resta quella salvata.
    if "dipendente_id" in dati.model_fields_set:
        dipendente_id = dati.dipendente_id
    else:
        dipendente_id = turno.dipendente_id
    competenza_id = dati.competenza_id if dati.competenza_id is not None else turno.competenza_id
    inizio = in_ora_italiana(dati.inizio) if dati.inizio is not None else turno.inizio
    fine = in_ora_italiana(dati.fine) if dati.fine is not None else turno.fine

    # 2. Esistenza (404) dei nuovi valori.
    dipendente = carica_dipendente(db, dipendente_id) if dipendente_id is not None else None
    competenza = carica_competenza(db, competenza_id)

    # 3. Il candidato: un Turno in memoria, fuori dalla sessione, con lo STESSO id di quello salvato.
    candidato = Turno(id=turno.id, settimana_id=settimana.id, dipendente_id=dipendente_id,
                      competenza_id=competenza_id, inizio=inizio, fine=fine)
    candidato.competenza = competenza
    candidato.dipendente = dipendente
    controlla_prima_di_salvare(db, settimana, candidato, dipendente)

    # 4. Via libera del motore: ora si modifica il turno salvato.
    turno.dipendente_id = dipendente_id
    turno.competenza_id = competenza_id
    turno.inizio = inizio
    turno.fine = fine
    turno.aggiornato_da = utente.id
    turno.aggiornato_il = adesso()
    db.commit()
    db.refresh(turno)  # rilegge anche le relazioni dipendente e competenza, se sono cambiate
    return risposta_turno_salvato(db, turno, settimana)


@router.delete("/{turno_id}", status_code=204)
def elimina_turno(turno_id: int, db: Session = Depends(get_db)) -> Response:
    """Elimina il turno. Nessun controllo del motore: togliere un turno non crea problemi bloccanti
    (al massimo una copertura insufficiente, che si vede in GET /settimane/{data})."""
    turno = carica_turno(db, turno_id)
    db.delete(turno)
    db.commit()
    return Response(status_code=204)
