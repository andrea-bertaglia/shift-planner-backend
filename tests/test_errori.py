"""Test dei 4 gestori degli errori: ogni errore deve avere il formato unico (docs/05-errori.md).

Le rotte di prova sono aggiunte all'app SOLO qui dentro il test: nell'app vera non esistono.
I test controllano il `codice`, non il testo del messaggio.
"""

import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.errori import ErroreApp, non_trovato
from app.main import app


class DatiDiProva(BaseModel):
    nome: str
    monte_ore: float = Field(ge=0)


@app.get("/prova/errore-app")
def rotta_errore_app() -> None:
    raise ErroreApp(409, "MATRICOLA_GIA_USATA", "La matricola D001 è già assegnata.", {"matricola": "D001"})


@app.post("/prova/dati")
def rotta_dati(dati: DatiDiProva) -> dict[str, str]:
    return {"nome": dati.nome}


@app.get("/prova/bug")
def rotta_bug() -> None:
    raise ValueError("dettaglio tecnico segreto")


client = TestClient(app)


def controlla_formato_unico(corpo: dict) -> dict:
    """Il corpo ha solo la chiave "errore", con codice, messaggio e dettagli."""
    assert list(corpo) == ["errore"]
    errore = corpo["errore"]
    assert set(errore) == {"codice", "messaggio", "dettagli"}
    assert errore["messaggio"]  # mai vuoto
    return errore


def test_rotta_inesistente_risponde_404_nel_formato_unico() -> None:
    risposta = client.get("/questa-rotta-non-esiste")

    assert risposta.status_code == 404
    errore = controlla_formato_unico(risposta.json())
    assert errore["codice"] == "RISORSA_NON_TROVATA"
    assert errore["dettagli"] == {}


def test_metodo_sbagliato_risponde_405_nel_formato_unico() -> None:
    risposta = client.delete("/salute")

    assert risposta.status_code == 405
    assert controlla_formato_unico(risposta.json())["codice"] == "METODO_NON_CONSENTITO"


def test_errore_app_usa_status_codice_e_dettagli() -> None:
    risposta = client.get("/prova/errore-app")

    assert risposta.status_code == 409
    errore = controlla_formato_unico(risposta.json())
    assert errore["codice"] == "MATRICOLA_GIA_USATA"
    assert errore["dettagli"] == {"matricola": "D001"}


def test_dati_non_validi_rispondono_422_con_i_campi() -> None:
    risposta = client.post("/prova/dati", json={"monte_ore": -5})

    assert risposta.status_code == 422
    errore = controlla_formato_unico(risposta.json())
    assert errore["codice"] == "DATI_NON_VALIDI"
    campi_sbagliati = {c["campo"] for c in errore["dettagli"]["campi"]}
    assert campi_sbagliati == {"nome", "monte_ore"}


def test_errore_imprevisto_risponde_500_e_finisce_solo_nel_log(caplog: pytest.LogCaptureFixture) -> None:
    # raise_server_exceptions=False: il TestClient restituisce la risposta 500 invece di rilanciare l'eccezione.
    client_500 = TestClient(app, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR):
        risposta = client_500.get("/prova/bug")

    assert risposta.status_code == 500
    assert controlla_formato_unico(risposta.json())["codice"] == "ERRORE_INTERNO"
    assert "segreto" not in risposta.text  # l'utente non vede i dettagli tecnici...
    assert "dettaglio tecnico segreto" in caplog.text  # ...che restano nel log del server


def test_non_trovato_crea_il_404_giusto_per_ogni_entita() -> None:
    errore = non_trovato("competenza", 7)

    assert errore.status == 404
    assert errore.codice == "COMPETENZA_NON_TROVATA"
    assert errore.messaggio == "La competenza con id 7 non esiste."
    assert non_trovato("dipendente", 99).codice == "DIPENDENTE_NON_TROVATO"
