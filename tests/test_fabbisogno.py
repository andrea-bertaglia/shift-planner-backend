"""Test della funzione pura trova_sovrapposto (app/servizi/fabbisogno.py). Niente DB: le righe sono oggetti in memoria."""

from datetime import time

from app.modelli import Fabbisogno
from app.servizi.fabbisogno import trova_sovrapposto

CASSA, CUCINA = 1, 2
LUNEDI, MARTEDI = 0, 1


def riga(id: int, competenza_id: int, giorno: int, inizio: time, fine: time) -> Fabbisogno:
    """Una riga di fabbisogno creata in memoria (non salvata nel DB)."""
    return Fabbisogno(id=id, competenza_id=competenza_id, giorno_settimana=giorno, inizio=inizio, fine=fine, minimo=1)


# Cucina il lunedì 12:00–15:00
PRANZO_CUCINA = riga(10, CUCINA, LUNEDI, time(12, 0), time(15, 0))


def test_senza_righe_nessun_conflitto() -> None:
    assert trova_sovrapposto(CUCINA, LUNEDI, time(12, 0), time(15, 0), []) is None


def test_stessa_competenza_stesso_giorno_fascia_sovrapposta() -> None:
    assert trova_sovrapposto(CUCINA, LUNEDI, time(14, 0), time(16, 0), [PRANZO_CUCINA]) is PRANZO_CUCINA


def test_fascia_adiacente_non_e_in_conflitto() -> None:
    assert trova_sovrapposto(CUCINA, LUNEDI, time(15, 0), time(18, 0), [PRANZO_CUCINA]) is None


def test_competenza_diversa_non_e_in_conflitto() -> None:
    assert trova_sovrapposto(CASSA, LUNEDI, time(12, 0), time(15, 0), [PRANZO_CUCINA]) is None


def test_giorno_diverso_non_e_in_conflitto() -> None:
    assert trova_sovrapposto(CUCINA, MARTEDI, time(12, 0), time(15, 0), [PRANZO_CUCINA]) is None


def test_la_riga_esclusa_non_e_in_conflitto_con_se_stessa() -> None:
    # Modifica di PRANZO_CUCINA: 12:00–15:00 → 12:00–16:00 si sovrappone solo alla versione vecchia di se stessa.
    assert trova_sovrapposto(CUCINA, LUNEDI, time(12, 0), time(16, 0), [PRANZO_CUCINA], escludi_id=10) is None


def test_restituisce_la_riga_in_conflitto_tra_tante() -> None:
    cena = riga(11, CUCINA, LUNEDI, time(19, 0), time(23, 0))
    cassa = riga(12, CASSA, LUNEDI, time(19, 0), time(23, 0))
    assert trova_sovrapposto(CUCINA, LUNEDI, time(22, 0), time(23, 30), [PRANZO_CUCINA, cassa, cena]) is cena
