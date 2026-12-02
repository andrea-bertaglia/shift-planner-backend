"""Test delle funzioni pure di app/servizi/tempo.py (niente DB)."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.servizi.tempo import fine_dopo_inizio

ROMA = ZoneInfo("Europe/Rome")


def test_fine_dopo_inizio_e_valida() -> None:
    assert fine_dopo_inizio(time(14, 0), time(18, 0))
    assert fine_dopo_inizio(time(14, 0), time(14, 1))  # basta un minuto


def test_fine_uguale_a_inizio_non_e_valida() -> None:
    # Una fascia di durata zero non ha senso: fine deve essere STRETTAMENTE dopo inizio.
    assert not fine_dopo_inizio(time(14, 0), time(14, 0))


def test_fine_prima_di_inizio_non_e_valida() -> None:
    assert not fine_dopo_inizio(time(14, 0), time(9, 0))


def test_fasce_non_attraversano_la_mezzanotte() -> None:
    # 22:00–02:00 con i soli orari risulta fine < inizio: va divisa in due righe (docs/02).
    assert not fine_dopo_inizio(time(22, 0), time(2, 0))
    assert fine_dopo_inizio(time(22, 0), time(23, 59))


def test_funziona_anche_con_data_e_ora() -> None:
    # La stessa funzione servirà per i turni (datetime con fuso), che invece possono superare la mezzanotte.
    inizio = datetime(2026, 12, 7, 22, 0, tzinfo=ROMA)
    assert fine_dopo_inizio(inizio, datetime(2026, 12, 8, 2, 0, tzinfo=ROMA))
    assert not fine_dopo_inizio(inizio, inizio)
