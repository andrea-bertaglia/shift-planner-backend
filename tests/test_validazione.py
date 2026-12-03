"""Test di controlla_turno e controlla_settimana (app/servizi/validazione.py) e degli aiuti di app/servizi/problemi.py.

Niente DB: turni, dipendenti e indisponibilità sono oggetti modello creati in memoria e mai salvati
(come in test_fabbisogno.py). Sono gli stessi oggetti che la rotta passerà dopo averli letti dal DB,
quindi i test usano esattamente gli attributi veri (`attivo`, `competenze`, `competenza_id`...).

I test controllano `codice` e `gravita`, non il testo (docs/08), tranne uno sul formato di TURNO_SOVRAPPOSTO.
"""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Fabbisogno, Indisponibilita, Settimana, Turno
from app.servizi.problemi import bloccanti, ore
from app.servizi.tempo import ROMA
from app.servizi.validazione import controlla_settimana, controlla_turno
from seed import popola

CASSA = Competenza(id=1, nome="Cassa")
CUCINA = Competenza(id=2, nome="Cucina")
LUNEDI, MARTEDI, DOMENICA = 0, 1, 6


def roma(anno: int, mese: int, giorno: int, ora: int, minuti: int = 0) -> datetime:
    """Un datetime in ora italiana, con il fuso."""
    return datetime(anno, mese, giorno, ora, minuti, tzinfo=ROMA)


def dipendente(attivo: bool = True, competenze: list[Competenza] | None = None) -> Dipendente:
    """Mario Rossi (D001), di default attivo e con la competenza Cassa."""
    return Dipendente(
        id=1, matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal("40"), attivo=attivo,
        competenze=[CASSA] if competenze is None else competenze,
    )


def turno(inizio: datetime, fine: datetime, id: int | None = None, competenza: Competenza = CASSA) -> Turno:
    """Un turno in memoria; id None = turno nuovo, non ancora salvato (POST)."""
    return Turno(id=id, dipendente_id=1, competenza_id=competenza.id, competenza=competenza, inizio=inizio, fine=fine)


def indisponibile(giorno: int, inizio: time, fine: time) -> Indisponibilita:
    return Indisponibilita(id=50, dipendente_id=1, giorno_settimana=giorno, inizio=inizio, fine=fine)


def codici(problemi) -> list[tuple[str, str]]:
    """(codice, gravita) di ogni problema: è ciò che i test confrontano."""
    return [(p.codice, p.gravita) for p in problemi]


# Lunedì 07/12/2026 09:00–14:00, già salvato con id 10
MATTINA = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14), id=10)


# --- Turno valido -----------------------------------------------------------------------------------------


def test_turno_valido_nessun_problema() -> None:
    assert controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14)), dipendente(), [], []) == []


# --- Sovrapposizioni --------------------------------------------------------------------------------------


def test_turni_adiacenti_non_si_sovrappongono() -> None:
    pomeriggio = turno(roma(2026, 12, 7, 14), roma(2026, 12, 7, 18))
    assert controlla_turno(pomeriggio, dipendente(), [MATTINA], []) == []


def test_turni_sovrapposti_bloccante() -> None:
    nuovo = turno(roma(2026, 12, 7, 13), roma(2026, 12, 7, 18))
    problemi = controlla_turno(nuovo, dipendente(), [MATTINA], [])
    assert codici(problemi) == [("TURNO_SOVRAPPOSTO", "bloccante")]
    assert problemi[0].dettagli["turno_in_conflitto_id"] == 10
    assert problemi[0].dipendente_id == 1


def test_messaggio_turno_sovrapposto_dice_chi_quando_cosa() -> None:
    nuovo = turno(roma(2026, 12, 7, 13), roma(2026, 12, 7, 18))
    problema = controlla_turno(nuovo, dipendente(), [MATTINA], [])[0]
    assert problema.messaggio == "Mario Rossi (D001) ha già un turno lunedì 07/12 dalle 09:00 alle 14:00."


