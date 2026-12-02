"""Test delle rotte delle indisponibilità (US-05) sul database di test. Controllano il codice di errore, non il messaggio."""

from datetime import time
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Dipendente, Indisponibilita


def crea_dipendente(db: Session, matricola: str = "D010") -> Dipendente:
    """Inserisce un dipendente direttamente nel DB (senza passare dalle rotte)."""
    dipendente = Dipendente(matricola=matricola, nome="Sara", cognome="Bianchi", monte_ore=Decimal(24))
    db.add(dipendente)
    db.flush()  # manda l'INSERT al DB così il dipendente riceve l'id
    return dipendente


def crea_fascia(db: Session, dipendente: Dipendente, giorno: int, inizio: time, fine: time) -> Indisponibilita:
    fascia = Indisponibilita(dipendente_id=dipendente.id, giorno_settimana=giorno, inizio=inizio, fine=fine)
    db.add(fascia)
    db.flush()
    return fascia


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


# --- GET /dipendenti/{id}/indisponibilita --------------------------------------------------------------


def test_dipendente_senza_fasce_ha_elenco_vuoto(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.get(f"/dipendenti/{sara.id}/indisponibilita")

    assert risposta.status_code == 200
    assert risposta.json() == []


def test_elenco_ordinato_per_giorno_e_ora(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    mercoledi = crea_fascia(db, sara, 2, time(9, 0), time(12, 0))
    martedi_pomeriggio = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))
    martedi_mattina = crea_fascia(db, sara, 1, time(8, 0), time(10, 0))

    risposta = client_responsabile.get(f"/dipendenti/{sara.id}/indisponibilita")

    assert [fascia["id"] for fascia in risposta.json()] == [martedi_mattina.id, martedi_pomeriggio.id, mercoledi.id]


def test_elenco_contiene_solo_le_fasce_del_dipendente(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db, "D010")
    luca = crea_dipendente(db, "D011")
    crea_fascia(db, luca, 0, time(9, 0), time(12, 0))

    risposta = client_responsabile.get(f"/dipendenti/{sara.id}/indisponibilita")

    assert risposta.json() == []


def test_elenco_di_dipendente_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/dipendenti/999/indisponibilita")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "DIPENDENTE_NON_TROVATO"


# --- POST /dipendenti/{id}/indisponibilita -------------------------------------------------------------


def test_crea_fascia(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 1, "inizio": "14:00", "fine": "18:00"}
    )

    assert risposta.status_code == 201
    corpo = risposta.json()
    # Oggetto esattamente come in docs/03: orari "HH:MM", senza secondi.
    assert corpo == {"id": corpo["id"], "dipendente_id": sara.id, "giorno_settimana": 1, "inizio": "14:00", "fine": "18:00"}
    salvata = db.get(Indisponibilita, corpo["id"])
    assert (salvata.inizio, salvata.fine) == (time(14, 0), time(18, 0))


def test_crea_fascia_con_fine_prima_di_inizio(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 1, "inizio": "14:00", "fine": "09:00"}
    )

    assert risposta.status_code == 422
    assert risposta.json()["errore"] == {
        "codice": "ORARIO_NON_VALIDO",
        "messaggio": "L'orario di fine (09:00) deve essere successivo all'inizio (14:00).",
        "dettagli": {"inizio": "14:00", "fine": "09:00"},
    }


def test_crea_fascia_con_fine_uguale_a_inizio(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 1, "inizio": "14:00", "fine": "14:00"}
    )

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"


def test_crea_fascia_con_giorno_fuori_intervallo(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 7, "inizio": "14:00", "fine": "18:00"}
    )

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"
    assert risposta.json()["errore"]["dettagli"]["campi"][0]["campo"] == "giorno_settimana"


def test_crea_fascia_con_orario_impossibile(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 1, "inizio": "25:00", "fine": "26:00"}
    )

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_crea_fascia_con_secondi_rifiutata(client_responsabile: TestClient, db: Session) -> None:
    # Gli orari ricorrenti sono "HH:MM": "14:00:30" non è accettato.
    sara = crea_dipendente(db)

    risposta = client_responsabile.post(
        f"/dipendenti/{sara.id}/indisponibilita", json={"giorno_settimana": 1, "inizio": "14:00:30", "fine": "18:00"}
    )

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_crea_fascia_per_dipendente_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post(
        "/dipendenti/999/indisponibilita", json={"giorno_settimana": 1, "inizio": "14:00", "fine": "18:00"}
    )

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "DIPENDENTE_NON_TROVATO"


# --- PATCH /indisponibilita/{id} -----------------------------------------------------------------------


def test_modifica_parziale_cambia_solo_i_campi_inviati(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"fine": "19:30"})

    assert risposta.status_code == 200
    assert risposta.json() == {
        "id": fascia.id, "dipendente_id": sara.id, "giorno_settimana": 1, "inizio": "14:00", "fine": "19:30"
    }


def test_modifica_giorno(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"giorno_settimana": 6})

    assert risposta.status_code == 200
    assert risposta.json()["giorno_settimana"] == 6
    assert db.get(Indisponibilita, fascia.id).giorno_settimana == 6


def test_modifica_con_sola_fine_prima_dell_inizio_salvato(client_responsabile: TestClient, db: Session) -> None:
    # Invio solo "fine": il controllo usa l'inizio già salvato (14:00), quindi 14:00–10:00 è rifiutata.
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"fine": "10:00"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"
    assert db.get(Indisponibilita, fascia.id).fine == time(18, 0)  # niente è stato salvato


def test_modifica_con_inizio_e_fine_invertiti(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"inizio": "12:00", "fine": "11:00"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"


def test_modifica_che_sposta_entrambi_gli_orari(client_responsabile: TestClient, db: Session) -> None:
    # Spostare la fascia "in avanti" (nuovo inizio dopo la vecchia fine) è valido se confronto i valori finali.
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(8, 0), time(10, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"inizio": "15:00", "fine": "17:00"})

    assert risposta.status_code == 200
    assert (risposta.json()["inizio"], risposta.json()["fine"]) == ("15:00", "17:00")


def test_modifica_con_giorno_fuori_intervallo(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/indisponibilita/{fascia.id}", json={"giorno_settimana": -1})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_modifica_fascia_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.patch("/indisponibilita/999", json={"fine": "19:00"})

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "INDISPONIBILITA_NON_TROVATA"


# --- DELETE /indisponibilita/{id} ----------------------------------------------------------------------


def test_elimina_fascia(client_responsabile: TestClient, db: Session) -> None:
    sara = crea_dipendente(db)
    fascia = crea_fascia(db, sara, 1, time(14, 0), time(18, 0))
    fascia_id = fascia.id

    risposta = client_responsabile.delete(f"/indisponibilita/{fascia_id}")

    assert risposta.status_code == 204
    assert db.get(Indisponibilita, fascia_id) is None


def test_elimina_fascia_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.delete("/indisponibilita/999")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "INDISPONIBILITA_NON_TROVATA"
