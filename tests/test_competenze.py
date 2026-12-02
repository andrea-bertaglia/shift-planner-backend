"""Test delle funzioni pure di app/servizi/competenze.py (niente DB)."""

from app.servizi.competenze import descrivi_utilizzi, stesso_nome, trova_omonima


def test_stesso_nome_ignora_maiuscole_e_spazi_ai_bordi() -> None:
    assert stesso_nome("Cassa", " cASSA ")
    assert not stesso_nome("Cassa", "Casse")


def test_trova_omonima_restituisce_il_nome_esistente() -> None:
    esistenti = [(1, "Cassa"), (2, "Cucina")]

    assert trova_omonima("cucina", esistenti) == "Cucina"
    assert trova_omonima("Sala", esistenti) is None


def test_trova_omonima_non_conta_la_competenza_che_sto_modificando() -> None:
    esistenti = [(1, "cassa"), (2, "Cucina")]

    assert trova_omonima("Cassa", esistenti, escludi_id=1) is None
    assert trova_omonima("Cucina", esistenti, escludi_id=1) == "Cucina"


def test_competenza_non_usata_non_ha_utilizzi() -> None:
    assert descrivi_utilizzi(dipendenti=0, turni=0, fabbisogno=0) is None


def test_descrivi_utilizzi_elenca_solo_dove_e_usata() -> None:
    assert descrivi_utilizzi(dipendenti=4, turni=12, fabbisogno=0) == "4 dipendenti e 12 turni"
    assert descrivi_utilizzi(dipendenti=0, turni=0, fabbisogno=1) == "1 riga di fabbisogno"
    assert descrivi_utilizzi(dipendenti=1, turni=1, fabbisogno=2) == "1 dipendente, 1 turno e 2 righe di fabbisogno"