def test_un_problema_per_ogni_turno_in_conflitto() -> None:
    pomeriggio = turno(roma(2026, 12, 7, 14), roma(2026, 12, 7, 18), id=11)
    giornata = turno(roma(2026, 12, 7, 10), roma(2026, 12, 7, 17))
    problemi = controlla_turno(giornata, dipendente(), [MATTINA, pomeriggio], [])
    assert [p.dettagli["turno_in_conflitto_id"] for p in problemi] == [10, 11]


def test_modificare_un_turno_non_lo_fa_entrare_in_conflitto_con_se_stesso() -> None:
    # PATCH: il turno 10 viene spostato alle 10–15; tra i turni del dipendente c'è ancora la sua versione vecchia.
    modificato = turno(roma(2026, 12, 7, 10), roma(2026, 12, 7, 15), id=10)
    assert controlla_turno(modificato, dipendente(), [MATTINA], []) == []


def test_turno_oltre_la_mezzanotte_in_conflitto_con_il_turno_del_lunedi() -> None:
    notte = turno(roma(2026, 12, 13, 22), roma(2026, 12, 14, 2))  # domenica 22:00 → lunedì 02:00
    lunedi = turno(roma(2026, 12, 14, 1), roma(2026, 12, 14, 3), id=20)  # lunedì 01:00–03:00
    assert codici(controlla_turno(notte, dipendente(), [lunedi], [])) == [("TURNO_SOVRAPPOSTO", "bloccante")]


def utc(giorno: int, ora: int, minuti: int) -> datetime:
    """Un istante di ottobre 2026 dato in UTC e mostrato in ora italiana."""
    return datetime(2026, 10, giorno, ora, minuti, tzinfo=timezone.utc).astimezone(ROMA)


def test_ora_doppia_di_ottobre_confronto_in_utc() -> None:
    # 25/10/2026 alle 03:00 si torna alle 02:00: l'ora 02:00–03:00 esiste due volte.
    # Turno A: 01:30 → 02:45 (la PRIMA volta delle 02:45), cioè 23:30–00:45 UTC.
    # Turno B: 02:15 (la SECONDA volta) → 03:00, cioè 01:15–02:00 UTC: inizia 30 minuti DOPO la fine di A.
    # Sull'orologio sembrano sovrapposti (01:30–02:45 e 02:15–03:00), in realtà no.
    turno_a = turno(utc(24, 23, 30), utc(25, 0, 45), id=30)
    turno_b = turno(utc(25, 1, 15), utc(25, 2, 0))
    assert controlla_turno(turno_b, dipendente(), [turno_a], []) == []


# --- Orario e durata --------------------------------------------------------------------------------------


def test_fine_prima_di_inizio_orario_non_valido() -> None:
    problemi = controlla_turno(turno(roma(2026, 12, 7, 14), roma(2026, 12, 7, 9)), dipendente(), [MATTINA], [])
    # Niente TURNO_SOVRAPPOSTO né DURATA_ECCESSIVA: con un orario rovesciato non avrebbero senso.
    assert codici(problemi) == [("ORARIO_NON_VALIDO", "bloccante")]


def test_fine_uguale_a_inizio_orario_non_valido() -> None:
    problemi = controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 9)), dipendente(), [], [])
    assert codici(problemi) == [("ORARIO_NON_VALIDO", "bloccante")]


def test_nove_ore_durata_eccessiva() -> None:
    problemi = controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 18)), dipendente(), [], [])
    assert codici(problemi) == [("DURATA_ECCESSIVA", "bloccante")]


