"""Test delle funzioni pure di app/servizi/tempo.py (niente DB)."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest

from app.servizi.tempo import (
    ROMA,
    appartiene_alla_settimana,
    durata_ore,
    fascia_del_giorno,
    fine_dopo_inizio,
    giorno_con_articolo,
    in_ora_italiana,
    limiti_settimana,
    lunedi_della_settimana,
    nome_giorno,
    si_sovrappongono,
)

UTC = timezone.utc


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


# --- Turni con data e ora: adiacenti, sovrapposti, mezzanotte (T11) ------------------------------------


def test_turni_adiacenti_non_si_sovrappongono() -> None:
    # Lunedì 07/12/2026: 09–14 e 14–18. Alle 14:00 il primo è finito, il secondo inizia.
    nove, quattordici = datetime(2026, 12, 7, 9, 0, tzinfo=ROMA), datetime(2026, 12, 7, 14, 0, tzinfo=ROMA)
    diciotto = datetime(2026, 12, 7, 18, 0, tzinfo=ROMA)
    assert not si_sovrappongono(nove, quattordici, quattordici, diciotto)


def test_turni_sovrapposti() -> None:
    # 09–14 e 13–18: l'ora 13–14 è in comune.
    assert si_sovrappongono(
        datetime(2026, 12, 7, 9, 0, tzinfo=ROMA),
        datetime(2026, 12, 7, 14, 0, tzinfo=ROMA),
        datetime(2026, 12, 7, 13, 0, tzinfo=ROMA),
        datetime(2026, 12, 7, 18, 0, tzinfo=ROMA),
    )


def test_sovrapposizione_con_fusi_diversi() -> None:
    # Lo stesso istante scritto in due fusi: 13:00 UTC = 14:00 a Roma d'inverno → turni adiacenti, non sovrapposti.
    assert not si_sovrappongono(
        datetime(2026, 12, 7, 9, 0, tzinfo=ROMA),
        datetime(2026, 12, 7, 14, 0, tzinfo=ROMA),
        datetime(2026, 12, 7, 13, 0, tzinfo=UTC),
        datetime(2026, 12, 7, 17, 0, tzinfo=UTC),
    )


# Domenica 13/12/2026 22:00 → lunedì 14/12 02:00: un turno a cavallo della mezzanotte e della settimana.
NOTTE_INIZIO = datetime(2026, 12, 13, 22, 0, tzinfo=ROMA)
NOTTE_FINE = datetime(2026, 12, 14, 2, 0, tzinfo=ROMA)


def test_turno_a_cavallo_della_mezzanotte_dura_4_ore() -> None:
    assert durata_ore(NOTTE_INIZIO, NOTTE_FINE) == Decimal("4")


def test_turno_a_cavallo_della_mezzanotte_appartiene_alla_settimana_di_inizio() -> None:
    assert appartiene_alla_settimana(NOTTE_INIZIO, date(2026, 12, 7))
    assert not appartiene_alla_settimana(NOTTE_INIZIO, date(2026, 12, 14))


def test_turno_a_cavallo_della_mezzanotte_si_sovrappone_al_lunedi() -> None:
    # Il turno del lunedì 01:00–03:00 è in un'altra settimana, ma il conflitto c'è lo stesso.
    lunedi_1 = datetime(2026, 12, 14, 1, 0, tzinfo=ROMA)
    lunedi_3 = datetime(2026, 12, 14, 3, 0, tzinfo=ROMA)
    assert si_sovrappongono(NOTTE_INIZIO, NOTTE_FINE, lunedi_1, lunedi_3)
    # Lunedì 02:00–06:00 invece è solo adiacente.
    assert not si_sovrappongono(NOTTE_INIZIO, NOTTE_FINE, NOTTE_FINE, datetime(2026, 12, 14, 6, 0, tzinfo=ROMA))


# --- durata_ore ----------------------------------------------------------------------------------------


def test_durata_con_i_minuti_come_frazione() -> None:
    inizio = datetime(2026, 12, 7, 9, 0, tzinfo=ROMA)
    assert durata_ore(inizio, datetime(2026, 12, 7, 13, 30, tzinfo=ROMA)) == Decimal("4.5")
    assert durata_ore(inizio, datetime(2026, 12, 7, 17, 0, tzinfo=ROMA)) == Decimal("8")
    assert durata_ore(inizio, datetime(2026, 12, 7, 9, 15, tzinfo=ROMA)) == Decimal("0.25")
    assert durata_ore(inizio, datetime(2026, 12, 7, 9, 20, tzinfo=ROMA)) == Decimal("0.33")  # arrotondata


def test_durata_nella_notte_del_passaggio_all_ora_legale() -> None:
    # 28/03/2027: alle 02:00 le lancette saltano alle 03:00, quindi 00:00–06:00 dura 5 ore.
    inizio = datetime(2027, 3, 28, 0, 0, tzinfo=ROMA)
    fine = datetime(2027, 3, 28, 6, 0, tzinfo=ROMA)
    assert fine - inizio == timedelta(hours=6)  # la trappola: con lo stesso fuso Python conta le ore "da orologio"
    assert durata_ore(inizio, fine) == Decimal("5")


def test_durata_nella_notte_del_ritorno_all_ora_solare() -> None:
    # 25/10/2026: alle 03:00 le lancette tornano alle 02:00, quindi 00:00–06:00 dura 7 ore.
    inizio = datetime(2026, 10, 25, 0, 0, tzinfo=ROMA)
    fine = datetime(2026, 10, 25, 6, 0, tzinfo=ROMA)
    assert durata_ore(inizio, fine) == Decimal("7")


# --- limiti_settimana e appartiene_alla_settimana ------------------------------------------------------


def test_limiti_di_una_settimana_normale() -> None:
    inizio, fine = limiti_settimana(date(2026, 12, 7))
    assert inizio == datetime(2026, 12, 7, 0, 0, tzinfo=ROMA)
    assert fine == datetime(2026, 12, 14, 0, 0, tzinfo=ROMA)
    assert durata_ore(inizio, fine) == Decimal("168")


def test_settimana_del_passaggio_all_ora_legale_dura_167_ore() -> None:
    inizio, fine = limiti_settimana(date(2027, 3, 22))  # contiene domenica 28/03/2027
    assert durata_ore(inizio, fine) == Decimal("167")


def test_settimana_del_ritorno_all_ora_solare_dura_169_ore() -> None:
    inizio, fine = limiti_settimana(date(2026, 10, 19))  # contiene domenica 25/10/2026
    assert durata_ore(inizio, fine) == Decimal("169")


def test_limiti_settimana_rifiuta_una_data_che_non_e_lunedi() -> None:
    with pytest.raises(ValueError):
        limiti_settimana(date(2026, 12, 9))  # mercoledì


def test_appartenenza_ai_bordi_della_settimana() -> None:
    lunedi = date(2026, 12, 7)
    assert appartiene_alla_settimana(datetime(2026, 12, 7, 0, 0, tzinfo=ROMA), lunedi)  # inizio compreso
    assert appartiene_alla_settimana(datetime(2026, 12, 13, 23, 59, tzinfo=ROMA), lunedi)
    assert not appartiene_alla_settimana(datetime(2026, 12, 14, 0, 0, tzinfo=ROMA), lunedi)  # fine esclusa
    assert not appartiene_alla_settimana(datetime(2026, 12, 6, 23, 0, tzinfo=ROMA), lunedi)


def test_appartenenza_con_ora_senza_fuso_e_in_utc() -> None:
    lunedi = date(2026, 12, 7)
    assert appartiene_alla_settimana(datetime(2026, 12, 7, 0, 30), lunedi)  # senza fuso = ora italiana
    # 06/12 23:30 UTC è già lunedì 07/12 00:30 a Roma.
    assert appartiene_alla_settimana(datetime(2026, 12, 6, 23, 30, tzinfo=UTC), lunedi)


# --- in_ora_italiana -----------------------------------------------------------------------------------


def test_ora_senza_fuso_e_ora_italiana() -> None:
    # D07: il frontend manda "2026-12-07T09:00" (senza fuso).
    risultato = in_ora_italiana(datetime(2026, 12, 7, 9, 0))
    assert risultato.isoformat() == "2026-12-07T09:00:00+01:00"
    estate = in_ora_italiana(datetime(2026, 7, 6, 9, 0))
    assert estate.isoformat() == "2026-07-06T09:00:00+02:00"


def test_ora_utc_viene_convertita() -> None:
    risultato = in_ora_italiana(datetime(2026, 12, 7, 8, 0, tzinfo=UTC))
    assert risultato.isoformat() == "2026-12-07T09:00:00+01:00"


def test_ora_con_fuso_piu_uno_viene_convertita() -> None:
    piu_uno = timezone(timedelta(hours=1))
    assert in_ora_italiana(datetime(2026, 12, 7, 9, 0, tzinfo=piu_uno)).isoformat() == "2026-12-07T09:00:00+01:00"
    # D'estate a Roma è +02:00: le 09:00 a +01:00 sono le 10:00 italiane.
    assert in_ora_italiana(datetime(2026, 7, 6, 9, 0, tzinfo=piu_uno)).isoformat() == "2026-07-06T10:00:00+02:00"


def test_ora_inesistente_del_passaggio_all_ora_legale() -> None:
    # 28/03/2027 alle 02:30 non esiste (dalle 02:00 si salta alle 03:00): diventa 03:30 ora legale.
    risultato = in_ora_italiana(datetime(2027, 3, 28, 2, 30))
    assert risultato.isoformat() == "2027-03-28T03:30:00+02:00"


def test_ora_doppia_del_ritorno_all_ora_solare_e_la_prima() -> None:
    # 25/10/2026 le 02:30 capitano due volte: senza altre indicazioni è la prima, ancora in ora legale.
    risultato = in_ora_italiana(datetime(2026, 10, 25, 2, 30))
    assert risultato.isoformat() == "2026-10-25T02:30:00+02:00"
    assert risultato.astimezone(UTC) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)


# --- fascia_del_giorno ---------------------------------------------------------------------------------


def test_fascia_ricorrente_diventa_intervallo_concreto() -> None:
    # Indisponibilità del martedì 14:00–18:00, applicata a martedì 08/12/2026.
    inizio, fine = fascia_del_giorno(date(2026, 12, 8), time(14, 0), time(18, 0))
    assert inizio == datetime(2026, 12, 8, 14, 0, tzinfo=ROMA)
    assert fine == datetime(2026, 12, 8, 18, 0, tzinfo=ROMA)
    # Un turno del martedì 17:00–20:00 la tocca in parte → sovrapposti.
    assert si_sovrappongono(
        inizio, fine, datetime(2026, 12, 8, 17, 0, tzinfo=ROMA), datetime(2026, 12, 8, 20, 0, tzinfo=ROMA)
    )


# --- Lunedì della settimana (T24) -----------------------------------------------------------------------


@pytest.mark.parametrize(("giorno", "lunedi"), [
    (date(2026, 12, 7), date(2026, 12, 7)),  # un lunedì resta sé stesso
    (date(2026, 12, 9), date(2026, 12, 7)),
    (date(2026, 12, 13), date(2026, 12, 7)),  # la domenica è l'ultimo giorno, non il primo
    (date(2027, 1, 1), date(2026, 12, 28)),  # a cavallo dell'anno
])
def test_lunedi_della_settimana(giorno: date, lunedi: date) -> None:
    assert lunedi_della_settimana(giorno) == lunedi
