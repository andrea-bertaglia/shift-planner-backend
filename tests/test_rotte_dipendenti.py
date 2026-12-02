"""Test delle rotte /dipendenti (US-02, US-03) sul database di test. Controllano il codice di errore, non il messaggio."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente


def crea_competenza(db: Session, nome: str) -> Competenza:
    """Inserisce una competenza direttamente nel DB (senza passare dalle rotte)."""
    competenza = Competenza(nome=nome)
    db.add(competenza)
    db.flush()  # manda l'INSERT al DB così la competenza riceve l'id
    return competenza


def crea_dipendente(
    db: Session,
    matricola: str,
    nome: str = "Mario",
    cognome: str = "Rossi",
    attivo: bool = True,
    competenze: list[Competenza] | None = None,
) -> Dipendente:
    """Inserisce un dipendente direttamente nel DB."""
    dipendente = Dipendente(
        matricola=matricola,
        nome=nome,
        cognome=cognome,
        monte_ore=Decimal(40),
        attivo=attivo,
        competenze=competenze or [],
    )
    db.add(dipendente)
    db.flush()
    return dipendente


# --- Elenco e dettaglio -----------------------------------------------------------------------------


def test_elenco_vuoto(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/dipendenti")

    assert risposta.status_code == 200
    assert risposta.json() == []


def test_elenco_in_ordine_di_matricola(client_responsabile: TestClient, db: Session) -> None:
    crea_dipendente(db, "D002")
    crea_dipendente(db, "D001")

    risposta = client_responsabile.get("/dipendenti")

    assert [d["matricola"] for d in risposta.json()] == ["D001", "D002"]


def test_filtro_attivo(client_responsabile: TestClient, db: Session) -> None:
    crea_dipendente(db, "D001")
    crea_dipendente(db, "D002", attivo=False)

    attivi = client_responsabile.get("/dipendenti?attivo=true").json()
    inattivi = client_responsabile.get("/dipendenti?attivo=false").json()

    assert [d["matricola"] for d in attivi] == ["D001"]
    assert [d["matricola"] for d in inattivi] == ["D002"]


def test_filtro_attivo_non_valido_risponde_422(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/dipendenti?attivo=forse")

    assert risposta.status_code == 422
    assert risposta.json()["errore"]["codice"] == "DATI_NON_VALIDI"


def test_dettaglio_ha_la_forma_del_contratto(client_responsabile: TestClient, db: Session) -> None:
    sala = crea_competenza(db, "Sala")
    cassa = crea_competenza(db, "Cassa")
    mario = crea_dipendente(db, "D001", competenze=[sala, cassa])
    # Il test e la rotta condividono la sessione: senza expire_all la rotta riceverebbe l'oggetto in memoria
    # (competenze nell'ordine in cui le abbiamo messe) invece di rileggerlo dal DB come in una richiesta vera.
    db.expire_all()

    risposta = client_responsabile.get(f"/dipendenti/{mario.id}")

    assert risposta.status_code == 200
    assert risposta.json() == {
        "id": mario.id,
        "matricola": "D001",
        "nome": "Mario",
        "cognome": "Rossi",
        "monte_ore": 40,
        "attivo": True,
        # in ordine alfabetico
        "competenze": [{"id": cassa.id, "nome": "Cassa"}, {"id": sala.id, "nome": "Sala"}],
    }


def test_dipendente_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    dettaglio = client_responsabile.get("/dipendenti/999")
    modifica = client_responsabile.patch("/dipendenti/999", json={"nome": "Luca"})

    for risposta in [dettaglio, modifica]:
        assert risposta.status_code == 404
        assert risposta.json()["errore"]["codice"] == "DIPENDENTE_NON_TROVATO"


def test_non_esiste_delete(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001")

    risposta = client_responsabile.delete(f"/dipendenti/{mario.id}")

    assert risposta.status_code == 405
    assert risposta.json()["errore"]["codice"] == "METODO_NON_CONSENTITO"


# --- Creazione --------------------------------------------------------------------------------------


def test_crea_dipendente_con_competenze(client_responsabile: TestClient, db: Session) -> None:
    cucina = crea_competenza(db, "Cucina")

    risposta = client_responsabile.post(
        "/dipendenti",
        json={"matricola": "D021", "nome": " Sara ", "cognome": "Bianchi", "monte_ore": 24, "competenze_ids": [cucina.id]},
    )

    assert risposta.status_code == 201
    corpo = risposta.json()
    assert corpo["matricola"] == "D021"
    assert corpo["nome"] == "Sara"  # spazi ai bordi tolti
    assert corpo["monte_ore"] == 24
    assert corpo["attivo"] is True  # un nuovo dipendente è attivo
    assert corpo["competenze"] == [{"id": cucina.id, "nome": "Cucina"}]
    assert db.get(Dipendente, corpo["id"]).matricola == "D021"


def test_crea_dipendente_senza_competenze_e_con_mezze_ore(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post("/dipendenti", json={"matricola": "D021", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 37.5})

    assert risposta.status_code == 201
    assert risposta.json()["monte_ore"] == 37.5
    assert risposta.json()["competenze"] == []


def test_crea_con_matricola_gia_usata(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001", nome="Mario", cognome="Rossi")

    risposta = client_responsabile.post("/dipendenti", json={"matricola": "D001", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24})

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "MATRICOLA_GIA_USATA"
    assert errore["messaggio"] == "La matricola D001 è già assegnata a Mario Rossi."
    assert errore["dettagli"] == {"matricola": "D001", "dipendente_id": mario.id}


def test_crea_con_matricola_minuscola_la_salva_in_maiuscolo(client_responsabile: TestClient, db: Session) -> None:
    risposta = client_responsabile.post("/dipendenti", json={"matricola": " d021 ", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24})

    assert risposta.status_code == 201
    assert risposta.json()["matricola"] == "D021"
    assert db.get(Dipendente, risposta.json()["id"]).matricola == "D021"


def test_crea_con_matricola_gia_usata_scritta_in_minuscolo(client_responsabile: TestClient, db: Session) -> None:
    crea_dipendente(db, "D001")

    risposta = client_responsabile.post("/dipendenti", json={"matricola": "d001", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24})

    assert risposta.status_code == 409
    assert risposta.json()["errore"]["codice"] == "MATRICOLA_GIA_USATA"


def test_crea_con_competenza_inesistente(client_responsabile: TestClient, db: Session) -> None:
    cassa = crea_competenza(db, "Cassa")

    risposta = client_responsabile.post(
        "/dipendenti",
        json={"matricola": "D021", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24, "competenze_ids": [cassa.id, 999]},
    )

    assert risposta.status_code == 404
    assert risposta.json()["errore"]["codice"] == "COMPETENZA_NON_TROVATA"
    assert risposta.json()["errore"]["dettagli"] == {"id": 999}


def test_crea_con_dati_non_validi_risponde_422(client_responsabile: TestClient) -> None:
    validi = {"matricola": "D021", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24}
    casi = [
        ({**validi, "monte_ore": -1}, "monte_ore"),
        ({**validi, "nome": "   "}, "nome"),
        ({**validi, "matricola": ""}, "matricola"),
        ({k: v for k, v in validi.items() if k != "cognome"}, "cognome"),
    ]
    for corpo, campo in casi:
        risposta = client_responsabile.post("/dipendenti", json=corpo)

        assert risposta.status_code == 422
        errore = risposta.json()["errore"]
        assert errore["codice"] == "DATI_NON_VALIDI"
        assert errore["dettagli"]["campi"][0]["campo"] == campo


# --- Modifica ---------------------------------------------------------------------------------------


def test_patch_parziale_cambia_solo_i_campi_inviati(client_responsabile: TestClient, db: Session) -> None:
    cassa = crea_competenza(db, "Cassa")
    mario = crea_dipendente(db, "D001", competenze=[cassa])

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"monte_ore": 30})

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert corpo["monte_ore"] == 30
    assert corpo["nome"] == "Mario"  # invariato
    assert corpo["competenze"] == [{"id": cassa.id, "nome": "Cassa"}]  # invariate


def test_patch_sostituisce_le_competenze(client_responsabile: TestClient, db: Session) -> None:
    cassa = crea_competenza(db, "Cassa")
    sala = crea_competenza(db, "Sala")
    cucina = crea_competenza(db, "Cucina")
    mario = crea_dipendente(db, "D001", competenze=[cassa, sala])

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"competenze_ids": [cucina.id]})

    assert risposta.json()["competenze"] == [{"id": cucina.id, "nome": "Cucina"}]


def test_patch_con_elenco_vuoto_toglie_tutte_le_competenze(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001", competenze=[crea_competenza(db, "Cassa")])

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"competenze_ids": []})

    assert risposta.json()["competenze"] == []


def test_disattiva_dipendente(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001")

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"attivo": False})

    assert risposta.status_code == 200
    assert risposta.json()["attivo"] is False
    # non è stato cancellato: compare tra gli inattivi
    assert [d["id"] for d in client_responsabile.get("/dipendenti?attivo=false").json()] == [mario.id]


def test_patch_con_matricola_di_un_altro(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001", nome="Mario", cognome="Rossi")
    giulia = crea_dipendente(db, "D002", nome="Giulia", cognome="Bianchi")

    risposta = client_responsabile.patch(f"/dipendenti/{giulia.id}", json={"matricola": "D001"})

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "MATRICOLA_GIA_USATA"
    assert errore["dettagli"] == {"matricola": "D001", "dipendente_id": mario.id}


def test_patch_con_matricola_di_un_altro_scritta_in_minuscolo(client_responsabile: TestClient, db: Session) -> None:
    crea_dipendente(db, "D001")
    giulia = crea_dipendente(db, "D002", nome="Giulia", cognome="Bianchi")

    risposta = client_responsabile.patch(f"/dipendenti/{giulia.id}", json={"matricola": "d001"})

    assert risposta.status_code == 409
    assert risposta.json()["errore"]["codice"] == "MATRICOLA_GIA_USATA"


def test_patch_con_la_propria_matricola_va_bene(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001")

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"matricola": "D001", "nome": "Mariano"})

    assert risposta.status_code == 200
    assert risposta.json()["nome"] == "Mariano"


def test_patch_con_competenza_inesistente(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001")

    risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json={"competenze_ids": [999]})

    assert risposta.status_code == 404
    assert risposta.json()["errore"]["codice"] == "COMPETENZA_NON_TROVATA"


def test_patch_con_dati_non_validi_risponde_422(client_responsabile: TestClient, db: Session) -> None:
    mario = crea_dipendente(db, "D001")

    for corpo in [{"monte_ore": -5}, {"cognome": ""}]:
        risposta = client_responsabile.patch(f"/dipendenti/{mario.id}", json=corpo)

        assert risposta.status_code == 422
        assert risposta.json()["errore"]["codice"] == "DATI_NON_VALIDI"
