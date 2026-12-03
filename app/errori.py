"""Errori "parlanti": un unico formato JSON per tutte le risposte di errore (vedi docs/05-errori.md).

Formato:
    {"errore": {"codice": "MAIUSCOLO_CON_UNDERSCORE", "messaggio": "Frase in italiano.", "dettagli": {...}}}
"""

from datetime import time
from typing import Any

from fastapi.responses import JSONResponse


class ErroreApp(Exception):
    """Errore previsto dall'applicazione: diventa una risposta JSON nel formato unico.

    Nelle rotte si usa sempre `raise ErroreApp(...)`, mai `HTTPException`. Esempio:
        raise ErroreApp(409, "MATRICOLA_GIA_USATA", "La matricola D001 è già assegnata a Mario Rossi.")
    """

    def __init__(self, status: int, codice: str, messaggio: str, dettagli: dict | None = None):
        super().__init__(messaggio)
        self.status = status
        self.codice = codice
        self.messaggio = messaggio
        self.dettagli = dettagli or {}


def risposta_errore(
    status: int,
    codice: str,
    messaggio: str,
    dettagli: dict | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Costruisce la risposta JSON nel formato unico. La usano tutti i gestori in main.py."""
    contenuto = {"errore": {"codice": codice, "messaggio": messaggio, "dettagli": dettagli or {}}}
    return JSONResponse(status_code=status, content=contenuto, headers=headers)


# --- Risorsa non trovata (404) ----------------------------------------------------------------------

# Entità → (codice dell'errore, inizio della frase). Articolo e genere cambiano: "Il dipendente", "La competenza"...
ENTITA_NON_TROVATE: dict[str, tuple[str, str]] = {
    "dipendente": ("DIPENDENTE_NON_TROVATO", "Il dipendente"),
    "competenza": ("COMPETENZA_NON_TROVATA", "La competenza"),
    "indisponibilita": ("INDISPONIBILITA_NON_TROVATA", "L'indisponibilità"),
    "fabbisogno": ("FABBISOGNO_NON_TROVATO", "La riga di fabbisogno"),
    "turno": ("TURNO_NON_TROVATO", "Il turno"),
    "settimana": ("SETTIMANA_NON_TROVATA", "La settimana"),  # cercata per id (POST /turni)
}


def non_trovato(entita: str, id: int) -> ErroreApp:
    """Crea l'errore 404 per una risorsa cercata per id. Si usa con raise:

        raise non_trovato("competenza", 7)  →  404 COMPETENZA_NON_TROVATA "La competenza con id 7 non esiste."
    """
    codice, soggetto = ENTITA_NON_TROVATE[entita]
    return ErroreApp(404, codice, f"{soggetto} con id {id} non esiste.", {"id": id})


# --- Orario non valido (422) ------------------------------------------------------------------------


def orario_non_valido(inizio: time, fine: time) -> ErroreApp:
    """Crea l'errore 422 per una fascia con fine ≤ inizio (indisponibilità, fabbisogno). Si usa con raise:

        raise orario_non_valido(time(14), time(9))
        →  422 ORARIO_NON_VALIDO "L'orario di fine (09:00) deve essere successivo all'inizio (14:00)."
    """
    testo_inizio = inizio.strftime("%H:%M")
    testo_fine = fine.strftime("%H:%M")
    return ErroreApp(
        422,
        "ORARIO_NON_VALIDO",
        f"L'orario di fine ({testo_fine}) deve essere successivo all'inizio ({testo_inizio}).",
        {"inizio": testo_inizio, "fine": testo_fine},
    )


# --- Errori HTTP "standard" (rotta inesistente, token mancante, ...) -------------------------------

# Codice HTTP → (codice dell'errore, messaggio per l'utente).
ERRORI_HTTP: dict[int, tuple[str, str]] = {
    401: ("NON_AUTENTICATO", "Devi effettuare l'accesso."),
    403: ("PERMESSO_NEGATO", "Non hai i permessi per questa operazione."),
    404: ("RISORSA_NON_TROVATA", "La pagina richiesta non esiste."),
    405: ("METODO_NON_CONSENTITO", "Questa operazione non è disponibile per l'indirizzo richiesto."),
}

# Per i codici HTTP non elencati sopra (capitano di rado).
ERRORE_HTTP_GENERICO = ("ERRORE_HTTP", "La richiesta non può essere completata.")


# --- Errori di validazione di Pydantic (422) -------------------------------------------------------

# Pydantic scrive i messaggi in inglese: li traduciamo partendo dal "type" dell'errore.
# Le parti tra graffe ({ge}, {min_length}, ...) vengono dal campo "ctx" dell'errore.
# Le frasi vanno bene sia al maschile sia al femminile, perché seguono il nome del campo ("il nome", "la matricola").
MESSAGGI_VALIDAZIONE: dict[str, str] = {
    "missing": "è un dato obbligatorio",
    "greater_than_equal": "deve essere maggiore o uguale a {ge}",
    "greater_than": "deve essere maggiore di {gt}",
    "less_than_equal": "deve essere minore o uguale a {le}",
    "less_than": "deve essere minore di {lt}",
    "string_too_short": "deve avere almeno {min_length} caratteri",
    "string_too_long": "può avere al massimo {max_length} caratteri",
    "string_type": "deve essere un testo",
    "int_parsing": "deve essere un numero intero",
    "int_type": "deve essere un numero intero",
    "int_from_float": "deve essere un numero intero",
    "float_parsing": "deve essere un numero",
    "float_type": "deve essere un numero",
    "decimal_parsing": "deve essere un numero",
    "decimal_type": "deve essere un numero",
    "bool_parsing": "deve essere vero o falso",
    "bool_type": "deve essere vero o falso",
    "date_parsing": "deve essere una data valida (AAAA-MM-GG)",
    "date_from_datetime_parsing": "deve essere una data valida (AAAA-MM-GG)",
    "datetime_parsing": "deve essere una data e ora valida",
    "datetime_from_date_parsing": "deve essere una data e ora valida",
    "time_parsing": "deve essere un orario valido (HH:MM)",
    "literal_error": "deve essere uno di questi valori: {expected}",
    "enum": "deve essere uno di questi valori: {expected}",
    "list_type": "deve essere un elenco",
    "json_invalid": "contiene JSON non valido",
    "extra_forbidden": "non si può inviare",
}

# Campo dell'API → come si chiama nel messaggio per l'utente, con l'articolo.
NOMI_CAMPI: dict[str, str] = {
    "richiesta": "la richiesta",
    "email": "l'email",
    "password": "la password",
    "matricola": "la matricola",
    "nome": "il nome",
    "cognome": "il cognome",
    "monte_ore": "il monte ore",
    "attivo": "lo stato attivo",
    "competenze_ids": "l'elenco delle competenze",
    "giorno_settimana": "il giorno della settimana",
    "inizio": "l'inizio",
    "fine": "la fine",
    "minimo": "il minimo di persone",
    "data_inizio": "la data di inizio",
    "da": "la data di partenza",
    "conferma_avvisi": "la conferma degli avvisi",
    "settimana_id": "la settimana",
    "dipendente_id": "il dipendente",
    "competenza_id": "la competenza",
    "indisponibilita_id": "l'indisponibilità",
    "fabbisogno_id": "la riga di fabbisogno",
    "turno_id": "il turno",
}


def messaggio_campo(errore: dict[str, Any]) -> str:
    """Traduce in italiano un singolo errore di Pydantic (es. "deve essere maggiore o uguale a 0")."""
    tipo = errore.get("type", "")
    if tipo == "value_error":
        # Errori dei nostri validatori: il messaggio è già in italiano, togliamo il prefisso "Value error, ".
        return str(errore.get("msg", "")).removeprefix("Value error, ")
    modello = MESSAGGI_VALIDAZIONE.get(tipo, "ha un valore non valido")
    limiti = errore.get("ctx", {})
    if 1 in (limiti.get("min_length"), limiti.get("max_length")):
        modello = modello.replace("caratteri", "carattere")  # "almeno 1 carattere"
    try:
        return modello.format(**limiti)
    except (KeyError, IndexError):
        return "ha un valore non valido"


def nome_campo(errore: dict[str, Any]) -> str:
    """Nome tecnico del campo, per `dettagli.campi`. "loc" è es. ("body", "monte_ore"): togliamo "body"/"query"/"path"."""
    if errore.get("type") == "json_invalid":
        return "richiesta"  # qui "loc" contiene la posizione dell'errore nel testo, non un campo
    posizione = [str(parte) for parte in errore.get("loc", ())]
    if posizione and posizione[0] in ("body", "query", "path", "header", "cookie"):
        posizione = posizione[1:]
    return ".".join(posizione) or "richiesta"


def soggetto_campo(campo: str) -> str:
    """Il campo come si scrive nel messaggio per l'utente: "monte_ore" → "il monte ore".

    Per un elemento di un elenco ("competenze_ids.0") conta il nome dell'elenco.
    """
    return NOMI_CAMPI.get(campo.split(".")[0], f"il campo «{campo}»")
