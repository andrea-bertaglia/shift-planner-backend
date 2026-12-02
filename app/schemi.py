"""Modelli Pydantic: descrivono forma e limiti dei dati in ingresso (…Crea, …Modifica) e in uscita (…Risposta).

Se i dati in ingresso non rispettano questi limiti, FastAPI risponde da solo con 422 DATI_NON_VALIDI.
"""

from datetime import time
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints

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


# --- Indisponibilità (US-05) -----------------------------------------------------------------------

# Giorno della settimana: 0 = lunedì ... 6 = domenica. Fuori da 0–6 → 422 DATI_NON_VALIDI.
GiornoSettimana = Annotated[int, Field(ge=0, le=6)]


def solo_ore_e_minuti(orario: time) -> time:
    """Accetta solo orari "HH:MM": niente secondi e niente fuso orario (gli orari ricorrenti sono in ora italiana).

    Pydantic da solo accetterebbe anche "14:00:30" o "14:00+01:00": li rifiutiamo con 422 DATI_NON_VALIDI.
    Un orario impossibile come "25:00" lo rifiuta già Pydantic (time_parsing).
    """
    if orario.second or orario.microsecond or orario.tzinfo is not None:
        raise ValueError("deve essere un orario valido (HH:MM)")
    return orario


# Orario ricorrente in INGRESSO, es. "14:00". Pydantic lo trasforma in un oggetto `time` di Python.
OrarioRichiesta = Annotated[time, AfterValidator(solo_ore_e_minuti)]

# Orario ricorrente in USCITA: senza PlainSerializer Pydantic scriverebbe "14:00:00"; docs/03 vuole "14:00".
OrarioRisposta = Annotated[time, PlainSerializer(lambda orario: orario.strftime("%H:%M"), return_type=str)]


class IndisponibilitaCrea(BaseModel):
    """Corpo di POST /dipendenti/{id}/indisponibilita, es. {"giorno_settimana": 1, "inizio": "14:00", "fine": "18:00"}.

    Il dipendente è nell'indirizzo, non nel corpo. Il controllo fine > inizio lo fa la rotta (422 ORARIO_NON_VALIDO).
    """

    giorno_settimana: GiornoSettimana
    inizio: OrarioRichiesta
    fine: OrarioRichiesta


class IndisponibilitaModifica(BaseModel):
    """Corpo di PATCH /indisponibilita/{id}: i campi assenti restano invariati."""

    giorno_settimana: GiornoSettimana | None = None
    inizio: OrarioRichiesta | None = None
    fine: OrarioRichiesta | None = None


class IndisponibilitaRisposta(BaseModel):
    """Una fascia nelle risposte: {"id": 5, "dipendente_id": 1, "giorno_settimana": 1, "inizio": "14:00", "fine": "18:00"}."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    dipendente_id: int
    giorno_settimana: int
    inizio: OrarioRisposta
    fine: OrarioRisposta


# --- Fabbisogno (US-06) ----------------------------------------------------------------------------

# Numero minimo di persone che servono nella fascia: 0 o più (minimo -1 → 422 DATI_NON_VALIDI).
Minimo = Annotated[int, Field(ge=0)]


class FabbisognoCrea(BaseModel):
    """Corpo di POST /fabbisogno, es.
    {"giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza_id": 2, "minimo": 2}

    I controlli che servono il DB o più campi insieme li fa la rotta: competenza esistente (404),
    fine > inizio (422 ORARIO_NON_VALIDO), nessuna sovrapposizione (409 FABBISOGNO_SOVRAPPOSTO).
    """

    giorno_settimana: GiornoSettimana
    inizio: OrarioRichiesta
    fine: OrarioRichiesta
    competenza_id: int
    minimo: Minimo


class FabbisognoModifica(BaseModel):
    """Corpo di PATCH /fabbisogno/{id}: i campi assenti restano invariati."""

    giorno_settimana: GiornoSettimana | None = None
    inizio: OrarioRichiesta | None = None
    fine: OrarioRichiesta | None = None
    competenza_id: int | None = None
    minimo: Minimo | None = None


class FabbisognoRisposta(BaseModel):
    """Una riga nelle risposte:
    {"id": 3, "giorno_settimana": 0, "inizio": "12:00", "fine": "15:00", "competenza": {"id": 2, "nome": "Cucina"}, "minimo": 2}

    In ingresso si manda `competenza_id`, in uscita c'è l'oggetto `competenza` completo (preso dalla relationship),
    così il frontend può mostrare il nome senza una seconda chiamata.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    giorno_settimana: int
    inizio: OrarioRisposta
    fine: OrarioRisposta
    competenza: CompetenzaRisposta
    minimo: int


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
