from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente


def test_inserisce_e_rilegge_un_dipendente(db: Session) -> None:
    db.add(Dipendente(matricola="D999", nome="Mario", cognome="Rossi", monte_ore=Decimal("37.5")))
    db.commit()
    db.expunge_all()  # svuota la memoria della sessione: la lettura sotto va davvero sul database

    letto = db.scalars(select(Dipendente).where(Dipendente.matricola == "D999")).one()

    assert letto.id is not None
    assert letto.nome == "Mario"
    assert letto.cognome == "Rossi"
    assert letto.monte_ore == Decimal("37.50")
    assert letto.attivo is True  # default del database


def test_dipendente_con_competenze(db: Session) -> None:
    cassa = Competenza(nome="Cassa")
    db.add(Dipendente(matricola="D998", nome="Anna", cognome="Bianchi", monte_ore=Decimal("20"), competenze=[cassa]))
    db.commit()
    db.expunge_all()

    letto = db.scalars(select(Dipendente).where(Dipendente.matricola == "D998")).one()

    assert [c.nome for c in letto.competenze] == ["Cassa"]


def test_ogni_test_parte_dal_database_vuoto(db: Session) -> None:
    # i dipendenti inseriti dai test precedenti sono stati annullati dal rollback della fixture
    assert db.scalars(select(Dipendente)).all() == []
