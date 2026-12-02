"""Test di app/servizi/settimane.py: "è un lunedì?" e "modificato dopo la pubblicazione". Niente database."""

from datetime import date, datetime, timezone

from app.servizi.settimane import e_lunedi, messaggio_data_non_lunedi, modificato_dopo_pubblicazione
from app.servizi.tempo import ROMA


def test_lunedi_e_un_lunedi() -> None:
    assert e_lunedi(date(2026, 12, 7))


def test_mercoledi_e_domenica_non_sono_lunedi() -> None:
    assert not e_lunedi(date(2026, 12, 9))
    assert not e_lunedi(date(2026, 12, 13))


def test_messaggio_data_non_lunedi_dice_il_giorno_in_italiano() -> None:
    assert messaggio_data_non_lunedi(date(2026, 12, 9)) == (
        "La settimana deve iniziare di lunedì: il 09/12/2026 è un mercoledì."
    )


def test_messaggio_data_non_lunedi_domenica_al_femminile() -> None:
    assert messaggio_data_non_lunedi(date(2026, 12, 13)).endswith("è una domenica.")


PUBBLICATA_IL = datetime(2026, 12, 6, 18, 0, tzinfo=ROMA)


def test_settimana_in_bozza_non_ha_turni_modificati() -> None:
    assert not modificato_dopo_pubblicazione("bozza", None, datetime(2026, 12, 9, 10, 0, tzinfo=ROMA))


def test_turno_salvato_dopo_la_pubblicazione_e_modificato() -> None:
    assert modificato_dopo_pubblicazione("pubblicata", PUBBLICATA_IL, datetime(2026, 12, 9, 10, 31, tzinfo=ROMA))


def test_turno_salvato_prima_della_pubblicazione_non_e_modificato() -> None:
    assert not modificato_dopo_pubblicazione("pubblicata", PUBBLICATA_IL, datetime(2026, 12, 5, 18, 2, tzinfo=ROMA))


def test_confronto_tra_fusi_diversi_usa_l_istante() -> None:
    # 17:30 UTC = 18:30 a Roma: è DOPO la pubblicazione delle 18:00 ora italiana, anche se "17:30 < 18:00".
    aggiornato_il = datetime(2026, 12, 6, 17, 30, tzinfo=timezone.utc)
    assert modificato_dopo_pubblicazione("pubblicata", PUBBLICATA_IL, aggiornato_il)
