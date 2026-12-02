"""Test delle funzioni pure di app/servizi/dipendenti.py (niente DB)."""

from app.servizi.dipendenti import competenze_mancanti, nome_completo, trova_titolare_matricola


def test_nome_completo() -> None:
    assert nome_completo("Mario", "Rossi") == "Mario Rossi"


def test_trova_titolare_matricola() -> None:
    esistenti = [(1, "D001"), (2, "D002")]

    assert trova_titolare_matricola("D002", esistenti) == 2
    assert trova_titolare_matricola("D003", esistenti) is None


def test_trova_titolare_non_conta_il_dipendente_che_sto_modificando() -> None:
    esistenti = [(1, "D001"), (2, "D002")]

    assert trova_titolare_matricola("D001", esistenti, escludi_id=1) is None
    assert trova_titolare_matricola("D002", esistenti, escludi_id=1) == 2


def test_competenze_mancanti() -> None:
    assert competenze_mancanti([1, 2], {1, 2, 3}) == []
    assert competenze_mancanti([2, 7, 7, 5], {1, 2, 3}) == [7, 5]
    assert competenze_mancanti([], {1}) == []
