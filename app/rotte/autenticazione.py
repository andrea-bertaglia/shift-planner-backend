"""Rotte dell'accesso (US-01): POST /login e GET /me.

Come funziona il login:
1. il client manda email e password a POST /login;
2. se sono giuste riceve un token JWT (valido 8 ore);
3. nelle richieste successive lo rimanda nell'header "Authorization: Bearer <token>";
4. GET /me usa Depends(utente_corrente) per sapere chi è (qualunque ruolo); le rotte gestionali usano
   solo_responsabile (vedi app/dipendenze.py).
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dipendenze import utente_corrente
from app.errori import ErroreApp
from app.modelli import Utente
from app.schemi import LoginRichiesta, LoginRisposta, UtenteRisposta
from app.sicurezza import crea_token, verifica_password

router = APIRouter(tags=["Accesso"])


@router.post("/login", response_model=LoginRisposta)
def login(dati: LoginRichiesta, db: Session = Depends(get_db)) -> LoginRisposta:
    # L'email si confronta senza distinguere maiuscole e minuscole e senza spazi ai bordi:
    # "Responsabile@Demo.it " è lo stesso indirizzo di "responsabile@demo.it" (capita spesso dal telefono).
    email = dati.email.strip().lower()
    utente = db.scalars(select(Utente).where(func.lower(Utente.email) == email)).first()

    # Stesso errore se l'email non esiste o se la password è sbagliata:
    # così chi prova a indovinare non scopre quali email sono registrate.
    if utente is None or not verifica_password(dati.password, utente.password_hash):
        raise ErroreApp(401, "CREDENZIALI_ERRATE", "Email o password non corretti.")

    token = crea_token(utente.id, utente.ruolo_accesso)
    return LoginRisposta(access_token=token, utente=UtenteRisposta.model_validate(utente))


@router.get("/me", response_model=UtenteRisposta)
def utente_collegato(utente: Utente = Depends(utente_corrente)) -> Utente:
    """L'utente a cui appartiene il token (per un dipendente, con i suoi dati anagrafici)."""
    return utente
