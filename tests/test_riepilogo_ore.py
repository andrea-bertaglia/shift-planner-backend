"""Test di app/servizi/riepilogo_ore.py: ore pianificate della settimana e avviso MONTE_ORE_SUPERATO.

Niente DB: oggetti modello creati in memoria (come in test_validazione.py).
Settimana di riferimento: lunedì 07/12/2026 → lunedì 14/12/2026.
"""

from datetime import date, datetime
from decimal import Decimal

from app.modelli import Dipendente, Turno
from app.servizi.riepilogo_ore import calcola_riepilogo_ore, numero, problemi_monte_ore
from app.servizi.tempo import ROMA

SETTIMANA = date(2026, 12, 7)


def roma(mese: int, giorno: int, ora: int, minuti: int = 0) -> datetime:
    return datetime(2026, mese, giorno, ora, minuti, tzinfo=ROMA)


def dipendente(id: int, matricola: str, monte_ore: int = 40, attivo: bool = True) -> Dipendente:
    return Dipendente(id=id, matricola=matricola, nome="Mario", cognome="Rossi",
                      monte_ore=Decimal(monte_ore), attivo=attivo)


def turno(dipendente_id: int | None, inizio: datetime, fine: datetime) -> Turno:
    return Turno(dipendente_id=dipendente_id, competenza_id=1, inizio=inizio, fine=fine)


MARIO = dipendente(1, "D001")


def cinque_turni_da_8_ore(dipendente_id: int = 1) -> list[Turno]:
    """Da lunedì 07/12 a venerdì 11/12, 09:00–17:00: 40 ore esatte."""
    return [turno(dipendente_id, roma(12, giorno, 9), roma(12, giorno, 17)) for giorno in range(7, 12)]


# --- calcola_riepilogo_ore --------------------------------------------------------------------------------


def test_somma_le_ore_dei_turni_della_settimana() -> None:
    righe = calcola_riepilogo_ore(cinque_turni_da_8_ore(), [MARIO], SETTIMANA)

    assert len(righe) == 1
    riga = righe[0]
    assert (riga.dipendente_id, riga.matricola, riga.nome_completo) == (1, "D001", "Mario Rossi")
    assert riga.ore_pianificate == Decimal(40)
    assert riga.monte_ore == Decimal(40)
    assert riga.differenza == Decimal(0)


def test_mezz_ore_contate_esatte() -> None:
    righe = calcola_riepilogo_ore([turno(1, roma(12, 7, 9), roma(12, 7, 13, 30))], [MARIO], SETTIMANA)
    assert righe[0].ore_pianificate == Decimal("4.5")
    assert righe[0].differenza == Decimal("-35.5")  # negativa: ore ancora libere


def test_turno_oltre_la_mezzanotte_conta_tutto_nella_settimana_di_inizio() -> None:
    # Domenica 13/12 22:00 → lunedì 14/12 02:00: 4 ore, tutte nella settimana del 07/12.
    notte = turno(1, roma(12, 13, 22), roma(12, 14, 2))

    assert calcola_riepilogo_ore([notte], [MARIO], SETTIMANA)[0].ore_pianificate == Decimal(4)
    assert calcola_riepilogo_ore([notte], [MARIO], date(2026, 12, 14))[0].ore_pianificate == Decimal(0)


def test_turni_di_altre_settimane_non_contano() -> None:
    # Domenica 06/12 22:00 → lunedì 07/12 02:00 inizia nella settimana PRIMA: non conta qui.
    turni = [turno(1, roma(12, 6, 22), roma(12, 7, 2)), turno(1, roma(12, 14, 9), roma(12, 14, 13))]
    assert calcola_riepilogo_ore(turni, [MARIO], SETTIMANA)[0].ore_pianificate == Decimal(0)


def test_turni_da_assegnare_non_contano() -> None:
    righe = calcola_riepilogo_ore([turno(None, roma(12, 7, 9), roma(12, 7, 17))], [MARIO], SETTIMANA)
    assert righe[0].ore_pianificate == Decimal(0)


def test_attivi_sempre_inattivi_solo_se_hanno_turni_ordinati_per_matricola() -> None:
    paolo = dipendente(4, "D004")
    luca_inattivo = dipendente(7, "D007", attivo=False)
    sara_inattiva_con_turni = dipendente(3, "D003", attivo=False)
    turni = [turno(3, roma(12, 8, 9), roma(12, 8, 13))]

    righe = calcola_riepilogo_ore(turni, [paolo, luca_inattivo, sara_inattiva_con_turni, MARIO], SETTIMANA)

    assert [riga.matricola for riga in righe] == ["D001", "D003", "D004"]


# --- problemi_monte_ore -----------------------------------------------------------------------------------


def test_monte_ore_raggiunto_esattamente_nessun_avviso() -> None:
    riepilogo = calcola_riepilogo_ore(cinque_turni_da_8_ore(), [MARIO], SETTIMANA)
    assert problemi_monte_ore(riepilogo) == []


def test_monte_ore_superato_avviso() -> None:
    turni = cinque_turni_da_8_ore() + [turno(1, roma(12, 12, 9), roma(12, 12, 12))]  # + sabato 3 ore = 43
    problemi = problemi_monte_ore(calcola_riepilogo_ore(turni, [MARIO], SETTIMANA))

    assert [(p.codice, p.gravita) for p in problemi] == [("MONTE_ORE_SUPERATO", "avviso")]
    assert problemi[0].dipendente_id == 1
    assert problemi[0].turno_id is None
    assert problemi[0].dettagli == {"ore_pianificate": 43, "monte_ore": 40}


def test_messaggio_monte_ore_come_docs() -> None:
    turni = cinque_turni_da_8_ore() + [turno(1, roma(12, 12, 9), roma(12, 12, 12))]
    problema = problemi_monte_ore(calcola_riepilogo_ore(turni, [MARIO], SETTIMANA))[0]
    assert problema.messaggio == "Mario Rossi (D001) ha 43 ore pianificate su 40 di contratto (+3)."


def test_numero_json_senza_decimali_inutili() -> None:
    assert numero(Decimal("45.00")) == 45
    assert isinstance(numero(Decimal("45.00")), int)
    assert numero(Decimal("37.50")) == 37.5
