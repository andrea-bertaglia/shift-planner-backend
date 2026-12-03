"""Test di GET /me/turni (T24, US-14): il dipendente vede solo i propri turni delle settimane pubblicate."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Settimana, Turno, Utente
from app.servizi.tempo import ROMA

DA_LUNEDI_7 = "/me/turni?da=2026-12-07"


def alle(giorno: int, ora: int, minuti: int = 0) -> datetime:
    """Un istante di dicembre 2026 in ora italiana, es. alle(7, 9) = lunedì 07/12/2026 09:00."""
    return datetime(2026, 12, giorno, ora, minuti, tzinfo=ROMA)


PUBBLICATA_IL = alle(5, 18)


@pytest.fixture
def mario(utente_dipendente: Utente) -> Dipendente:
    """Il dipendente collegato: quello del token di `client_dipendente`."""
    return utente_dipendente.dipendente


@pytest.fixture
def cassa(db: Session) -> Competenza:
    competenza = Competenza(nome="Cassa")
    db.add(competenza)
    db.commit()
    return competenza


@pytest.fixture
def settimana(db: Session) -> Settimana:
    """La settimana del 07/12/2026, pubblicata."""
    return crea_settimana(db, date(2026, 12, 7))


def crea_settimana(db: Session, lunedi: date, stato: str = "pubblicata") -> Settimana:
    settimana = Settimana(data_inizio=lunedi, stato=stato,
                          pubblicata_il=PUBBLICATA_IL if stato == "pubblicata" else None)
    db.add(settimana)
    db.commit()
    return settimana


def crea_turno(db: Session, settimana: Settimana, competenza: Competenza, dipendente: Dipendente | None,
               inizio: datetime, aggiornato_il: datetime = PUBBLICATA_IL) -> Turno:
    """Un turno di 4 ore, di base NON modificato dopo la pubblicazione."""
    turno = Turno(settimana=settimana, competenza=competenza, dipendente=dipendente,
                  inizio=inizio, fine=inizio + timedelta(hours=4), aggiornato_il=aggiornato_il)
    db.add(turno)
    db.commit()
    return turno


def ids(client: TestClient, percorso: str) -> list[int]:
    """Gli id dei turni ricevuti, nell'ordine della risposta."""
    risposta = client.get(percorso)
    assert risposta.status_code == 200
    return [turno["id"] for turno in risposta.json()]


# --- Quali turni si vedono -------------------------------------------------------------------------------