def test_messaggio_durata_eccessiva_dice_quando() -> None:
    problema = controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 18)), dipendente(), [], [])[0]
    assert problema.messaggio == "Il turno di lunedì 07/12 dalle 09:00 alle 18:00 dura 9 ore: il massimo consentito è 8."
    # Turno di notte: il giorno compare anche alla fine.
    notte = turno(roma(2026, 12, 13, 22), roma(2026, 12, 14, 8))
    problema = controlla_turno(notte, dipendente(), [], [])[0]
    assert problema.messaggio == (
        "Il turno dalle 22:00 di domenica 13/12 alle 08:00 di lunedì 14/12 dura 10 ore: il massimo consentito è 8."
    )


def test_otto_ore_esatte_va_bene() -> None:
    assert controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 17)), dipendente(), [], []) == []


def test_cambio_ora_ottobre_otto_ore_di_orologio_sono_nove_reali() -> None:
    # 25/10/2026: alle 03:00 si torna alle 02:00, quindi 00:00–08:00 dura 9 ore reali.
    problemi = controlla_turno(turno(roma(2026, 10, 25, 0), roma(2026, 10, 25, 8)), dipendente(), [], [])
    assert codici(problemi) == [("DURATA_ECCESSIVA", "bloccante")]
    assert problemi[0].dettagli["durata_ore"] == "9.00"


def test_cambio_ora_marzo_nove_ore_di_orologio_sono_otto_reali() -> None:
    # 28/03/2027: alle 02:00 si salta alle 03:00, quindi 00:00–09:00 dura 8 ore reali → ok.
    assert controlla_turno(turno(roma(2027, 3, 28, 0), roma(2027, 3, 28, 9)), dipendente(), [], []) == []


# --- Dipendente -------------------------------------------------------------------------------------------


def test_dipendente_inattivo_bloccante() -> None:
    problemi = controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14)), dipendente(attivo=False), [], [])
    assert codici(problemi) == [("DIPENDENTE_INATTIVO", "bloccante")]


def test_competenza_non_posseduta_bloccante() -> None:
    in_cucina = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14), competenza=CUCINA)
    problemi = controlla_turno(in_cucina, dipendente(competenze=[CASSA]), [], [])
    assert codici(problemi) == [("COMPETENZA_NON_POSSEDUTA", "bloccante")]


def test_competenza_confrontata_per_id() -> None:
    # Un oggetto diverso ma con lo stesso id è la stessa competenza (es. letta due volte dal DB).
    stessa_cassa = Competenza(id=1, nome="Cassa")
    assert controlla_turno(turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14)),
                           dipendente(competenze=[stessa_cassa]), [], []) == []


def test_piu_bloccanti_insieme() -> None:
    in_cucina = turno(roma(2026, 12, 7, 13), roma(2026, 12, 7, 18), competenza=CUCINA)
    problemi = controlla_turno(in_cucina, dipendente(attivo=False), [MATTINA], [])
    assert [p.codice for p in bloccanti(problemi)] == [
        "TURNO_SOVRAPPOSTO", "DIPENDENTE_INATTIVO", "COMPETENZA_NON_POSSEDUTA",
    ]


# --- Indisponibilità --------------------------------------------------------------------------------------

MARTEDI_POMERIGGIO = indisponibile(MARTEDI, time(14, 0), time(18, 0))


def test_indisponibilita_parzialmente_sovrapposta_avviso() -> None:
    martedi = turno(roma(2026, 12, 8, 12), roma(2026, 12, 8, 15))  # martedì 12–15, indisponibile dalle 14
    problemi = controlla_turno(martedi, dipendente(), [], [MARTEDI_POMERIGGIO])
    assert codici(problemi) == [("DIPENDENTE_INDISPONIBILE", "avviso")]
    assert bloccanti(problemi) == []  # è solo un avviso: il turno si può salvare


def test_indisponibilita_adiacente_nessun_avviso() -> None:
    martedi = turno(roma(2026, 12, 8, 9), roma(2026, 12, 8, 14))  # finisce quando inizia l'indisponibilità
    assert controlla_turno(martedi, dipendente(), [], [MARTEDI_POMERIGGIO]) == []


