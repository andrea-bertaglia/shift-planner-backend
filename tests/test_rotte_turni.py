"""Test delle rotte dei turni (T15): POST /turni, GET/PATCH/DELETE /turni/{id}.

Per ogni bloccante di docs/04: un POST che risponde 409 TURNO_NON_VALIDO e lascia il DB invariato.
Per ogni avviso legato al turno: un POST che risponde 201 con l'avviso in "avvisi".
Settimana di prova: dal lunedì 07/12/2026 alla domenica 13/12/2026 (inverno: +01:00).
"""

from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Indisponibilita, Settimana, Turno, Utente
from app.servizi.tempo import ROMA

LUNEDI = date(2026, 12, 7)


def codice_errore(risposta) -> str:
    return risposta.json()["errore"]["codice"]


def alle(giorno: int, ora: int, minuti: int = 0) -> datetime:
    """Un istante di dicembre 2026 in ora italiana, es. alle(7, 9) = lunedì 07/12/2026 09:00+01:00."""
    return datetime(2026, 12, giorno, ora, minuti, tzinfo=ROMA)


def conta_turni(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Turno))


def codici(problemi: list[dict]) -> list[str]:
    return [problema["codice"] for problema in problemi]


# --- Dati di prova ---------------------------------------------------------------------------------------


@pytest.fixture
def cassa(db: Session) -> Competenza:
    competenza = Competenza(nome="Cassa")
    db.add(competenza)
    db.commit()
    return competenza


@pytest.fixture
def cucina(db: Session) -> Competenza:
    competenza = Competenza(nome="Cucina")
    db.add(competenza)
    db.commit()
    return competenza


@pytest.fixture
def mario(db: Session, cassa: Competenza) -> Dipendente:
    """Mario Rossi (D001): sa fare solo Cassa, 40 ore, non disponibile il martedì dalle 14:00 alle 18:00."""
    dipendente = Dipendente(matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal(40), competenze=[cassa])
    db.add(dipendente)
    db.add(Indisponibilita(dipendente=dipendente, giorno_settimana=1, inizio=time(14), fine=time(18)))
    db.commit()
    return dipendente


@pytest.fixture
def luca(db: Session, cassa: Competenza) -> Dipendente:
    """Luca Verdi (D007): non più attivo."""
    dipendente = Dipendente(matricola="D007", nome="Luca", cognome="Verdi", monte_ore=Decimal(40),
                            attivo=False, competenze=[cassa])
    db.add(dipendente)
    db.commit()
    return dipendente


@pytest.fixture
def anna(db: Session, cassa: Competenza) -> Dipendente:
    """Anna Neri (D002): contratto di sole 4 ore a settimana."""
    dipendente = Dipendente(matricola="D002", nome="Anna", cognome="Neri", monte_ore=Decimal(4), competenze=[cassa])
    db.add(dipendente)
    db.commit()
    return dipendente


@pytest.fixture
def settimana(db: Session) -> Settimana:
    settimana = Settimana(data_inizio=LUNEDI)
    db.add(settimana)
    db.commit()
    return settimana


def crea_turno(db: Session, settimana: Settimana, competenza: Competenza, inizio: datetime, fine: datetime,
               dipendente: Dipendente | None = None, **campi) -> Turno:
    turno = Turno(settimana=settimana, competenza=competenza, dipendente=dipendente, inizio=inizio, fine=fine, **campi)
    db.add(turno)
    db.commit()
    return turno


def corpo(settimana: Settimana, competenza: Competenza, inizio: str, fine: str,
          dipendente: Dipendente | None = None) -> dict:
    """Corpo di POST /turni con orari "senza fuso", come li manda il frontend."""
    return {
        "settimana_id": settimana.id,
        "dipendente_id": dipendente.id if dipendente is not None else None,
        "competenza_id": competenza.id,
        "inizio": inizio,
        "fine": fine,
    }


def controlla_bloccato(risposta, codice: str) -> None:
    """409 TURNO_NON_VALIDO con il codice atteso tra i problemi, tutti bloccanti."""
    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "TURNO_NON_VALIDO"
    assert errore["messaggio"].startswith("Il turno non può essere salvato: ")
    assert codice in codici(errore["dettagli"]["problemi"])
    assert all(p["gravita"] == "bloccante" for p in errore["dettagli"]["problemi"])


# --- POST /turni: turno valido ---------------------------------------------------------------------------


