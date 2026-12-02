"""Modelli Pydantic: descrivono forma e limiti dei dati in ingresso (…Crea, …Modifica) e in uscita (…Risposta).

Se i dati in ingresso non rispettano questi limiti, FastAPI risponde da solo con 422 DATI_NON_VALIDI.
"""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


# --- Dipendenti (US-02, US-03) ----------------------------------------------------------------------

# Testo obbligatorio (matricola, nome, cognome): spazi ai bordi tolti, poi almeno 1 carattere.
TestoObbligatorio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# Matricola: spazi ai bordi tolti e tutto in MAIUSCOLO, così "d001" diventa "D001"
# e il controllo MATRICOLA_GIA_USATA la riconosce come uguale a quella già salvata.
Matricola = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1)]

# Monte ore settimanale: almeno 0 (regola di US-03) e al massimo 999.99, il limite della colonna NUMERIC(5,2).
# Decimal e non float: 37.5 ore restano esattamente 37.5.
MonteOre = Annotated[Decimal, Field(ge=0, le=Decimal("999.99"))]


class DipendenteCrea(BaseModel):
    """Corpo di POST /dipendenti, es.
    {"matricola": "D021", "nome": "Sara", "cognome": "Bianchi", "monte_ore": 24, "competenze_ids": [2]}
    """

    matricola: Matricola
    nome: TestoObbligatorio
    cognome: TestoObbligatorio
    monte_ore: MonteOre
    competenze_ids: list[int] = []  # facoltativo: senza competenze se assente


class DipendenteModifica(BaseModel):
    """Corpo di PATCH /dipendenti/{id}: i campi assenti restano invariati.

    `competenze_ids`, se presente, sostituisce l'intero elenco ([] = nessuna competenza).
    Disattivare un dipendente = {"attivo": false}.
    """

    matricola: Matricola | None = None
    nome: TestoObbligatorio | None = None
    cognome: TestoObbligatorio | None = None
    monte_ore: MonteOre | None = None
    attivo: bool | None = None
    competenze_ids: list[int] | None = None


class DipendenteRisposta(BaseModel):
    """Un dipendente nelle risposte (oggetto `Dipendente` di docs/03-api.md)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    matricola: str
    nome: str
    cognome: str
    # float nella risposta: un Decimal finirebbe nel JSON come testo ("40.00"), il frontend vuole un numero.
    monte_ore: float
    attivo: bool
    competenze: list[CompetenzaRisposta]


# --- Accesso (US-01) --------------------------------------------------------------------------------


class LoginRichiesta(BaseModel):
    """Corpo di POST /login, es. {"email": "responsabile@demo.it", "password": "demo1234"}."""

    email: str
    password: str


class DipendenteBreve(BaseModel):
    """Il dipendente collegato a un account: {"id": 1, "matricola": "D001", "nome": "Mario", "cognome": "Rossi"}."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    matricola: str
    nome: str
    cognome: str


class UtenteRisposta(BaseModel):
    """L'utente collegato, in POST /login e GET /me. `dipendente` è null per il responsabile.

    Non contiene mai password_hash: la risposta ha solo i campi elencati qui.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    ruolo_accesso: str
    dipendente: DipendenteBreve | None


class LoginRisposta(BaseModel):
    """Risposta di POST /login: token in formato standard OAuth2 più i dati dell'utente (D14)."""

    access_token: str
    token_type: str = "bearer"
    utente: UtenteRisposta