def test_indisponibilita_di_un_altro_giorno_nessun_avviso() -> None:
    lunedi = turno(roma(2026, 12, 7, 14), roma(2026, 12, 7, 18))
    assert controlla_turno(lunedi, dipendente(), [], [MARTEDI_POMERIGGIO]) == []


def test_indisponibilita_colpita_dalla_parte_dopo_la_mezzanotte() -> None:
    notte = turno(roma(2026, 12, 13, 22), roma(2026, 12, 14, 2))  # domenica 22:00 → lunedì 02:00
    lunedi_presto = indisponibile(LUNEDI, time(0, 0), time(6, 0))
    problemi = controlla_turno(notte, dipendente(), [], [lunedi_presto])
    assert codici(problemi) == [("DIPENDENTE_INDISPONIBILE", "avviso")]
    assert problemi[0].dettagli["data"] == "2026-12-14"


def test_indisponibilita_della_domenica_non_colpisce_il_lunedi() -> None:
    # La fascia domenicale 22–24 non c'entra con un turno che è solo lunedì mattina.
    domenica_sera = indisponibile(DOMENICA, time(22, 0), time(23, 59))
    lunedi = turno(roma(2026, 12, 14, 0), roma(2026, 12, 14, 6))
    assert controlla_turno(lunedi, dipendente(), [], [domenica_sera]) == []


# --- Turno non assegnato ----------------------------------------------------------------------------------


def test_turno_non_assegnato_solo_avviso() -> None:
    da_assegnare = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14))
    da_assegnare.dipendente_id = None
    problemi = controlla_turno(da_assegnare, None, [], [])
    assert codici(problemi) == [("TURNO_NON_ASSEGNATO", "avviso")]
    assert problemi[0].dipendente_id is None


# --- Aiuti per i messaggi ---------------------------------------------------------------------------------


def test_ore_senza_zeri_inutili_e_con_la_virgola() -> None:
    assert ore(Decimal("9.00")) == "9"
    assert ore(Decimal("8.50")) == "8,5"
    assert ore(Decimal("10.00")) == "10"


# --- controlla_settimana ----------------------------------------------------------------------------------

SETTIMANA = date(2026, 12, 7)


def test_settimana_vuota_nessun_problema() -> None:
    assert controlla_settimana([], [dipendente()], [], [], SETTIMANA) == []


def test_settimana_ordine_turni_poi_monte_ore_poi_copertura() -> None:
    mario = dipendente()
    mario.monte_ore = Decimal(8)
    # Martedì 08/12 09:00–14:00 e lunedì 07/12 09:00–14:00: 10 ore su 8. Il lunedì è indisponibile 08:00–10:00.
    martedi = turno(roma(2026, 12, 8, 9), roma(2026, 12, 8, 14), id=2)
    lunedi = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14), id=1)
    da_assegnare = turno(roma(2026, 12, 7, 15), roma(2026, 12, 7, 18), id=3)
    da_assegnare.dipendente_id = None
    cucina_lunedi = Fabbisogno(competenza_id=CUCINA.id, competenza=CUCINA, giorno_settimana=LUNEDI,
                               inizio=time(12), fine=time(13), minimo=1)

    problemi = controlla_settimana([martedi, lunedi, da_assegnare], [mario],
                                   [indisponibile(LUNEDI, time(8), time(10))], [cucina_lunedi], SETTIMANA)

    assert [(p.codice, p.turno_id) for p in problemi] == [
        ("DIPENDENTE_INDISPONIBILE", 1),  # i turni in ordine di inizio: lunedì 09:00...
        ("TURNO_NON_ASSEGNATO", 3),  # ...lunedì 15:00...
        ("MONTE_ORE_SUPERATO", None),  # poi il monte ore...
        ("COPERTURA_INSUFFICIENTE", None),  # ...e infine la copertura
    ]


