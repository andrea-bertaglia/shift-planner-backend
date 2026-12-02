"""Test delle rotte del fabbisogno (US-06) sul database di test. Controllano il codice di errore, non il messaggio
(tranne un caso, per verificare che FABBISOGNO_SOVRAPPOSTO dica competenza, giorno e orari veri)."""

from datetime import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Competenza, Fabbisogno


def crea_competenza(db: Session, nome: str) -> Competenza:
    """Inserisce una competenza direttamente nel DB (senza passare dalle rotte)."""
    competenza = Competenza(nome=nome)
    db.add(competenza)
    db.flush()  # manda l'INSERT al DB così la competenza riceve l'id
    return competenza


def crea_riga(
    db: Session, competenza: Competenza, giorno: int, inizio: time, fine: time, minimo: int = 1
) -> Fabbisogno:
    riga = Fabbisogno(competenza_id=competenza.id, giorno_settimana=giorno, inizio=inizio, fine=fine, minimo=minimo)
    db.add(riga)
    db.flush()
    return riga


def dati_riga(competenza: Competenza, **altri) -> dict:
    """Corpo valido per POST /fabbisogno (Cucina lunedì 12:00–15:00, minimo 2); `altri` sovrascrive i campi."""
    dati = {"giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza_id": competenza.id, "minimo": 2}
    dati.update(altri)
    return dati


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


# --- GET /fabbisogno -----------------------------------------------------------------------------------


def test_elenco_vuoto(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/fabbisogno")

    assert risposta.status_code == 200
    assert risposta.json() == []


def test_elenco_ordinato_per_giorno_inizio_e_competenza(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    cassa = crea_competenza(db, "Cassa")
    martedi = crea_riga(db, cassa, 1, time(12, 0), time(15, 0))
    lunedi_cena = crea_riga(db, cassa, 0, time(19, 0), time(23, 0))
    lunedi_pranzo_cucina = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))
    lunedi_pranzo_cassa = crea_riga(db, cassa, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.get("/fabbisogno")

    assert [riga["id"] for riga in risposta.json()] == [
        lunedi_pranzo_cassa.id,  # stesso giorno e orario di Cucina: "Cassa" viene prima in ordine alfabetico
        lunedi_pranzo_cucina.id,
        lunedi_cena.id,
        martedi.id,
    ]


def test_elenco_filtrato_per_giorno(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    lunedi = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))
    crea_riga(db, cucina, 1, time(12, 0), time(15, 0))

    risposta = client_responsabile.get("/fabbisogno", params={"giorno_settimana": 0})

    assert [riga["id"] for riga in risposta.json()] == [lunedi.id]


def test_filtro_con_giorno_fuori_intervallo(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/fabbisogno", params={"giorno_settimana": 7})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


# --- POST /fabbisogno ----------------------------------------------------------------------------------


def test_crea_riga(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina))

    assert risposta.status_code == 201
    corpo = risposta.json()
    # Forma esatta di docs/03: orari "HH:MM" e competenza come oggetto annidato.
    assert corpo == {
        "id": corpo["id"],
        "giorno_settimana": 0,
        "inizio": "12:00",
        "fine": "15:00",
        "competenza": {"id": cucina.id, "nome": "Cucina"},
        "minimo": 2,
    }
    assert db.get(Fabbisogno, corpo["id"]) is not None


def test_crea_riga_con_minimo_zero(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, minimo=0))

    assert risposta.status_code == 201


def test_crea_riga_sovrapposta(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    esistente = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="14:00", fine="16:00"))

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "FABBISOGNO_SOVRAPPOSTO"
    # Il messaggio parla della riga GIÀ ESISTENTE, con nome, giorno e orari veri.
    assert errore["messaggio"] == "Esiste già un fabbisogno per Cucina il lunedì dalle 12:00 alle 15:00."
    assert errore["dettagli"]["fabbisogno_id"] == esistente.id


def test_sovrapposto_di_domenica_usa_l_articolo_femminile(client_responsabile: TestClient, db: Session) -> None:
    # Eccezione alla regola "si controlla il codice, non il testo": qui verifichiamo proprio il testo ("la domenica").
    cucina = crea_competenza(db, "Cucina")
    crea_riga(db, cucina, 6, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, giorno_settimana=6, inizio="14:00"))

    assert codice_errore(risposta) == "FABBISOGNO_SOVRAPPOSTO"
    assert "la domenica" in risposta.json()["errore"]["messaggio"]


