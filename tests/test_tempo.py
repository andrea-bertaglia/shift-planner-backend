"""Test delle funzioni pure di app/servizi/tempo.py (niente DB)."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.servizi.tempo import fine_dopo_inizio, giorno_con_articolo, nome_giorno, si_sovrappongono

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


# --- si_sovrappongono (T10) ----------------------------------------------------------------------------


def test_fasce_che_si_accavallano_si_sovrappongono() -> None:
    assert si_sovrappongono(time(12, 0), time(15, 0), time(14, 0), time(16, 0))
    assert si_sovrappongono(time(14, 0), time(16, 0), time(12, 0), time(15, 0))  # l'ordine non conta


def test_fascia_contenuta_in_un_altra_si_sovrappone() -> None:
    assert si_sovrappongono(time(12, 0), time(15, 0), time(13, 0), time(14, 0))
    assert si_sovrappongono(time(12, 0), time(15, 0), time(12, 0), time(15, 0))  # fasce identiche


def test_fasce_adiacenti_non_si_sovrappongono() -> None:
    # [12:00, 15:00) e [15:00, 18:00): alle 15:00 la prima è già finita.
    assert not si_sovrappongono(time(12, 0), time(15, 0), time(15, 0), time(18, 0))
    assert not si_sovrappongono(time(15, 0), time(18, 0), time(12, 0), time(15, 0))


def test_fasce_lontane_non_si_sovrappongono() -> None:
    assert not si_sovrappongono(time(12, 0), time(15, 0), time(19, 0), time(23, 0))


def test_sovrapposizione_funziona_anche_con_data_e_ora() -> None:
    a_inizio = datetime(2026, 12, 7, 9, 0, tzinfo=ROMA)
    a_fine = datetime(2026, 12, 7, 14, 0, tzinfo=ROMA)
    b_fine = datetime(2026, 12, 7, 18, 0, tzinfo=ROMA)
    assert si_sovrappongono(a_inizio, a_fine, datetime(2026, 12, 7, 13, 0, tzinfo=ROMA), b_fine)
    assert not si_sovrappongono(a_inizio, a_fine, a_fine, b_fine)  # 09–14 e 14–18: adiacenti


# --- nome_giorno (T10) ---------------------------------------------------------------------------------


def test_nome_giorno() -> None:
    assert nome_giorno(0) == "lunedì"
    assert nome_giorno(2) == "mercoledì"
    assert nome_giorno(6) == "domenica"


def test_giorno_con_articolo() -> None:
    assert giorno_con_articolo(0) == "il lunedì"
    assert giorno_con_articolo(5) == "il sabato"
    assert giorno_con_articolo(6) == "la domenica"  # domenica è femminile