def test_crea_turno_valido_risponde_201_senza_avvisi(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente,
    responsabile: Utente,
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00", mario))

    assert risposta.status_code == 201
    corpo_risposta = risposta.json()
    assert corpo_risposta["avvisi"] == []
    turno = corpo_risposta["turno"]
    assert set(turno) == {"id", "settimana_id", "inizio", "fine", "dipendente", "competenza", "aggiornato_il",
                          "modificato_dopo_pubblicazione"}
    assert turno["settimana_id"] == settimana.id
    assert turno["dipendente"] == {"id": mario.id, "matricola": "D001", "nome": "Mario", "cognome": "Rossi"}
    assert turno["competenza"] == {"id": cassa.id, "nome": "Cassa"}
    assert turno["modificato_dopo_pubblicazione"] is False

    salvato = db.get(Turno, turno["id"])
    assert salvato.aggiornato_da == responsabile.id
    assert salvato.aggiornato_il is not None


def test_orari_senza_fuso_sono_ora_italiana_e_la_risposta_ha_il_fuso(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00", mario))

    turno = risposta.json()["turno"]
    assert turno["inizio"] == "2026-12-07T09:00:00+01:00"
    assert turno["fine"] == "2026-12-07T14:00:00+01:00"
    assert turno["aggiornato_il"].endswith("+01:00")
    # Nel DB è lo stesso istante: 09:00 italiane = 08:00 UTC.
    assert db.get(Turno, turno["id"]).inizio == datetime(2026, 12, 7, 8, 0, tzinfo=timezone.utc)


def test_orario_con_fuso_viene_convertito_in_ora_italiana(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post(
        "/turni", json=corpo(settimana, cassa, "2026-12-07T08:00:00Z", "2026-12-07T13:00:00Z", mario)
    )

    assert risposta.status_code == 201
    assert risposta.json()["turno"]["inizio"] == "2026-12-07T09:00:00+01:00"


def test_turni_adiacenti_dello_stesso_dipendente_si_salvano(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T14:00", "2026-12-07T18:00", mario))

    assert risposta.status_code == 201


def test_turno_di_domenica_notte_che_finisce_lunedi_appartiene_alla_settimana(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-13T22:00", "2026-12-14T02:00", mario))

    assert risposta.status_code == 201


# --- POST /turni: un test per ogni bloccante (docs/04) ----------------------------------------------------


def test_fine_prima_di_inizio_risponde_turno_non_valido_orario(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T14:00", "2026-12-07T09:00", mario))

    controlla_bloccato(risposta, "ORARIO_NON_VALIDO")
    assert "L'orario di fine (09:00) deve essere successivo all'inizio (14:00)." in risposta.json()["errore"]["messaggio"]
    assert conta_turni(db) == 0


def test_turno_di_9_ore_risponde_durata_eccessiva(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T18:00", mario))

    controlla_bloccato(risposta, "DURATA_ECCESSIVA")
    assert conta_turni(db) == 0


def test_turno_sovrapposto_dello_stesso_dipendente_risponde_turno_sovrapposto(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    esistente = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T12:00", "2026-12-07T16:00", mario))

    controlla_bloccato(risposta, "TURNO_SOVRAPPOSTO")
    problema = risposta.json()["errore"]["dettagli"]["problemi"][0]
    assert problema["messaggio"] == "Mario Rossi (D001) ha già un turno lunedì 07/12 dalle 09:00 alle 14:00."
    assert problema["dettagli"]["turno_in_conflitto_id"] == esistente.id
    assert conta_turni(db) == 1


def test_dipendente_inattivo_risponde_dipendente_inattivo(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, luca: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00", luca))

    controlla_bloccato(risposta, "DIPENDENTE_INATTIVO")
    assert conta_turni(db) == 0


def test_competenza_non_posseduta_risponde_competenza_non_posseduta(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cucina: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cucina, "2026-12-07T09:00", "2026-12-07T14:00", mario))

    controlla_bloccato(risposta, "COMPETENZA_NON_POSSEDUTA")
    assert "Mario Rossi (D001) non ha la competenza Cucina." in risposta.json()["errore"]["messaggio"]
    assert conta_turni(db) == 0


def test_con_piu_bloccanti_li_elenca_tutti(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cucina: Competenza, luca: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cucina, "2026-12-07T09:00", "2026-12-07T18:00", luca))

    assert codici(risposta.json()["errore"]["dettagli"]["problemi"]) == [
        "DURATA_ECCESSIVA", "DIPENDENTE_INATTIVO", "COMPETENZA_NON_POSSEDUTA"
    ]
    assert conta_turni(db) == 0


# --- POST /turni: un test per ogni avviso legato al turno -------------------------------------------------


def test_turno_durante_indisponibilita_si_salva_con_avviso(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    # Martedì 08/12 dalle 15:00 alle 19:00: tocca l'indisponibilità del martedì 14:00–18:00.
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-08T15:00", "2026-12-08T19:00", mario))

    assert risposta.status_code == 201
    corpo_risposta = risposta.json()
    assert codici(corpo_risposta["avvisi"]) == ["DIPENDENTE_INDISPONIBILE"]
    avviso = corpo_risposta["avvisi"][0]
    assert avviso["gravita"] == "avviso"
    assert avviso["messaggio"] == "Mario Rossi (D001) non è disponibile il martedì dalle 14:00 alle 18:00."
    assert avviso["turno_id"] == corpo_risposta["turno"]["id"]  # l'id del turno appena salvato
    assert avviso["dipendente_id"] == mario.id


def test_turno_senza_dipendente_si_salva_con_avviso_non_assegnato(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00"))

    assert risposta.status_code == 201
    corpo_risposta = risposta.json()
    assert corpo_risposta["turno"]["dipendente"] is None
    assert codici(corpo_risposta["avvisi"]) == ["TURNO_NON_ASSEGNATO"]
    assert corpo_risposta["avvisi"][0]["messaggio"] == "Turno di Cassa lunedì 07/12 09:00–14:00 ancora da assegnare."


def test_turno_oltre_il_monte_ore_si_salva_con_avviso(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza, anna: Dipendente
) -> None:
    # Anna ha 4 ore di contratto: un turno di 5 ore le supera.
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00", anna))

    assert risposta.status_code == 201
    avvisi = risposta.json()["avvisi"]
    assert codici(avvisi) == ["MONTE_ORE_SUPERATO"]
    assert avvisi[0]["messaggio"] == "Anna Neri (D002) ha 5 ore pianificate su 4 di contratto (+1)."
    assert avvisi[0]["dipendente_id"] == anna.id


def test_avvisi_di_altri_turni_e_di_altri_dipendenti_non_compaiono(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente,
    anna: Dipendente,
) -> None:
    crea_turno(db, settimana, cassa, alle(8, 9), alle(8, 14))  # altro turno non assegnato
    crea_turno(db, settimana, cassa, alle(9, 9), alle(9, 14), anna)  # Anna oltre il monte ore

    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00", mario))

    assert risposta.json()["avvisi"] == []


# --- POST /turni: settimana, esistenza, dati malformati ---------------------------------------------------


def test_turno_che_inizia_fuori_dalla_settimana_risponde_422(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "2026-12-15T09:00", "2026-12-15T14:00", mario))

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "TURNO_FUORI_SETTIMANA"
    assert risposta.json()["errore"]["messaggio"] == (
        "Il turno inizia il 15/12/2026, fuori dalla settimana dal 07/12 al 13/12."
    )
    assert conta_turni(db) == 0


def test_settimana_inesistente_risponde_404(client_responsabile: TestClient, cassa: Competenza) -> None:
    risposta = client_responsabile.post("/turni", json={
        "settimana_id": 999, "competenza_id": cassa.id, "inizio": "2026-12-07T09:00", "fine": "2026-12-07T14:00"
    })

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "SETTIMANA_NON_TROVATA"
    assert risposta.json()["errore"]["messaggio"] == "La settimana con id 999 non esiste."


def test_dipendente_inesistente_risponde_404(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza
) -> None:
    dati = corpo(settimana, cassa, "2026-12-07T09:00", "2026-12-07T14:00") | {"dipendente_id": 999}

    risposta = client_responsabile.post("/turni", json=dati)

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "DIPENDENTE_NON_TROVATO"


def test_competenza_inesistente_risponde_404(client_responsabile: TestClient, settimana: Settimana) -> None:
    risposta = client_responsabile.post("/turni", json={
        "settimana_id": settimana.id, "competenza_id": 999, "inizio": "2026-12-07T09:00", "fine": "2026-12-07T14:00"
    })

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "COMPETENZA_NON_TROVATA"


def test_orario_malformato_risponde_dati_non_validi(
    client_responsabile: TestClient, settimana: Settimana, cassa: Competenza
) -> None:
    risposta = client_responsabile.post("/turni", json=corpo(settimana, cassa, "lunedì alle 9", "2026-12-07T14:00"))

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"


# --- GET /turni/{id} ------------------------------------------------------------------------------------


def test_dettaglio_turno(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.get(f"/turni/{turno.id}")

    assert risposta.status_code == 200
    corpo_risposta = risposta.json()
    assert corpo_risposta["id"] == turno.id
    assert corpo_risposta["inizio"] == "2026-12-07T09:00:00+01:00"
    assert corpo_risposta["dipendente"]["matricola"] == "D001"


def test_dettaglio_turno_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.get("/turni/999")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "TURNO_NON_TROVATO"
    assert risposta.json()["errore"]["messaggio"] == "Il turno con id 999 non esiste."


# --- PATCH /turni/{id} ----------------------------------------------------------------------------------


def test_spostare_un_turno_non_lo_mette_in_conflitto_con_se_stesso(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    # 10:00–15:00 si sovrappone al VECCHIO orario dello stesso turno: non è un conflitto.
    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"inizio": "2026-12-07T10:00", "fine": "2026-12-07T15:00"})

    assert risposta.status_code == 200
    assert risposta.json()["turno"]["inizio"] == "2026-12-07T10:00:00+01:00"
    assert risposta.json()["avvisi"] == []


def test_patch_parziale_cambia_solo_i_campi_inviati(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"fine": "2026-12-07T13:00"})

    assert risposta.status_code == 200
    modificato = risposta.json()["turno"]
    assert modificato["inizio"] == "2026-12-07T09:00:00+01:00"  # invariato
    assert modificato["fine"] == "2026-12-07T13:00:00+01:00"  # cambiato
    assert modificato["dipendente"]["id"] == mario.id  # dipendente_id assente → assegnazione invariata
    assert modificato["competenza"]["id"] == cassa.id


def test_patch_con_dipendente_null_toglie_l_assegnazione(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"dipendente_id": None})

    assert risposta.status_code == 200
    assert risposta.json()["turno"]["dipendente"] is None
    assert codici(risposta.json()["avvisi"]) == ["TURNO_NON_ASSEGNATO"]
    db.expire_all()  # rilegge dal DB invece di usare i valori in memoria
    assert db.get(Turno, turno.id).dipendente_id is None


def test_patch_assegna_un_turno_da_assegnare(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14))

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"dipendente_id": mario.id})

    assert risposta.status_code == 200
    assert risposta.json()["turno"]["dipendente"]["id"] == mario.id
    assert risposta.json()["avvisi"] == []


def test_patch_che_rende_il_turno_non_valido_risponde_409_e_non_cambia_il_db(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)
    turno = crea_turno(db, settimana, cassa, alle(7, 15), alle(7, 19), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"inizio": "2026-12-07T12:00"})

    controlla_bloccato(risposta, "TURNO_SOVRAPPOSTO")
    # expire_all: se la rotta avesse scritto il nuovo orario (anche solo con un autoflush), qui lo vedremmo.
    db.expire_all()
    assert db.get(Turno, turno.id).inizio == alle(7, 15)


def test_patch_con_competenza_non_posseduta_risponde_409(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, cucina: Competenza,
    mario: Dipendente,
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"competenza_id": cucina.id})

    controlla_bloccato(risposta, "COMPETENZA_NON_POSSEDUTA")
    db.expire_all()
    assert db.get(Turno, turno.id).competenza_id == cassa.id


def test_patch_aggiorna_aggiornato_da_e_aggiornato_il(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente,
    responsabile: Utente,
) -> None:
    vecchia_data = datetime(2026, 12, 1, 10, 0, tzinfo=ROMA)
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario, aggiornato_il=vecchia_data)
    assert turno.aggiornato_da is None

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"fine": "2026-12-07T13:00"})

    assert risposta.status_code == 200
    db.expire_all()
    salvato = db.get(Turno, turno.id)
    assert salvato.aggiornato_da == responsabile.id
    assert salvato.aggiornato_il > vecchia_data


