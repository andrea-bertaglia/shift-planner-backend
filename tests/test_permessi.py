"""Test dei permessi (T08): chi può chiamare quali rotte.

- senza token              -> 401 NON_AUTENTICATO ("non so chi sei")
- token del ruolo sbagliato -> 403 PERMESSO_NEGATO ("so chi sei, ma non puoi farlo")
- token del ruolo giusto    -> la rotta parte (qui basta che la risposta non sia 401 né 403)
"""

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.dipendenze import solo_dipendente
from app.main import app
from app.modelli import Utente
from tests.conftest import intestazione

# Tutte le rotte gestionali (🔒R in docs/03-api.md) che esistono oggi. Quando si aggiunge una rotta 🔒R
# (indisponibilità, fabbisogno, turni...) va aggiunta anche qui.
# Gli id (1) possono non esistere: non importa, il controllo dei permessi avviene PRIMA di cercare nel DB.
ROTTE_RESPONSABILE = [
    ("GET", "/competenze"),
    ("POST", "/competenze"),
    ("PATCH", "/competenze/1"),
    ("DELETE", "/competenze/1"),
    ("GET", "/dipendenti"),
    ("POST", "/dipendenti"),
    ("GET", "/dipendenti/1"),
    ("PATCH", "/dipendenti/1"),
    ("GET", "/dipendenti/1/indisponibilita"),
    ("POST", "/dipendenti/1/indisponibilita"),
    ("PATCH", "/indisponibilita/1"),
    ("DELETE", "/indisponibilita/1"),
    ("GET", "/fabbisogno"),
    ("POST", "/fabbisogno"),
    ("PATCH", "/fabbisogno/1"),
    ("DELETE", "/fabbisogno/1"),
    ("GET", "/settimane"),
    ("POST", "/settimane"),
    ("GET", "/settimane/2026-12-07"),
    ("POST", "/settimane/2026-12-07/pubblica"),
    ("POST", "/turni"),
    ("GET", "/turni/1"),
    ("PATCH", "/turni/1"),
    ("DELETE", "/turni/1"),
]


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


# --- Rotte gestionali: solo il responsabile ------------------------------------------------------------
# parametrize ripete lo stesso test per ogni coppia (metodo, percorso): 24 rotte x 3 test = 72 casi.


@pytest.mark.parametrize(("metodo", "percorso"), ROTTE_RESPONSABILE)
def test_rotta_gestionale_senza_token_risponde_401(client: TestClient, metodo: str, percorso: str) -> None:
    # json={}: anche con un corpo incompleto l'errore è 401, perché il token si controlla prima dei dati.
    risposta = client.request(metodo, percorso, json={})

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "NON_AUTENTICATO"


@pytest.mark.parametrize(("metodo", "percorso"), ROTTE_RESPONSABILE)
def test_rotta_gestionale_con_token_dipendente_risponde_403(
    client_dipendente: TestClient, metodo: str, percorso: str
) -> None:
    risposta = client_dipendente.request(metodo, percorso, json={})

    assert risposta.status_code == 403
    assert risposta.json() == {
        "errore": {"codice": "PERMESSO_NEGATO", "messaggio": "Non hai i permessi per questa operazione.", "dettagli": {}}
    }


@pytest.mark.parametrize(("metodo", "percorso"), ROTTE_RESPONSABILE)
def test_rotta_gestionale_con_token_responsabile_e_permessa(
    client_responsabile: TestClient, metodo: str, percorso: str
) -> None:
    risposta = client_responsabile.request(metodo, percorso, json={})

    # Può essere 200, 404 (id inesistente) o 422 (corpo vuoto): l'importante è che i permessi non la blocchino.
    assert risposta.status_code not in (401, 403)


def test_elenco_competenze_con_token_responsabile_risponde_200(client_responsabile: TestClient) -> None:
    """Il caso del "Fatto quando" della roadmap, esplicito."""
    risposta = client_responsabile.get("/competenze")

    assert risposta.status_code == 200


# --- Rotte che restano aperte o per tutti gli autenticati ---------------------------------------------


def test_salute_e_login_restano_pubbliche(client: TestClient) -> None:
    assert client.get("/salute").status_code == 200
    # Credenziali sbagliate -> 401 CREDENZIALI_ERRATE: la rotta è raggiungibile senza token.
    login = client.post("/login", json={"email": "nessuno@demo.it", "password": "x"})
    assert codice_errore(login) == "CREDENZIALI_ERRATE"


def test_me_funziona_con_entrambi_i_ruoli(
    client_responsabile: TestClient, client_dipendente: TestClient
) -> None:
    assert client_responsabile.get("/me").json()["ruolo_accesso"] == "responsabile"
    assert client_dipendente.get("/me").json()["ruolo_accesso"] == "dipendente"


# --- solo_dipendente ---------------------------------------------------------------------------------
# La usa GET /me/turni (provata in test_me_turni.py). Qui la proviamo da sola su una piccola app creata solo per il test,
# con una rotta finta protetta da solo_dipendente. Usiamo i gestori degli errori dell'app vera.


@pytest.fixture
def client_prova_dipendente(client: TestClient) -> TestClient:
    app_prova = FastAPI()
    app_prova.exception_handlers = app.exception_handlers  # stesso formato unico degli errori
    app_prova.dependency_overrides = app.dependency_overrides  # stesso DB di test (impostato da `client`)

    @app_prova.get("/solo-dipendenti")
    def rotta_finta(utente: Utente = Depends(solo_dipendente)) -> dict[str, int]:
        return {"utente_id": utente.id}

    return TestClient(app_prova)


def test_solo_dipendente_senza_token_risponde_401(client_prova_dipendente: TestClient) -> None:
    risposta = client_prova_dipendente.get("/solo-dipendenti")

    assert risposta.status_code == 401
    assert codice_errore(risposta) == "NON_AUTENTICATO"


def test_solo_dipendente_con_token_responsabile_risponde_403(
    client_prova_dipendente: TestClient, token_responsabile: str
) -> None:
    risposta = client_prova_dipendente.get("/solo-dipendenti", headers=intestazione(token_responsabile))

    assert risposta.status_code == 403
    assert codice_errore(risposta) == "PERMESSO_NEGATO"


def test_solo_dipendente_con_token_dipendente_lascia_passare(
    client_prova_dipendente: TestClient, token_dipendente: str, utente_dipendente: Utente
) -> None:
    risposta = client_prova_dipendente.get("/solo-dipendenti", headers=intestazione(token_dipendente))

    assert risposta.status_code == 200
    assert risposta.json() == {"utente_id": utente_dipendente.id}
