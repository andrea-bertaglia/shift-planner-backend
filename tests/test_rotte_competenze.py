"""Test delle rotte /competenze (US-04) sul database di test. Controllano il codice di errore, non il messaggio."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Fabbisogno, Settimana, Turno

ROMA = ZoneInfo("Europe/Rome")


def crea_competenza(db: Session, nome: str) -> Competenza:
    """Inserisce una competenza direttamente nel DB (senza passare dalle rotte)."""
    competenza = Competenza(nome=nome)
    db.add(competenza)
    db.flush()  # manda l'INSERT al DB così la competenza riceve l'id
    return competenza


def test_elenco_vuoto(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/competenze")

    assert risposta.status_code == 200
    assert risposta.json() == []


def test_elenco_in_ordine_alfabetico(client_responsabile: TestClient, db: Session) -> None:
    sala = crea_competenza(db, "Sala")
    cassa = crea_competenza(db, "Cassa")

    risposta = client_responsabile.get("/competenze")

    assert risposta.json() == [{"id": cassa.id, "nome": "Cassa"}, {"id": sala.id, "nome": "Sala"}]


def test_crea_competenza(client_responsabile: TestClient, db: Session) -> None:
    risposta = client_responsabile.post("/competenze", json={"nome": "  Cucina "})

    assert risposta.status_code == 201
    corpo = risposta.json()
    assert corpo["nome"] == "Cucina"  # gli spazi ai bordi vengono tolti
    assert db.get(Competenza, corpo["id"]).nome == "Cucina"


def test_crea_competenza_duplicata(client_responsabile: TestClient, db: Session) -> None:
    crea_competenza(db, "Cassa")

    risposta = client_responsabile.post("/competenze", json={"nome": "Cassa"})

    assert risposta.status_code == 409
    assert risposta.json()["errore"]["codice"] == "COMPETENZA_GIA_ESISTENTE"


def test_crea_competenza_duplicata_con_maiuscole_diverse(client_responsabile: TestClient, db: Session) -> None:
    crea_competenza(db, "Cassa")

    risposta = client_responsabile.post("/competenze", json={"nome": "cassa"})

    assert risposta.status_code == 409
    assert risposta.json()["errore"]["codice"] == "COMPETENZA_GIA_ESISTENTE"


def test_nome_vuoto_rifiutato_con_422(client_responsabile: TestClient) -> None:
    for nome in ["", "   "]:
        risposta = client_responsabile.post("/competenze", json={"nome": nome})

        assert risposta.status_code == 422
        errore = risposta.json()["errore"]
        assert errore["codice"] == "DATI_NON_VALIDI"
        assert errore["dettagli"]["campi"][0]["campo"] == "nome"


def test_modifica_competenza(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.patch(f"/competenze/{cucina.id}", json={"nome": "Cucina calda"})

    assert risposta.status_code == 200
    assert risposta.json() == {"id": cucina.id, "nome": "Cucina calda"}


def test_modifica_solo_maiuscole_della_stessa_competenza(client_responsabile: TestClient, db: Session) -> None:
    cassa = crea_competenza(db, "cassa")

    risposta = client_responsabile.patch(f"/competenze/{cassa.id}", json={"nome": "Cassa"})

    assert risposta.status_code == 200
    assert risposta.json()["nome"] == "Cassa"


def test_modifica_con_nome_di_altra_competenza(client_responsabile: TestClient, db: Session) -> None:
    crea_competenza(db, "Cassa")
    sala = crea_competenza(db, "Sala")

    risposta = client_responsabile.patch(f"/competenze/{sala.id}", json={"nome": "CASSA"})

    assert risposta.status_code == 409
    assert risposta.json()["errore"]["codice"] == "COMPETENZA_GIA_ESISTENTE"


def test_modifica_con_nome_vuoto_rifiutata_con_422(client_responsabile: TestClient, db: Session) -> None:
    sala = crea_competenza(db, "Sala")

    risposta = client_responsabile.patch(f"/competenze/{sala.id}", json={"nome": ""})

    assert risposta.status_code == 422
    assert risposta.json()["errore"]["codice"] == "DATI_NON_VALIDI"


def test_competenza_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    modifica = client_responsabile.patch("/competenze/999", json={"nome": "Bar"})
    eliminazione = client_responsabile.delete("/competenze/999")

    for risposta in [modifica, eliminazione]:
        assert risposta.status_code == 404
        assert risposta.json()["errore"]["codice"] == "COMPETENZA_NON_TROVATA"


def test_elimina_competenza_non_usata(client_responsabile: TestClient, db: Session) -> None:
    bar = crea_competenza(db, "Bar")
    bar_id = bar.id

    risposta = client_responsabile.delete(f"/competenze/{bar_id}")

    assert risposta.status_code == 204
    assert risposta.content == b""
    assert db.get(Competenza, bar_id) is None


def test_elimina_competenza_in_uso_risponde_409_con_i_conteggi(client_responsabile: TestClient, db: Session) -> None:
    cassa = crea_competenza(db, "Cassa")
    # 2 dipendenti sanno fare cassa
    for matricola in ["D001", "D002"]:
        db.add(
            Dipendente(matricola=matricola, nome="Nome", cognome=matricola, monte_ore=Decimal(20), competenze=[cassa])
        )
    # 3 turni di cassa (uno da assegnare: conta lo stesso)
    settimana = Settimana(data_inizio=date(2026, 12, 7))
    db.add(settimana)
    for giorno in [7, 8, 9]:
        db.add(
            Turno(
                settimana=settimana,
                competenza=cassa,
                inizio=datetime(2026, 12, giorno, 9, tzinfo=ROMA),
                fine=datetime(2026, 12, giorno, 14, tzinfo=ROMA),
            )
        )
    # 1 riga di fabbisogno per cassa
    db.add(Fabbisogno(competenza=cassa, giorno_settimana=0, inizio=time(12), fine=time(15), minimo=1))
    db.flush()

    risposta = client_responsabile.delete(f"/competenze/{cassa.id}")

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "COMPETENZA_IN_USO"
    assert errore["dettagli"] == {"dipendenti": 2, "turni": 3, "fabbisogno": 1}
    assert db.get(Competenza, cassa.id) is not None  # non è stata eliminata
