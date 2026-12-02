"""Test del login (US-01): app/sicurezza.py, app/dipendenze.py e rotte POST /login e GET /me."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.modelli import Dipendente, Utente
from app.sicurezza import ALGORITMO_JWT, calcola_hash_password, crea_token, leggi_token, verifica_password

PASSWORD = "demo1234"


# --- Dati di partenza -------------------------------------------------------------------------------


@pytest.fixture
def responsabile(db: Session) -> Utente:
    utente = Utente(
        email="responsabile@demo.it",
        password_hash=calcola_hash_password(PASSWORD),
        ruolo_accesso="responsabile",
    )
    db.add(utente)
    db.commit()
    return utente


@pytest.fixture
def utente_dipendente(db: Session) -> Utente:
    mario = Dipendente(matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal(40))
    utente = Utente(
        email="mario.rossi@demo.it",
        password_hash=calcola_hash_password(PASSWORD),
        ruolo_accesso="dipendente",
        dipendente=mario,
    )
    db.add(utente)
    db.commit()
    return utente


def intestazione(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


# --- Funzioni di sicurezza.py -----------------------------------------------------------------------


def test_hash_password_non_contiene_la_password_e_si_verifica() -> None:
    password_hash = calcola_hash_password(PASSWORD)

    assert PASSWORD not in password_hash
    assert verifica_password(PASSWORD, password_hash)
    assert not verifica_password("sbagliata", password_hash)


def test_token_contiene_id_ruolo_e_scadenza_di_8_ore() -> None:
    payload = leggi_token(crea_token(7, "responsabile"))

    assert payload["sub"] == "7"
    assert payload["ruolo"] == "responsabile"
    durata = datetime.fromtimestamp(payload["exp"], timezone.utc) - datetime.now(timezone.utc)
    assert timedelta(hours=impostazioni.jwt_scadenza_ore - 1) < durata <= timedelta(hours=impostazioni.jwt_scadenza_ore)


def test_token_firmato_con_un_altro_segreto_non_si_legge() -> None:
    payload = {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(hours=1)}
    falso = jwt.encode(payload, "un-altro-segreto-lungo-almeno-32-caratteri", ALGORITMO_JWT)

    with pytest.raises(jwt.InvalidTokenError):
        leggi_token(falso)


def test_token_scaduto_non_si_legge() -> None:
    scaduto = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, impostazioni.jwt_secret, ALGORITMO_JWT
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        leggi_token(scaduto)


# --- POST /login ------------------------------------------------------------------------------------


def test_login_responsabile_restituisce_token_e_utente(client: TestClient, responsabile: Utente) -> None:
    risposta = client.post("/login", json={"email": "responsabile@demo.it", "password": PASSWORD})

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert corpo["token_type"] == "bearer"
    assert leggi_token(corpo["access_token"])["sub"] == str(responsabile.id)
    assert corpo["utente"] == {
        "id": responsabile.id,
        "email": "responsabile@demo.it",
        "ruolo_accesso": "responsabile",
        "dipendente": None,
    }


def test_login_dipendente_restituisce_anche_il_dipendente(client: TestClient, utente_dipendente: Utente) -> None:
    risposta = client.post("/login", json={"email": "mario.rossi@demo.it", "password": PASSWORD})

    assert risposta.status_code == 200
    utente = risposta.json()["utente"]
    assert utente["ruolo_accesso"] == "dipendente"
    assert utente["dipendente"] == {
        "id": utente_dipendente.dipendente_id,
        "matricola": "D001",
        "nome": "Mario",
        "cognome": "Rossi",
    }
    assert leggi_token(risposta.json()["access_token"])["ruolo"] == "dipendente"


def test_login_email_senza_distinguere_maiuscole(client: TestClient, responsabile: Utente) -> None:
    risposta = client.post("/login", json={"email": " Responsabile@Demo.IT ", "password": PASSWORD})

    assert risposta.status_code == 200


def test_password_sbagliata_ed_email_inesistente_danno_lo_stesso_errore(
    client: TestClient, responsabile: Utente
) -> None:
    password_sbagliata = client.post("/login", json={"email": "responsabile@demo.it", "password": "sbagliata"})
    email_inesistente = client.post("/login", json={"email": "nessuno@demo.it", "password": PASSWORD})

    for risposta in (password_sbagliata, email_inesistente):
        assert risposta.status_code == 401
        assert codice_errore(risposta) == "CREDENZIALI_ERRATE"
    # Risposte identiche: da fuori non si capisce se l'email esiste.
    assert password_sbagliata.json() == email_inesistente.json()


def test_login_senza_password_e_dato_non_valido(client: TestClient) -> None:
    risposta = client.post("/login", json={"email": "responsabile@demo.it"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


# --- GET /me ----------------------------------------------------------------------------------------


def test_me_con_token_restituisce_l_utente(client: TestClient, utente_dipendente: Utente) -> None:
    token = client.post("/login", json={"email": "mario.rossi@demo.it", "password": PASSWORD}).json()["access_token"]

    risposta = client.get("/me", headers=intestazione(token))

    assert risposta.status_code == 200
    assert risposta.json()["email"] == "mario.rossi@demo.it"
    assert risposta.json()["dipendente"]["matricola"] == "D001"
    assert "password_hash" not in risposta.json()


def test_me_senza_token_risponde_401_nel_formato_unico(client: TestClient) -> None:
    risposta = client.get("/me")

    assert risposta.status_code == 401
    assert risposta.json() == {
        "errore": {"codice": "NON_AUTENTICATO", "messaggio": "Devi effettuare l'accesso.", "dettagli": {}}
    }


def test_me_con_schema_diverso_da_bearer_risponde_401(client: TestClient) -> None:
    risposta = client.get("/me", headers={"Authorization": "Basic abc123"})

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "NON_AUTENTICATO"


def test_me_con_token_manomesso_risponde_401(client: TestClient, responsabile: Utente) -> None:
    token = crea_token(responsabile.id, "responsabile")
    manomesso = token[:-2] + ("aa" if not token.endswith("aa") else "bb")  # firma alterata

    risposta = client.get("/me", headers=intestazione(manomesso))

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "NON_AUTENTICATO"


def test_me_con_token_scaduto_risponde_token_scaduto(client: TestClient, responsabile: Utente) -> None:
    scaduto = jwt.encode(
        {"sub": str(responsabile.id), "ruolo": "responsabile", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        impostazioni.jwt_secret,
        ALGORITMO_JWT,
    )

    risposta = client.get("/me", headers=intestazione(scaduto))

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "TOKEN_SCADUTO"


def test_me_con_token_di_utente_inesistente_risponde_401(client: TestClient) -> None:
    risposta = client.get("/me", headers=intestazione(crea_token(9999, "responsabile")))

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "NON_AUTENTICATO"