def test_settimana_controlla_solo_i_turni_che_iniziano_nella_settimana() -> None:
    # Il turno domenica 06/12 21:00 → lunedì 07/12 06:00 è della settimana prima: non si controlla (niente
    # DURATA_ECCESSIVA, anche se dura 9 ore), ma serve come "vicino" per la sovrapposizione con lunedì 01:00.
    vicino = turno(roma(2026, 12, 6, 21), roma(2026, 12, 7, 6), id=1)
    lunedi_notte = turno(roma(2026, 12, 7, 1), roma(2026, 12, 7, 5), id=2)

    problemi = controlla_settimana([vicino, lunedi_notte], [dipendente()], [], [], SETTIMANA)

    assert [(p.codice, p.turno_id) for p in problemi] == [("TURNO_SOVRAPPOSTO", 2)]
    assert problemi[0].dettagli["turno_in_conflitto_id"] == 1


def test_settimana_indisponibilita_e_turni_di_un_altro_dipendente_non_contano() -> None:
    giulia = Dipendente(id=2, matricola="D002", nome="Giulia", cognome="Bianchi", monte_ore=Decimal(30),
                        attivo=True, competenze=[CASSA])
    di_mario = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14), id=1)
    di_giulia = turno(roma(2026, 12, 7, 9), roma(2026, 12, 7, 14), id=2)
    di_giulia.dipendente_id = 2
    indisponibilita_giulia = Indisponibilita(id=60, dipendente_id=2, giorno_settimana=MARTEDI,
                                             inizio=time(9), fine=time(10))

    problemi = controlla_settimana([di_mario, di_giulia], [dipendente(), giulia],
                                   [indisponibilita_giulia], [], SETTIMANA)

    assert problemi == []  # stesso orario ma dipendenti diversi: nessuna sovrapposizione


def test_settimana_demo_del_seed_ha_esattamente_i_4_problemi_voluti(db: Session) -> None:
    """Integrazione: i dati veri del seed, letti dal DB di test, passati al motore come fa la rotta GET /settimane/{data_inizio}."""
    popola(db)
    settimana = db.scalars(select(Settimana)).one()

    problemi = controlla_settimana(
        turni=list(db.scalars(select(Turno))),
        dipendenti=list(db.scalars(select(Dipendente))),
        indisponibilita=list(db.scalars(select(Indisponibilita))),
        fabbisogno=list(db.scalars(select(Fabbisogno))),
        data_inizio=settimana.data_inizio,
    )

    assert bloccanti(problemi) == []
    assert [p.codice for p in problemi] == [
        "DIPENDENTE_INDISPONIBILE", "TURNO_NON_ASSEGNATO", "MONTE_ORE_SUPERATO", "COPERTURA_INSUFFICIENTE",
    ]
    indisponibilita_mercoledi, non_assegnato, monte_ore, copertura = problemi

    sara = db.scalars(select(Dipendente).where(Dipendente.matricola == "D003")).one()
    assert indisponibilita_mercoledi.dipendente_id == sara.id
    assert indisponibilita_mercoledi.dettagli["data"] == (settimana.data_inizio + timedelta(days=2)).isoformat()  # mercoledì

    turno_sabato = db.get(Turno, non_assegnato.turno_id)
    assert turno_sabato.competenza.nome == "Sala"
    assert turno_sabato.inizio.astimezone(ROMA).weekday() == 5  # sabato
    assert turno_sabato.inizio.astimezone(ROMA).hour == 18  # sera

    mario = db.scalars(select(Dipendente).where(Dipendente.matricola == "D001")).one()
    assert monte_ore.dipendente_id == mario.id
    assert monte_ore.dettagli == {"ore_pianificate": 45, "monte_ore": 40}

    assert copertura.dettagli["data"] == (settimana.data_inizio + timedelta(days=6)).isoformat()  # domenica
    assert (copertura.dettagli["inizio"], copertura.dettagli["fine"]) == ("12:00", "15:00")  # pranzo
    assert db.get(Competenza, copertura.dettagli["competenza_id"]).nome == "Cucina"
