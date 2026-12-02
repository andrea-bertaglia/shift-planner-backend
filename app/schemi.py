"""Modelli Pydantic: descrivono forma e limiti dei dati in ingresso (…Crea, …Modifica) e in uscita (…Risposta).

Se i dati in ingresso non rispettano questi limiti, FastAPI risponde da solo con 422 DATI_NON_VALIDI.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

# Nome di una competenza: gli spazi all'inizio e alla fine vengono tolti, poi deve restare almeno 1 carattere.
# Così "" e "   " sono rifiutati con 422.
NomeCompetenza = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CompetenzaCrea(BaseModel):
    """Corpo di POST /competenze, es. {"nome": "Cucina"}."""

    nome: NomeCompetenza


class CompetenzaModifica(BaseModel):
    """Corpo di PATCH /competenze/{id}: i campi assenti restano invariati."""

    nome: NomeCompetenza | None = None


class CompetenzaRisposta(BaseModel):
    """Una competenza nelle risposte: {"id": 1, "nome": "Cassa"}."""

    # from_attributes: permette di costruire la risposta direttamente da un oggetto SQLAlchemy (Competenza).
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
