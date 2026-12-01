from fastapi.testclient import TestClient

from app.config import impostazioni
from app.main import app

client = TestClient(app)


def test_salute_risponde_ok() -> None:
    risposta = client.get("/salute")

    assert risposta.status_code == 200
    assert risposta.json() == {"stato": "ok"}


def test_docs_si_apre() -> None:
    risposta = client.get("/docs")

    assert risposta.status_code == 200


def test_cors_autorizza_il_frontend() -> None:
    risposta = client.get("/salute", headers={"Origin": impostazioni.frontend_url})

    assert risposta.headers["access-control-allow-origin"] == impostazioni.frontend_url