def test_patch_fuori_settimana_risponde_422(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"inizio": "2026-12-14T09:00", "fine": "2026-12-14T14:00"})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "TURNO_FUORI_SETTIMANA"


def test_patch_non_accetta_settimana_id(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.patch(f"/turni/{turno.id}", json={"settimana_id": settimana.id})

    assert risposta.status_code == 422
    assert codice_errore(risposta) == "DATI_NON_VALIDI"
    assert risposta.json()["errore"]["dettagli"]["campi"][0]["campo"] == "settimana_id"


def test_patch_turno_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.patch("/turni/999", json={"fine": "2026-12-07T13:00"})

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "TURNO_NON_TROVATO"


def test_patch_con_dipendente_o_competenza_inesistenti_risponde_404(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    assert codice_errore(client_responsabile.patch(f"/turni/{turno.id}", json={"dipendente_id": 999})) == "DIPENDENTE_NON_TROVATO"
    assert codice_errore(client_responsabile.patch(f"/turni/{turno.id}", json={"competenza_id": 999})) == "COMPETENZA_NON_TROVATA"


# --- DELETE /turni/{id} ---------------------------------------------------------------------------------


def test_elimina_turno(
    client_responsabile: TestClient, db: Session, settimana: Settimana, cassa: Competenza, mario: Dipendente
) -> None:
    turno = crea_turno(db, settimana, cassa, alle(7, 9), alle(7, 14), mario)

    risposta = client_responsabile.delete(f"/turni/{turno.id}")

    assert risposta.status_code == 204
    assert risposta.content == b""
    assert conta_turni(db) == 0
    assert client_responsabile.get(f"/turni/{turno.id}").status_code == 404


def test_elimina_turno_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.delete("/turni/999")

    assert risposta.status_code == 404
    assert codice_errore(risposta) == "TURNO_NON_TROVATO"
