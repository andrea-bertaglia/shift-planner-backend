"""Sicurezza: hash delle password (pwdlib) e token JWT (pyjwt).

Qui ci sono solo funzioni "tecniche", senza database e senza FastAPI:
- la password non si salva mai in chiaro, ma come hash (una stringa da cui non si torna indietro);
- il token JWT è un testo firmato con `jwt_secret`: chi non conosce il segreto non può falsificarlo.
"""

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import impostazioni

# Algoritmo di firma del JWT: HS256 = firma con un segreto condiviso (jwt_secret).
ALGORITMO_JWT = "HS256"

# Gestore delle password con le impostazioni consigliate da pwdlib (algoritmo argon2).
gestore_password = PasswordHash.recommended()


def calcola_hash_password(password: str) -> str:
    """Trasforma la password in un hash da salvare nel DB, es. "demo1234" -> "$argon2id$v=19$...".

    Ogni chiamata dà un hash diverso (c'è un "sale" casuale), ma verifica_password lo riconosce lo stesso.
    """
    return gestore_password.hash(password)


def verifica_password(password: str, password_hash: str) -> bool:
    """True se la password scritta dall'utente corrisponde all'hash salvato."""
    return gestore_password.verify(password, password_hash)


def crea_token(utente_id: int, ruolo: str) -> str:
    """Crea il JWT dell'utente, valido per `jwt_scadenza_ore` ore.

    Contenuto (payload) del token:
      sub   = id dell'utente (il JWT lo vuole come testo, quindi "1" e non 1)
      ruolo = "responsabile" oppure "dipendente"
      exp   = momento di scadenza: dopo, pyjwt rifiuta il token da solo
    """
    scadenza = datetime.now(timezone.utc) + timedelta(hours=impostazioni.jwt_scadenza_ore)
    payload = {"sub": str(utente_id), "ruolo": ruolo, "exp": scadenza}
    return jwt.encode(payload, impostazioni.jwt_secret, algorithm=ALGORITMO_JWT)


def leggi_token(token: str) -> dict:
    """Controlla firma e scadenza del token e ne restituisce il payload.

    Se qualcosa non va lancia le eccezioni di pyjwt (le traduce in errori 401 app/dipendenze.py):
      jwt.ExpiredSignatureError -> token scaduto
      jwt.InvalidTokenError     -> token manomesso o non valido (ExpiredSignatureError ne è un caso particolare)
    """
    return jwt.decode(
        token,
        impostazioni.jwt_secret,
        algorithms=[ALGORITMO_JWT],
        options={"require": ["sub", "exp"]},  # un token senza id o senza scadenza non è valido
    )
