"""Test delle rotte delle settimane (T14): GET/POST /settimane e GET /settimane/{data_inizio}.

Usano il database shift_planner_test (fixture di conftest.py) e il client del responsabile.
"""

from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Fabbisogno, Settimana, Turno, Utente
from app.sicurezza import crea_token
from app.servizi.tempo import ROMA
from seed import lunedi_corrente, popola
from tests.conftest import intestazione

LUNEDI = date(2026, 12, 7)


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


def alle(giorno: int, ora: int, minuti: int = 0) -> datetime:
    """Un istante di dicembre 2026 in ora italiana, es. alle(7, 9) = lunedì 07/12/2026 09:00+01:00."""
    return datetime(2026, 12, giorno, ora, minuti, tzinfo=ROMA)


@pytest.fixture
def cassa(db: Session) -> Competenza:
    competenza = Competenza(nome="Cassa")
    db.add(competenza)
    db.commit()
    return competenza


@pytest.fixture
def mario(db: Session, cassa: Competenza) -> Dipendente:
    dipendente = Dipendente(matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal(40), competenze=[cassa])
    db.add(dipendente)
    db.commit()
    return dipendente


def crea_settimana(db: Session, data_inizio: date, **campi) -> Settimana:
    settimana = Settimana(data_inizio=data_inizio, **campi)
    db.add(settimana)
    db.commit()
    return settimana


def crea_turno(db: Session, settimana: Settimana, competenza: Competenza, inizio: datetime, fine: datetime,
               dipendente: Dipendente | None = None, **campi) -> Turno:
    turno = Turno(settimana=settimana, competenza=competenza, dipendente=dipendente, inizio=inizio, fine=fine, **campi)
    db.add(turno)
    db.commit()
    return turno


# --- GET /settimane e POST /settimane ---------------------------------------------------------------


def test_elenco_settimane_piu_recenti_prima(client_responsabile: TestClient, db: Session) -> None:
    crea_settimana(db, date(2026, 11, 30))
    crea_settimana(db, date(2026, 12, 14))
    crea_settimana(db, LUNEDI)

    risposta = client_responsabile.get("/settimane")

    assert risposta.status_code == 200
    assert [s["data_inizio"] for s in risposta.json()] == ["2026-12-14", "2026-12-07", "2026-11-30"]


