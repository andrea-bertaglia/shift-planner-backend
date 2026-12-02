"""Test di app/servizi/copertura.py: slot da 30 minuti, presenti e avviso COPERTURA_INSUFFICIENTE.

Niente DB: oggetti modello creati in memoria. Settimana di riferimento: lunedì 07/12/2026.
"""

from datetime import date, datetime, time

from app.modelli import Competenza, Fabbisogno, Turno
from app.servizi.copertura import calcola_copertura, problemi_copertura
from app.servizi.tempo import ROMA

SETTIMANA = date(2026, 12, 7)
CASSA = Competenza(id=1, nome="Cassa")
CUCINA = Competenza(id=2, nome="Cucina")
LUNEDI, MARTEDI = 0, 1


def roma(giorno: int, ora: int, minuti: int = 0) -> datetime:
    """Un datetime di dicembre 2026 in ora italiana (giorno 7 = lunedì)."""
    return datetime(2026, 12, giorno, ora, minuti, tzinfo=ROMA)


def fabbisogno(competenza: Competenza, giorno: int, inizio: time, fine: time, minimo: int = 1) -> Fabbisogno:
    return Fabbisogno(competenza_id=competenza.id, competenza=competenza, giorno_settimana=giorno,
                      inizio=inizio, fine=fine, minimo=minimo)


def turno(competenza: Competenza, inizio: datetime, fine: datetime, dipendente_id: int | None = 1) -> Turno:
    return Turno(dipendente_id=dipendente_id, competenza_id=competenza.id, inizio=inizio, fine=fine)


PRANZO_CUCINA = fabbisogno(CUCINA, LUNEDI, time(12), time(15))


# --- calcola_copertura ------------------------------------------------------------------------------------


def test_fascia_divisa_in_slot_da_30_minuti() -> None:
    slot = calcola_copertura([], [PRANZO_CUCINA], SETTIMANA)

    assert [(s.inizio, s.fine) for s in slot] == [
        (time(12), time(12, 30)), (time(12, 30), time(13)), (time(13), time(13, 30)),
        (time(13, 30), time(14)), (time(14), time(14, 30)), (time(14, 30), time(15)),
    ]
    primo = slot[0]
    assert (primo.giorno_settimana, primo.data, primo.competenza.nome) == (0, date(2026, 12, 7), "Cucina")
    assert (primo.minimo, primo.presenti, primo.scoperta) == (1, 0, True)


def test_fabbisogno_del_martedi_cade_sul_martedi_della_settimana() -> None:
    slot = calcola_copertura([], [fabbisogno(CUCINA, MARTEDI, time(12), time(12, 30))], SETTIMANA)
    assert [s.data for s in slot] == [date(2026, 12, 8)]


def test_turno_che_copre_tutta_la_fascia_conta_in_ogni_slot() -> None:
    slot = calcola_copertura([turno(CUCINA, roma(7, 11), roma(7, 15))], [PRANZO_CUCINA], SETTIMANA)
    assert all(s.presenti == 1 and not s.scoperta for s in slot)


def test_turno_che_copre_meta_slot_non_conta() -> None:
    # Il turno inizia alle 12:15: lo slot 12:00–12:30 non è coperto tutto, quelli dopo sì.
    slot = calcola_copertura([turno(CUCINA, roma(7, 12, 15), roma(7, 15))], [PRANZO_CUCINA], SETTIMANA)
    assert [s.presenti for s in slot] == [0, 1, 1, 1, 1, 1]


def test_turno_non_assegnato_non_conta() -> None:
    da_assegnare = turno(CUCINA, roma(7, 11), roma(7, 15), dipendente_id=None)
    slot = calcola_copertura([da_assegnare], [PRANZO_CUCINA], SETTIMANA)
    assert all(s.presenti == 0 for s in slot)


def test_turno_di_altra_competenza_non_conta() -> None:
    slot = calcola_copertura([turno(CASSA, roma(7, 11), roma(7, 15))], [PRANZO_CUCINA], SETTIMANA)
    assert all(s.presenti == 0 for s in slot)


def test_due_persone_contano_due() -> None:
    turni = [turno(CUCINA, roma(7, 11), roma(7, 15)), turno(CUCINA, roma(7, 12), roma(7, 13), dipendente_id=2)]
    slot = calcola_copertura(turni, [fabbisogno(CUCINA, LUNEDI, time(12), time(15), minimo=2)], SETTIMANA)
    assert [s.presenti for s in slot] == [2, 2, 1, 1, 1, 1]
    assert [s.scoperta for s in slot] == [False, False, True, True, True, True]


def test_turno_oltre_la_mezzanotte_copre_il_giorno_dopo() -> None:
    # Martedì 08/12 22:00 → mercoledì 09/12 02:00 copre la fascia del mercoledì 00:00–01:00.
    notte = turno(CUCINA, roma(8, 22), roma(9, 2))
    slot = calcola_copertura([notte], [fabbisogno(CUCINA, 2, time(0), time(1))], SETTIMANA)
    assert [s.presenti for s in slot] == [1, 1]


def test_fascia_non_multipla_di_30_minuti_ultimo_slot_piu_corto() -> None:
    slot = calcola_copertura([], [fabbisogno(CUCINA, LUNEDI, time(12), time(12, 45))], SETTIMANA)
    assert [(s.inizio, s.fine) for s in slot] == [(time(12), time(12, 30)), (time(12, 30), time(12, 45))]


