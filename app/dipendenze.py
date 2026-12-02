"""Dipendenze riusabili dalle rotte con Depends(...): chi è l'utente che fa la richiesta.

Esempio d'uso in una rotta:

    @router.get("/me")
    def utente_collegato(utente: Utente = Depends(utente_corrente)): ...

FastAPI esegue utente_corrente PRIMA della rotta: se il token non va bene la rotta non parte nemmeno
e il client riceve 401 nel formato unico.
"""

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.errori import ErroreApp
from app.modelli import Utente
from app.sicurezza import leggi_token

# HTTPBearer legge l'header "Authorization: Bearer <token>" e fa comparire il pulsante "Authorize" in /docs.
# auto_error=False: se l'header manca NON solleva un suo errore (401 o 403 a seconda della versione di FastAPI)
# ma restituisce None, così l'errore lo creiamo noi, sempre uguale: 401 NON_AUTENTICATO.
schema_bearer = HTTPBearer(auto_error=False)


def non_autenticato() -> ErroreApp:
    return ErroreApp(401, "NON_AUTENTICATO", "Devi effettuare l'accesso.")


def utente_corrente(
    credenziali: HTTPAuthorizationCredentials | None = Depends(schema_bearer),
    db: Session = Depends(get_db),
) -> Utente:
    """Restituisce l'utente del token, oppure lancia 401.

    - header assente, token manomesso o utente non più esistente -> 401 NON_AUTENTICATO
    - token scaduto                                              -> 401 TOKEN_SCADUTO
    """
    if credenziali is None:
        raise non_autenticato()

    try:
        payload = leggi_token(credenziali.credentials)
    except jwt.ExpiredSignatureError:
        # Va prima di InvalidTokenError: è un suo caso particolare, ma merita un messaggio diverso.
        raise ErroreApp(401, "TOKEN_SCADUTO", "La sessione è scaduta: effettua di nuovo l'accesso.")
    except jwt.InvalidTokenError:
        raise non_autenticato()

    # "sub" contiene l'id dell'utente come testo: se non è un numero il token non è nostro.
    try:
        utente_id = int(payload["sub"])
    except ValueError:
        raise non_autenticato()

    utente = db.get(Utente, utente_id)
    if utente is None:  # token valido ma l'account nel frattempo è stato cancellato (es. seed rilanciato)
        raise non_autenticato()
    return utente


# --- Controllo del ruolo (T08) ----------------------------------------------------------------------
# Catena di Depends: solo_responsabile chiede a FastAPI l'utente con Depends(utente_corrente).
# Quindi FastAPI esegue PRIMA utente_corrente (token assente o non valido -> 401) e POI il controllo del ruolo
# (ruolo sbagliato -> 403). 401 = "non so chi sei", 403 = "so chi sei, ma non puoi farlo".


def permesso_negato() -> ErroreApp:
    return ErroreApp(403, "PERMESSO_NEGATO", "Non hai i permessi per questa operazione.")


def solo_responsabile(utente: Utente = Depends(utente_corrente)) -> Utente:
    """Lascia passare solo il responsabile; un dipendente riceve 403 PERMESSO_NEGATO."""
    if utente.ruolo_accesso != "responsabile":
        raise permesso_negato()
    return utente


def solo_dipendente(utente: Utente = Depends(utente_corrente)) -> Utente:
    """Lascia passare solo un dipendente (servirà per GET /me/turni); il responsabile riceve 403."""
    if utente.ruolo_accesso != "dipendente":
        raise permesso_negato()
    return utente
