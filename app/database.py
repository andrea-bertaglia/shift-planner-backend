"""Connessione al database: engine SQLAlchemy, fabbrica di sessioni e dipendenza get_db()."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import impostazioni

# L'engine gestisce le connessioni verso PostgreSQL (le apre e le riusa).
# L'URL arriva dal .env tramite config.py: "postgresql+psycopg://utente:password@host:porta/database".
engine = create_engine(impostazioni.database_url)

# SessionLocal() crea una nuova sessione: lo "spazio di lavoro" in cui si leggono e salvano gli oggetti.
SessionLocal = sessionmaker(bind=engine)


def get_db() -> Iterator[Session]:
    """Dipendenza FastAPI: apre una sessione per ogni richiesta e la chiude alla fine.

    Uso in una rotta:  def elenco(db: Session = Depends(get_db)) -> ...
    Il codice dopo lo yield viene eseguito quando la richiesta è finita, anche in caso di errore.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
