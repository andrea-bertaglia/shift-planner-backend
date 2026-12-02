"""Fixture condivise dai test (pytest le trova da solo in questo file).

I test usano SOLO il database `shift_planner_test`, mai quello di sviluppo.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import impostazioni
from app.database import get_db
from app.main import app

SCHEMA_SQL = Path(__file__).parent.parent / "schema.sql"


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