def test_crea_riga_contenuta_in_una_esistente(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="13:00", fine="14:00"))

    assert codice_errore(risposta) == "FABBISOGNO_SOVRAPPOSTO"


def test_crea_riga_adiacente_e_permessa(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="15:00", fine="18:00"))

    assert risposta.status_code == 201


def test_stessa_fascia_con_competenza_diversa_e_permessa(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    sala = crea_competenza(db, "Sala")
    crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(sala))

    assert risposta.status_code == 201


def test_stesso_orario_in_giorno_diverso_e_permesso(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, giorno_settimana=1))

    assert risposta.status_code == 201


def test_crea_riga_con_fine_prima_di_inizio(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="15:00", fine="12:00"))

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"


def test_crea_riga_con_fine_uguale_a_inizio(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="12:00", fine="12:00"))

    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"


def test_crea_riga_con_minimo_negativo(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, minimo=-1))

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_crea_riga_con_giorno_fuori_intervallo(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, giorno_settimana=7))

    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_crea_riga_con_orario_malformato(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post("/fabbisogno", json=dati_riga(cucina, inizio="25:00"))

    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_crea_riga_con_competenza_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post(
        "/fabbisogno", json={"giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza_id": 999, "minimo": 1}
    )

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "COMPETENZA_NON_TROVATA"


# --- PATCH /fabbisogno/{id} ----------------------------------------------------------------------------


def test_modifica_parziale_cambia_solo_i_campi_inviati(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0), minimo=1)

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"minimo": 3})

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert corpo["minimo"] == 3
    assert (corpo["giorno_settimana"], corpo["inizio"], corpo["fine"]) == (0, "12:00", "15:00")


def test_modifica_allarga_la_fascia_senza_conflitto_con_se_stessa(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"fine": "16:00"})

    assert risposta.status_code == 200
    assert risposta.json()["fine"] == "16:00"


def test_modifica_cambia_competenza(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    sala = crea_competenza(db, "Sala")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"competenza_id": sala.id})

    assert risposta.json()["competenza"] == {"id": sala.id, "nome": "Sala"}


def test_modifica_che_crea_sovrapposizione(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    pranzo = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))
    pomeriggio = crea_riga(db, cucina, 0, time(15, 0), time(18, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{pomeriggio.id}", json={"inizio": "14:00"})

    assert risposta.status_code == 409
    assert codice_errore(risposta) == "FABBISOGNO_SOVRAPPOSTO"
    assert risposta.json()["errore"]["dettagli"]["fabbisogno_id"] == pranzo.id


def test_modifica_solo_del_giorno_controlla_la_sovrapposizione(client_responsabile: TestClient, db: Session) -> None:
    # Cambio solo il giorno: la fascia salvata (12–15) si scontra con quella già presente il martedì.
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))
    crea_riga(db, cucina, 1, time(13, 0), time(14, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"giorno_settimana": 1})

    assert codice_errore(risposta) == "FABBISOGNO_SOVRAPPOSTO"


def test_modifica_con_sola_fine_prima_dell_inizio_salvato(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"fine": "11:00"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "ORARIO_NON_VALIDO"


def test_modifica_con_minimo_negativo(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"minimo": -1})

    assert codice_errore(risposta) == "DATI_NON_VALIDI"


def test_modifica_con_competenza_inesistente(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))

    risposta = client_responsabile.patch(f"/fabbisogno/{riga.id}", json={"competenza_id": 999})

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "COMPETENZA_NON_TROVATA"


def test_modifica_riga_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.patch("/fabbisogno/999", json={"minimo": 1})

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "FABBISOGNO_NON_TROVATO"


# --- DELETE /fabbisogno/{id} ---------------------------------------------------------------------------


def test_elimina_riga(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")
    riga = crea_riga(db, cucina, 0, time(12, 0), time(15, 0))
    riga_id = riga.id

    risposta = client_responsabile.delete(f"/fabbisogno/{riga_id}")

    assert risposta.status_code == 204
    assert db.get(Fabbisogno, riga_id) is None


def test_elimina_riga_inesistente(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.delete("/fabbisogno/999")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "FABBISOGNO_NON_TROVATO"