def test_fasce_su_piu_competenze_sono_indipendenti() -> None:
    righe = [PRANZO_CUCINA, fabbisogno(CASSA, LUNEDI, time(12), time(15))]
    turni = [turno(CASSA, roma(7, 11), roma(7, 15))]  # Cassa coperta, Cucina no

    slot = calcola_copertura(turni, righe, SETTIMANA)

    assert len(slot) == 12
    assert all(not s.scoperta for s in slot if s.competenza.id == CASSA.id)
    assert all(s.scoperta for s in slot if s.competenza.id == CUCINA.id)
    problemi = problemi_copertura(slot)
    assert [p.dettagli["competenza_id"] for p in problemi] == [CUCINA.id]


def test_slot_ordinati_per_data_competenza_orario() -> None:
    righe = [fabbisogno(CUCINA, MARTEDI, time(12), time(12, 30)), fabbisogno(CUCINA, LUNEDI, time(19), time(19, 30)),
             fabbisogno(CASSA, LUNEDI, time(12), time(12, 30)), fabbisogno(CUCINA, LUNEDI, time(12), time(12, 30))]
    slot = calcola_copertura([], righe, SETTIMANA)
    assert [(s.data.day, s.competenza.nome, s.inizio) for s in slot] == [
        (7, "Cassa", time(12)), (7, "Cucina", time(12)), (7, "Cucina", time(19)), (8, "Cucina", time(12)),
    ]


# --- problemi_copertura -----------------------------------------------------------------------------------


def test_tutto_coperto_nessun_avviso() -> None:
    slot = calcola_copertura([turno(CUCINA, roma(7, 11), roma(7, 15))], [PRANZO_CUCINA], SETTIMANA)
    assert problemi_copertura(slot) == []


def test_slot_scoperti_consecutivi_uniti_in_un_solo_avviso() -> None:
    # Il turno inizia alle 13:30: 12:00–13:30 scoperta (3 slot) → un solo avviso.
    slot = calcola_copertura([turno(CUCINA, roma(7, 13, 30), roma(7, 15))], [PRANZO_CUCINA], SETTIMANA)

    problemi = problemi_copertura(slot)

    assert [(p.codice, p.gravita) for p in problemi] == [("COPERTURA_INSUFFICIENTE", "avviso")]
    assert problemi[0].dettagli == {
        "data": "2026-12-07", "inizio": "12:00", "fine": "13:30", "competenza_id": 2, "minimo": 1, "presenti": 0,
    }
    assert problemi[0].turno_id is None and problemi[0].dipendente_id is None


def test_messaggio_copertura_come_docs() -> None:
    turni = [turno(CUCINA, roma(7, 11), roma(7, 15))]
    slot = calcola_copertura(turni, [fabbisogno(CUCINA, LUNEDI, time(12), time(13, 30), minimo=2)], SETTIMANA)
    assert problemi_copertura(slot)[0].messaggio == (
        "Lunedì 07/12 dalle 12:00 alle 13:30 in Cucina c'è 1 persona su 2 richieste."
    )


# Eccezione a docs/08 ("i test controllano il codice, non il testo"): qui si verifica proprio singolare/plurale.
def messaggio_con(presenti: int, minimo: int) -> str:
    """Il messaggio per la fascia lunedì 12:00–12:30 in Cucina con `presenti` persone su `minimo`."""
    turni = [turno(CUCINA, roma(7, 11), roma(7, 15), dipendente_id=id) for id in range(1, presenti + 1)]
    slot = calcola_copertura(turni, [fabbisogno(CUCINA, LUNEDI, time(12), time(12, 30), minimo=minimo)], SETTIMANA)
    return problemi_copertura(slot)[0].messaggio


def test_messaggio_zero_persone_su_una_richiesta() -> None:
    assert messaggio_con(0, 1).endswith("in Cucina ci sono 0 persone su 1 richiesta.")


def test_messaggio_una_persona_su_due_richieste() -> None:
    assert messaggio_con(1, 2).endswith("in Cucina c'è 1 persona su 2 richieste.")


def test_messaggio_due_persone_su_tre_richieste() -> None:
    assert messaggio_con(2, 3).endswith("in Cucina ci sono 2 persone su 3 richieste.")


def test_slot_scoperti_non_consecutivi_restano_separati() -> None:
    # Coperto solo 13:00–14:00: scoperti 12:00–13:00 e 14:00–15:00 → due avvisi.
    slot = calcola_copertura([turno(CUCINA, roma(7, 13), roma(7, 14))], [PRANZO_CUCINA], SETTIMANA)
    problemi = problemi_copertura(slot)
    assert [(p.dettagli["inizio"], p.dettagli["fine"]) for p in problemi] == [("12:00", "13:00"), ("14:00", "15:00")]


def test_slot_consecutivi_con_presenti_diversi_restano_separati() -> None:
    # Minimo 2: 12:00–13:00 nessuno, 13:00–15:00 una persona → due avvisi, ognuno con il suo numero vero.
    slot = calcola_copertura([turno(CUCINA, roma(7, 13), roma(7, 15))],
                             [fabbisogno(CUCINA, LUNEDI, time(12), time(15), minimo=2)], SETTIMANA)
    problemi = problemi_copertura(slot)
    assert [(p.dettagli["inizio"], p.dettagli["fine"], p.dettagli["presenti"]) for p in problemi] == [
        ("12:00", "13:00", 0), ("13:00", "15:00", 1),
    ]


def test_stessi_orari_in_giorni_diversi_non_si_uniscono() -> None:
    righe = [fabbisogno(CUCINA, LUNEDI, time(12), time(13)), fabbisogno(CUCINA, MARTEDI, time(12), time(13))]
    problemi = problemi_copertura(calcola_copertura([], righe, SETTIMANA))
    assert [p.dettagli["data"] for p in problemi] == ["2026-12-07", "2026-12-08"]
