"""Punto di ingresso del backend: crea l'app FastAPI."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import impostazioni
from app.errori import (
    ERRORE_HTTP_GENERICO,
    ERRORI_HTTP,
    ErroreApp,
    messaggio_campo,
    nome_campo,
    risposta_errore,
    soggetto_campo,
)
from app.rotte import autenticazione, competenze, dipendenti, fabbisogno, indisponibilita, settimane, turni

logger = logging.getLogger(__name__)

app = FastAPI(title="Shift Planner API")

# CORS: il browser blocca le chiamate da un'origine diversa (frontend su :3000, backend su :8000)
# a meno che il backend non le autorizzi. Autorizziamo solo l'indirizzo del frontend preso dal .env.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[impostazioni.frontend_url],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


# --- Gestori degli errori: trasformano ogni eccezione nel formato unico (docs/05-errori.md) ---------


@app.exception_handler(ErroreApp)
def gestisci_errore_app(request: Request, errore: ErroreApp) -> JSONResponse:
    """1. Errori previsti, lanciati da noi con `raise ErroreApp(...)`."""
    return risposta_errore(errore.status, errore.codice, errore.messaggio, errore.dettagli)


@app.exception_handler(RequestValidationError)
def gestisci_dati_non_validi(request: Request, errore: RequestValidationError) -> JSONResponse:
    """2. Dati malformati (li scopre Pydantic): 422 DATI_NON_VALIDI con l'elenco dei campi sbagliati."""
    campi = [{"campo": nome_campo(e), "messaggio": messaggio_campo(e)} for e in errore.errors()]
    elenco = "; ".join(f"{soggetto_campo(c['campo'])} {c['messaggio']}" for c in campi)
    return risposta_errore(422, "DATI_NON_VALIDI", f"Alcuni dati non sono validi: {elenco}.", {"campi": campi})


@app.exception_handler(StarletteHTTPException)
def gestisci_errore_http(request: Request, errore: StarletteHTTPException) -> JSONResponse:
    """3. Errori HTTP generati da FastAPI/Starlette (rotta inesistente, token mancante di HTTPBearer, ...)."""
    codice, messaggio = ERRORI_HTTP.get(errore.status_code, ERRORE_HTTP_GENERICO)
    # Gli header vanno conservati (es. "WWW-Authenticate" nelle risposte 401).
    return risposta_errore(errore.status_code, codice, messaggio, headers=errore.headers)


@app.exception_handler(Exception)
def gestisci_errore_imprevisto(request: Request, errore: Exception) -> JSONResponse:
    """4. Qualsiasi altro errore è un bug: l'utente vede un messaggio generico, i dettagli vanno solo nel log."""
    logger.error("Errore imprevisto su %s %s", request.method, request.url.path, exc_info=errore)
    return risposta_errore(
        500,
        "ERRORE_INTERNO",
        "Si è verificato un errore imprevisto. Riprova; se il problema continua contatta l'assistenza.",
    )


# --- Rotte ----------------------------------------------------------------------------------------


@app.get("/salute")
def salute() -> dict[str, str]:
    """Controllo che il backend sia acceso."""
    return {"stato": "ok"}


# Ogni file in app/rotte/ ha un router con le rotte del suo argomento: qui li aggiungiamo all'app.
app.include_router(autenticazione.router)
app.include_router(competenze.router)
app.include_router(dipendenti.router)
app.include_router(indisponibilita.router)
app.include_router(fabbisogno.router)
app.include_router(settimane.router)
app.include_router(turni.router)