def test_vedo_solo_i_miei_turni(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    giulia = Dipendente(matricola="D002", nome="Giulia", cognome="Bianchi", monte_ore=Decimal(30))
    mio = crea_turno(db, settimana, cassa, mario, alle(7, 9))
    crea_turno(db, settimana, cassa, giulia, alle(7, 9))
    crea_turno(db, settimana, cassa, None, alle(7, 9))  # da assegnare: non è di nessuno

    assert ids(client_dipendente, DA_LUNEDI_7) == [mio.id]
    # Un parametro in più viene ignorato: il dipendente si prende solo dal token.
    assert ids(client_dipendente, f"{DA_LUNEDI_7}&dipendente_id={giulia.id}") == [mio.id]


def test_i_turni_in_bozza_non_si_vedono(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    bozza = crea_settimana(db, date(2026, 12, 14), stato="bozza")
    pubblicato = crea_turno(db, settimana, cassa, mario, alle(7, 9))
    crea_turno(db, bozza, cassa, mario, alle(14, 9))

    assert ids(client_dipendente, DA_LUNEDI_7) == [pubblicato.id]


def test_nessun_turno_lista_vuota(client_dipendente: TestClient) -> None:
    risposta = client_dipendente.get("/me/turni")

    assert risposta.status_code == 200
    assert risposta.json() == []


def test_turni_in_ordine_di_inizio(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    dopo = crea_settimana(db, date(2026, 12, 14))
    # Creati apposta in disordine.
    terzo = crea_turno(db, dopo, cassa, mario, alle(14, 9))
    secondo = crea_turno(db, settimana, cassa, mario, alle(7, 18))
    primo = crea_turno(db, settimana, cassa, mario, alle(7, 9))

    assert ids(client_dipendente, DA_LUNEDI_7) == [primo.id, secondo.id, terzo.id]


# --- Il filtro `da` ----------------------------------------------------------------------------------------


def test_da_conta_il_giorno_in_ora_italiana(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    crea_turno(db, settimana, cassa, mario, alle(8, 19, 30))
    # 00:30 del 9 in Italia sono le 23:30 dell'8 in UTC: conta il giorno italiano, quindi il turno c'è.
    di_notte = crea_turno(db, settimana, cassa, mario, alle(9, 0, 30))

    assert ids(client_dipendente, "/me/turni?da=2026-12-09") == [di_notte.id]


def test_turno_a_cavallo_della_domenica_conta_il_giorno_di_inizio(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    notturno = crea_turno(db, settimana, cassa, mario, alle(13, 22))  # domenica 22:00 → lunedì 02:00

    assert ids(client_dipendente, "/me/turni?da=2026-12-13") == [notturno.id]
    assert ids(client_dipendente, "/me/turni?da=2026-12-14") == []


@pytest.mark.parametrize(("adesso", "giorni_visti"), [
    (datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc), [7, 14]),  # mercoledì: si parte da lunedì 7
    (datetime(2026, 12, 13, 22, 30, tzinfo=timezone.utc), [7, 14]),  # domenica 23:30 in Italia: ancora il 7
    (datetime(2026, 12, 13, 23, 30, tzinfo=timezone.utc), [14]),  # in Italia è già lunedì 14, 00:30
])
def test_senza_da_si_parte_dal_lunedi_corrente(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente,
    monkeypatch: pytest.MonkeyPatch, adesso: datetime, giorni_visti: list[int],
) -> None:
    # monkeypatch sostituisce `adesso` solo per questo test: così il risultato non dipende dal giorno in cui gira.
    monkeypatch.setattr("app.rotte.autenticazione.adesso", lambda: adesso)
    prima = crea_settimana(db, date(2026, 11, 30))
    dopo = crea_settimana(db, date(2026, 12, 14))
    crea_turno(db, prima, cassa, mario, alle(6, 22))  # finisce lunedì 7 alle 02:00, ma inizia domenica 6
    turni = {7: crea_turno(db, settimana, cassa, mario, alle(7, 0)), 14: crea_turno(db, dopo, cassa, mario, alle(14, 0))}

    assert ids(client_dipendente, "/me/turni") == [turni[giorno].id for giorno in giorni_visti]


@pytest.mark.parametrize("da", ["ieri", "07/12/2026", "2026-02-30"])
def test_da_malformato_risponde_422(client_dipendente: TestClient, da: str) -> None:
    risposta = client_dipendente.get("/me/turni", params={"da": da})

    assert risposta.status_code == 422
    assert risposta.json()["errore"]["codice"] == "DATI_NON_VALIDI"


@pytest.mark.parametrize("da", ["0001-01-01", "9999-12-31"])
def test_da_con_date_estreme_non_da_errore(client_dipendente: TestClient, da: str) -> None:
    assert ids(client_dipendente, f"/me/turni?da={da}") == []


# --- Forma della risposta ------------------------------------------------------------------------------------


def test_forma_esatta_della_risposta(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    """Come l'esempio di docs/03: un turno modificato dopo la pubblicazione, con il fuso italiano."""
    turno = crea_turno(db, settimana, cassa, mario, alle(7, 9), aggiornato_il=alle(9, 10, 31))
    db.expire_all()  # così la rotta rilegge le date dal database, che le restituisce in UTC

    assert client_dipendente.get(DA_LUNEDI_7).json() == [{
        "id": turno.id,
        "inizio": "2026-12-07T09:00:00+01:00",
        "fine": "2026-12-07T13:00:00+01:00",
        "competenza": {"id": cassa.id, "nome": "Cassa"},
        "modificato_dopo_pubblicazione": True,
        "aggiornato_il": "2026-12-09T10:31:00+01:00",
    }]


def test_turno_non_modificato_dopo_la_pubblicazione(
    client_dipendente: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    crea_turno(db, settimana, cassa, mario, alle(7, 9), aggiornato_il=alle(4, 12))

    assert client_dipendente.get(DA_LUNEDI_7).json()[0]["modificato_dopo_pubblicazione"] is False


# --- Permessi --------------------------------------------------------------------------------------------------


def test_senza_token_risponde_401(client: TestClient) -> None:
    risposta = client.get("/me/turni")

    assert risposta.status_code == 401
    assert risposta.json()["errore"]["codice"] == "NON_AUTENTICATO"


def test_responsabile_risponde_403(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/me/turni")

    assert risposta.status_code == 403
    assert risposta.json()["errore"]["codice"] == "PERMESSO_NEGATO"
