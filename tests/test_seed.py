"""Test del seed: girano SOLO sul database shift_planner_test (fixture `db` di conftest.py)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Fabbisogno, Indisponibilita, Settimana, Turno, Utente
from app.sicurezza import verifica_password
from seed import lunedi_corrente, popola


def conta(db: Session, modello: type) -> int:
    return db.scalar(select(func.count()).select_from(modello))


def test_seed_crea_venti_dipendenti_di_cui_uno_inattivo(db: Session) -> None:
    popola(db)

    assert conta(db, Dipendente) == 20
    inattivi = db.scalars(select(Dipendente).where(Dipendente.attivo.is_(False))).all()
    assert len(inattivi) == 1


def test_seed_crea_le_tre_competenze(db: Session) -> None:
    popola(db)

    nomi = db.scalars(select(Competenza.nome).order_by(Competenza.nome)).all()
    assert nomi == ["Cassa", "Cucina", "Sala"]


def test_seed_crea_indisponibilita_e_fabbisogno(db: Session) -> None:
    popola(db)

    assert 5 <= conta(db, Indisponibilita) <= 6
    assert conta(db, Fabbisogno) == 7 * 2 * 3  # 7 giorni x pranzo/cena x 3 competenze


def test_settimana_demo_inizia_di_lunedi_e_ha_turni(db: Session) -> None:
    popola(db)

    settimana = db.scalars(select(Settimana)).one()
    assert settimana.data_inizio == lunedi_corrente()
    assert settimana.data_inizio.weekday() == 0  # 0 = lunedì
    assert len(settimana.turni) > 0


def test_settimana_demo_ha_almeno_un_turno_da_assegnare(db: Session) -> None:
    popola(db)

    da_assegnare = db.scalars(select(Turno).where(Turno.dipendente_id.is_(None))).all()
    assert len(da_assegnare) >= 1


def test_turni_demo_senza_errori_bloccanti_di_competenza_o_inattivi(db: Session) -> None:
    # La demo deve contenere solo AVVISI: un turno con un errore bloccante l'API non lo salverebbe mai.
    popola(db)

    for turno in db.scalars(select(Turno).where(Turno.dipendente_id.is_not(None))):
        assert turno.dipendente.attivo
        assert turno.competenza in turno.dipendente.competenze


def test_seed_si_puo_rilanciare(db: Session) -> None:
    popola(db)
    popola(db)  # la seconda volta svuota e ripopola senza errori (niente matricole doppie)

    assert conta(db, Dipendente) == 20
    assert conta(db, Settimana) == 1
    assert conta(db, Utente) == 2  # anche gli account vengono ricreati, non duplicati
    assert db.scalars(select(Dipendente.id).where(Dipendente.matricola == "D001")).one() == 1


def test_seed_crea_gli_account_demo_con_password_in_hash(db: Session) -> None:
    popola(db)

    responsabile = db.scalars(select(Utente).where(Utente.email == "responsabile@demo.it")).one()
    assert responsabile.ruolo_accesso == "responsabile"
    assert responsabile.dipendente is None

    mario = db.scalars(select(Utente).where(Utente.email == "mario.rossi@demo.it")).one()
    assert mario.ruolo_accesso == "dipendente"
    assert mario.dipendente.matricola == "D001"

    for utente in (responsabile, mario):
        assert utente.password_hash != "demo1234"  # mai in chiaro
        assert verifica_password("demo1234", utente.password_hash)
