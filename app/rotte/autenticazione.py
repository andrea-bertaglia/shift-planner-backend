"""Rotte dell'accesso (US-01): POST /login e GET /me. Più GET /me/turni, i turni del dipendente collegato (US-14).

Come funziona il login:
1. il client manda email e password a POST /login;
2. se sono giuste riceve un token JWT (valido 8 ore);
3. nelle richieste successive lo rimanda nell'header "Authorization: Bearer <token>";
4. GET /me usa Depends(utente_corrente) per sapere chi è (qualunque ruolo); le rotte gestionali usano
   solo_responsabile (vedi app/dipendenze.py).
"""

from datetime import date, datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dipendenze import solo_dipendente, utente_corrente
from app.errori import ErroreApp
from app.modelli import Settimana, Turno, Utente
from app.rotte.settimane import adesso
from app.schemi import LoginRichiesta, LoginRisposta, MioTurnoRisposta, UtenteRisposta
from app.servizi.settimane import modificato_dopo_pubblicazione
from app.servizi.tempo import ROMA, in_ora_italiana, lunedi_della_settimana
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


@router.get("/me/turni", response_model=list[MioTurnoRisposta])
def miei_turni(
    da: date | None = None, db: Session = Depends(get_db), utente: Utente = Depends(solo_dipendente)
) -> list[MioTurnoRisposta]:
    """I turni del dipendente collegato nelle settimane pubblicate, in ordine di inizio.

    `da` (facoltativo): solo i turni che INIZIANO da quel giorno in poi, in ora italiana.
    Se manca si parte dal lunedì della settimana corrente.
    """
    if da is None:
        da = lunedi_della_settimana(in_ora_italiana(adesso()).date())
    mezzanotte = datetime.combine(da, time(0, 0), tzinfo=ROMA)

    turni = db.scalars(
        select(Turno)
        .join(Turno.settimana)
        # Il dipendente viene dal token, mai da un parametro: nessuno può chiedere i turni di un altro.
        .where(Turno.dipendente_id == utente.dipendente_id,
               Settimana.stato == "pubblicata",
               Turno.inizio >= mezzanotte)
        .order_by(Turno.inizio, Turno.id)
        # Competenze e settimane si caricano con una query ciascuna, non una per ogni turno.
        .options(selectinload(Turno.competenza), selectinload(Turno.settimana))
    )
    return [
        MioTurnoRisposta(
            id=turno.id,
            inizio=turno.inizio,
            fine=turno.fine,
            competenza=turno.competenza,
            modificato_dopo_pubblicazione=modificato_dopo_pubblicazione(
                turno.settimana.stato, turno.settimana.pubblicata_il, turno.aggiornato_il
            ),
            aggiornato_il=turno.aggiornato_il,
        )
        for turno in turni
    ]
