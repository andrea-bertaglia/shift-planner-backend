"""Punto di ingresso del backend: crea l'app FastAPI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import impostazioni

app = FastAPI(title="Shift Planner API")

# CORS: il browser blocca le chiamate da un'origine diversa (frontend su :3000, backend su :8000)
# a meno che il backend non le autorizzi. Autorizziamo solo l'indirizzo del frontend preso dal .env.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[impostazioni.frontend_url],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/salute")
def salute() -> dict[str, str]:
    """Controllo che il backend sia acceso."""
    return {"stato": "ok"}