def test_crea_settimana_in_bozza(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post("/settimane", json={"data_inizio": "2026-12-07"})

    assert risposta.status_code == 201
    corpo = risposta.json()
    assert set(corpo) == {"id", "data_inizio", "stato", "pubblicata_il"}
    assert corpo["data_inizio"] == "2026-12-07"
    assert corpo["stato"] == "bozza"
    assert corpo["pubblicata_il"] is None


def test_crea_settimana_di_mercoledi_risponde_data_non_lunedi(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post("/settimane", json={"data_inizio": "2026-12-09"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATA_NON_LUNEDI"
    assert "mercoledì" in risposta.json()["errore"]["messaggio"]


def test_crea_settimana_due_volte_risponde_gia_esistente(client_responsabile: TestClient) -> None:
    client_responsabile.post("/settimane", json={"data_inizio": "2026-12-07"})

    risposta = client_responsabile.post("/settimane", json={"data_inizio": "2026-12-07"})

    assert risposta.status_code == 409
    assert codice_errore(risposta) == "SETTIMANA_GIA_ESISTENTE"


def test_crea_settimana_con_data_malformata_risponde_dati_non_validi(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post("/settimane", json={"data_inizio": "7 dicembre"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


# --- GET /settimane/{data_inizio} -------------------------------------------------------------------


def test_settimana_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/settimane/2026-12-07")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "SETTIMANA_NON_TROVATA"
    assert risposta.json()["errore"]["messaggio"] == "La settimana del 07/12/2026 non è ancora stata creata."


def test_dettaglio_con_data_non_lunedi_risponde_422(client_responsabile: TestClient) -> None:
    # Una settimana che inizia di mercoledì non può esistere: meglio dirlo che rispondere "non trovata".
    risposta = client_responsabile.get("/settimane/2026-12-09")

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATA_NON_LUNEDI"


def test_dettaglio_settimana_vuota(client_responsabile: TestClient, db: Session) -> None:
    crea_settimana(db, LUNEDI)

    corpo = client_responsabile.get("/settimane/2026-12-07").json()

    assert corpo["turni"] == []
    assert corpo["problemi"] == []
    assert corpo["copertura"] == []


def test_dettaglio_ha_la_forma_di_docs_03(
    client_responsabile: TestClient, db: Session, cassa: Competenza, mario: Dipendente
) -> None:
    settimana = crea_settimana(db, LUNEDI)
    # 6 turni da 7,5 ore = 45 ore su 40: genera MONTE_ORE_SUPERATO, così "problemi" non è vuoto.
    for giorno in range(7, 13):
        crea_turno(db, settimana, cassa, alle(giorno, 9), alle(giorno, 16, 30), mario)
    db.add(Fabbisogno(competenza=cassa, giorno_settimana=0, inizio=alle(7, 12).time(), fine=alle(7, 13).time(), minimo=2))
    db.commit()

    risposta = client_responsabile.get("/settimane/2026-12-07")

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert set(corpo) == {"settimana", "turni", "problemi", "riepilogo_ore", "copertura"}
    assert corpo["settimana"] == {"id": settimana.id, "data_inizio": "2026-12-07", "stato": "bozza", "pubblicata_il": None}

    turno = corpo["turni"][0]
    assert set(turno) == {"id", "settimana_id", "inizio", "fine", "dipendente", "competenza",
                          "aggiornato_il", "modificato_dopo_pubblicazione"}
    assert turno["settimana_id"] == settimana.id
    # D07: date-ora con il fuso italiano (+01:00 d'inverno), non in UTC
    assert turno["inizio"] == "2026-12-07T09:00:00+01:00"
    assert turno["fine"] == "2026-12-07T16:30:00+01:00"
    assert turno["aggiornato_il"].endswith("+01:00")
    assert turno["dipendente"] == {"id": mario.id, "matricola": "D001", "nome": "Mario", "cognome": "Rossi"}
    assert turno["competenza"] == {"id": cassa.id, "nome": "Cassa"}
    assert turno["modificato_dopo_pubblicazione"] is False

    assert [p["codice"] for p in corpo["problemi"]] == ["MONTE_ORE_SUPERATO", "COPERTURA_INSUFFICIENTE"]
    assert set(corpo["problemi"][0]) == {"codice", "gravita", "messaggio", "turno_id", "dipendente_id", "dettagli"}

    # Ore come numeri JSON (45), non testi ("45.00")
    assert corpo["riepilogo_ore"] == [{
        "dipendente_id": mario.id, "matricola": "D001", "nome_completo": "Mario Rossi",
        "ore_pianificate": 45, "monte_ore": 40, "differenza": 5,
    }]
    assert isinstance(corpo["riepilogo_ore"][0]["ore_pianificate"], int)

    # Fabbisogno 12:00–13:00 → due slot da 30 minuti, orari "HH:MM"
    assert corpo["copertura"][0] == {
        "giorno_settimana": 0, "data": "2026-12-07", "inizio": "12:00", "fine": "12:30",
        "competenza": {"id": cassa.id, "nome": "Cassa"}, "minimo": 2, "presenti": 1, "scoperta": True,
    }
    assert len(corpo["copertura"]) == 2


def test_ore_con_mezz_ora_sono_numeri_decimali(
    client_responsabile: TestClient, db: Session, cassa: Competenza, mario: Dipendente
) -> None:
    settimana = crea_settimana(db, LUNEDI)
    crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 16, 30), mario)

    riga = client_responsabile.get("/settimane/2026-12-07").json()["riepilogo_ore"][0]

    assert riga["ore_pianificate"] == 7.5
    assert riga["differenza"] == -32.5


def test_turno_non_assegnato_ha_dipendente_null(client_responsabile: TestClient, db: Session, cassa: Competenza) -> None:
    settimana = crea_settimana(db, LUNEDI)
    crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14))

    corpo = client_responsabile.get("/settimane/2026-12-07").json()

    assert corpo["turni"][0]["dipendente"] is None
    assert [p["codice"] for p in corpo["problemi"]] == ["TURNO_NON_ASSEGNATO"]


def test_turno_di_un_altra_settimana_conta_nei_problemi_ma_non_nei_turni(
    client_responsabile: TestClient, db: Session, cassa: Competenza, mario: Dipendente
) -> None:
    precedente = crea_settimana(db, date(2026, 11, 30))
    settimana = crea_settimana(db, LUNEDI)
    # Domenica 06/12 22:00 → lunedì 07/12 02:00: appartiene alla settimana precedente (inizia lì)
    notturno = crea_turno(db, precedente, cassa, alle(6, 22), alle(7, 2), mario)
    # Lunedì 07/12 01:00 → 05:00: si sovrappone al turno notturno
    mattina = crea_turno(db, settimana, cassa, alle(7, 1), alle(7, 5), mario)

    corpo = client_responsabile.get("/settimane/2026-12-07").json()

    assert [t["id"] for t in corpo["turni"]] == [mattina.id]
    sovrapposti = [p for p in corpo["problemi"] if p["codice"] == "TURNO_SOVRAPPOSTO"]
    assert len(sovrapposti) == 1
    assert sovrapposti[0]["turno_id"] == mattina.id
    assert sovrapposti[0]["dettagli"]["turno_in_conflitto_id"] == notturno.id
    # Le 4 ore del notturno contano per la settimana precedente, non per questa
    assert corpo["riepilogo_ore"][0]["ore_pianificate"] == 4


def test_turno_lontano_di_un_altra_settimana_non_viene_caricato(
    client_responsabile: TestClient, db: Session, cassa: Competenza, mario: Dipendente
) -> None:
    precedente = crea_settimana(db, date(2026, 11, 30))
    settimana = crea_settimana(db, LUNEDI)
    crea_turno(db, precedente, cassa, alle(6, 9), alle(6, 14), mario)  # domenica mattina: oltre le 8 ore
    crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    corpo = client_responsabile.get("/settimane/2026-12-07").json()

    assert len(corpo["turni"]) == 1
    assert corpo["problemi"] == []


def test_modificato_dopo_pubblicazione(
    client_responsabile: TestClient, db: Session, cassa: Competenza, mario: Dipendente
) -> None:
    settimana = crea_settimana(db, LUNEDI, stato="pubblicata", pubblicata_il=alle(5, 18))
    prima = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario, aggiornato_il=alle(5, 17))
    dopo = crea_turno(db, settimana, cassa, alle(8, 9), alle(8, 14), mario, aggiornato_il=alle(9, 10, 31))

    corpo = client_responsabile.get("/settimane/2026-12-07").json()

    assert corpo["settimana"]["stato"] == "pubblicata"
    assert corpo["settimana"]["pubblicata_il"] == "2026-12-05T18:00:00+01:00"
    modificati = {t["id"]: t["modificato_dopo_pubblicazione"] for t in corpo["turni"]}
    assert modificati == {prima.id: False, dopo.id: True}
    assert corpo["turni"][1]["aggiornato_il"] == "2026-12-09T10:31:00+01:00"


# --- Integrazione con il seed ------------------------------------------------------------------------


def test_settimana_demo_del_seed(client: TestClient, db: Session) -> None:
    """La settimana demo ha 42 turni e ESATTAMENTE i 4 problemi voluti dal seed."""
    popola(db)  # svuota anche la tabella utenti: usiamo il token del responsabile creato dal seed
    responsabile = db.scalars(select(Utente).where(Utente.ruolo_accesso == "responsabile")).one()
    token = crea_token(responsabile.id, responsabile.ruolo_accesso)

    risposta = client.get(f"/settimane/{lunedi_corrente().isoformat()}", headers=intestazione(token))

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert len(corpo["turni"]) == 42
    assert sorted(p["codice"] for p in corpo["problemi"]) == sorted([
        "DIPENDENTE_INDISPONIBILE", "MONTE_ORE_SUPERATO", "TURNO_NON_ASSEGNATO", "COPERTURA_INSUFFICIENTE",
    ])

    d001 = next(riga for riga in corpo["riepilogo_ore"] if riga["matricola"] == "D001")
    assert d001["ore_pianificate"] == 45
    assert d001["differenza"] == 5

    domenica_cucina_scoperta = [
        slot for slot in corpo["copertura"]
        if slot["giorno_settimana"] == 6 and slot["competenza"]["nome"] == "Cucina"
        and slot["inizio"] < "15:00" and slot["scoperta"]
    ]
    assert domenica_cucina_scoperta
