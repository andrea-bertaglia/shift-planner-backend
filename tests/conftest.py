"""Fixture condivise dai test (pytest le trova da solo in questo file).

I test usano SOLO il database `shift_planner_test`, mai quello di sviluppo.
"""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.database import get_db
from app.main import app
from app.modelli import Dipendente, Utente
from app.sicurezza import calcola_hash_password, crea_token

SCHEMA_SQL = Path(__file__).parent.parent / "schema.sql"

# Password dei due utenti di prova (come gli account demo del seed).
PASSWORD = "demo1234"
# L'hash si calcola una volta sola: argon2 è lento apposta e rifarlo in ogni test rallenterebbe pytest.
PASSWORD_HASH = calcola_hash_password(PASSWORD)


@pytest.fixture(scope="session")
def engine_test() -> Iterator[Engine]:
    """Una volta per tutta la sessione di test: ricrea le tabelle nel database di test con schema.sql."""
    engine = create_engine(impostazioni.database_url_test)
    with engine.begin() as connessione:
        # Eseguiamo lo stesso schema.sql usato in sviluppo: così il DB di test è identico.
        connessione.exec_driver_sql(SCHEMA_SQL.read_text(encoding="utf-8"))
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine_test: Engine) -> Iterator[Session]:
    """Una sessione per ogni test, dentro una transazione annullata alla fine.

    Così ogni test parte dal database vuoto e nessun test vede i dati di un altro.
    join_transaction_mode="create_savepoint": anche se il codice chiama db.commit(),
    il commit resta "dentro" la transazione esterna e viene comunque annullato dal rollback finale.
    """
    connessione = engine_test.connect()
    transazione = connessione.begin()
    sessione = Session(bind=connessione, join_transaction_mode="create_savepoint")
    try:
        yield sessione
    finally:
        sessione.close()
        transazione.rollback()
        connessione.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """Client HTTP per i test delle rotte, collegato al database di test.

    Le rotte chiedono la sessione con Depends(get_db), che normalmente apre il DB di sviluppo.
    Con dependency_overrides diciamo a FastAPI: "al posto di get_db usa questa funzione",
    che restituisce la sessione `db` del test. Così le rotte scrivono in shift_planner_test
    e tutto viene annullato dal rollback alla fine del test.
    """
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()  # rimettiamo l'app com'era, per non influenzare gli altri test


# --- Utenti e token per i test dei permessi (T08) -----------------------------------------------------


@pytest.fixture
def responsabile(db: Session) -> Utente:
    """Account del responsabile nel DB di test."""
    utente = Utente(email="responsabile@demo.it", password_hash=PASSWORD_HASH, ruolo_accesso="responsabile")
    db.add(utente)
    db.commit()
    return utente


@pytest.fixture
def utente_dipendente(db: Session) -> Utente:
    """Account del dipendente Mario Rossi (matricola D001) nel DB di test."""
    mario = Dipendente(matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal(40))
    utente = Utente(
        email="mario.rossi@demo.it", password_hash=PASSWORD_HASH, ruolo_accesso="dipendente", dipendente=mario
    )
    db.add(utente)
    db.commit()
    return utente


@pytest.fixture
def token_responsabile(responsabile: Utente) -> str:
    # Creiamo il token direttamente (come fa /login), senza passare dalla rotta: è più veloce.
    return crea_token(responsabile.id, responsabile.ruolo_accesso)


@pytest.fixture
def token_dipendente(utente_dipendente: Utente) -> str:
    return crea_token(utente_dipendente.id, utente_dipendente.ruolo_accesso)


def intestazione(token: str) -> dict[str, str]:
    """Header HTTP con il token, es. client.get("/me", headers=intestazione(token))."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client_responsabile(client: TestClient, token_responsabile: str) -> TestClient:
    """Client che manda in automatico il token del responsabile in ogni richiesta.

    Dipende da `client`, così il DB di test è già collegato (dependency_overrides).
    È un TestClient nuovo e separato: in un test si possono usare insieme client_responsabile e client_dipendente.
    """
    return TestClient(app, headers=intestazione(token_responsabile))


@pytest.fixture
def client_dipendente(client: TestClient, token_dipendente: str) -> TestClient:
    """Client che manda in automatico il token del dipendente Mario Rossi."""
    return TestClient(app, headers=intestazione(token_dipendente))
