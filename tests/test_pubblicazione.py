"""Test della pubblicazione (T23, US-13): la funzione pura `rifiuto_pubblicazione` e POST /settimane/{data}/pubblica."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modelli import Competenza, Dipendente, Settimana, Turno
from app.servizi.problemi import Problema
from app.servizi.settimane import rifiuto_pubblicazione
from app.servizi.tempo import ROMA

PUBBLICA = "/settimane/2026-12-07/pubblica"
AVVISO = Problema("TURNO_NON_ASSEGNATO", "avviso", "Avviso di prova.")
BLOCCANTE = Problema("DIPENDENTE_INATTIVO", "bloccante", "Bloccante di prova.")


# --- Funzione pura: niente database -------------------------------------------------------------------


def test_senza_problemi_si_pubblica() -> None:
    assert rifiuto_pubblicazione([], conferma_avvisi=False) is None


def test_avvisi_confermati_si_pubblica() -> None:
    assert rifiuto_pubblicazione([AVVISO], conferma_avvisi=True) is None


@pytest.mark.parametrize(("numero", "messaggio"), [
    (1, "La settimana contiene 1 avviso. Confermi la pubblicazione?"),
    (3, "La settimana contiene 3 avvisi. Confermi la pubblicazione?"),
])
def test_messaggio_avvisi_singolare_e_plurale(numero: int, messaggio: str) -> None:
    rifiuto = rifiuto_pubblicazione([AVVISO] * numero, conferma_avvisi=False)

    assert rifiuto.codice == "AVVISI_DA_CONFERMARE"
    assert rifiuto.messaggio == messaggio


@pytest.mark.parametrize(("numero", "messaggio"), [
    (1, "La settimana contiene 1 problema bloccante: correggilo prima di pubblicare."),
    (2, "La settimana contiene 2 problemi bloccanti: correggili prima di pubblicare."),
])
def test_messaggio_bloccanti_singolare_e_plurale(numero: int, messaggio: str) -> None:
    rifiuto = rifiuto_pubblicazione([BLOCCANTE] * numero, conferma_avvisi=False)

    assert rifiuto.codice == "SETTIMANA_CON_ERRORI"
    assert rifiuto.messaggio == messaggio


def test_con_bloccanti_e_avvisi_vincono_i_bloccanti() -> None:
    rifiuto = rifiuto_pubblicazione([AVVISO, BLOCCANTE], conferma_avvisi=True)

    assert rifiuto.codice == "SETTIMANA_CON_ERRORI"
    assert rifiuto.problemi == [BLOCCANTE]


# --- Rotta: dati di partenza ---------------------------------------------------------------------------


def alle(giorno: int, ora: int) -> datetime:
    """Un istante di dicembre 2026 in ora italiana, es. alle(7, 9) = lunedì 07/12/2026 09:00."""
    return datetime(2026, 12, giorno, ora, tzinfo=ROMA)


@pytest.fixture
def mario(db: Session) -> Dipendente:
    dipendente = Dipendente(matricola="D001", nome="Mario", cognome="Rossi", monte_ore=Decimal(40),
                            competenze=[Competenza(nome="Cassa")])
    db.add(dipendente)
    db.commit()
    return dipendente


@pytest.fixture
def settimana(db: Session) -> Settimana:
    """La settimana del 07/12/2026, vuota e in bozza."""
    settimana = Settimana(data_inizio=date(2026, 12, 7))
    db.add(settimana)
    db.commit()
    return settimana


def dati_turno(settimana: Settimana, mario: Dipendente, giorno: int) -> dict:
    """Corpo di POST /turni: 09:00-14:00 in Cassa. I turni si creano dalla rotta, che salva `aggiornato_il` vero."""
    return {"settimana_id": settimana.id, "dipendente_id": mario.id,
            "competenza_id": mario.competenze[0].id,
            "inizio": f"2026-12-{giorno:02}T09:00", "fine": f"2026-12-{giorno:02}T14:00"}


def crea_turno(db: Session, settimana: Settimana, mario: Dipendente, assegnato: bool = True) -> Turno:
    """Un turno lunedì 09:00-14:00. Se non è assegnato, la settimana ha un avviso (TURNO_NON_ASSEGNATO)."""
    turno = Turno(settimana=settimana, competenza=mario.competenze[0], dipendente=mario if assegnato else None,
                  inizio=alle(7, 9), fine=alle(7, 14))
    db.add(turno)
    db.commit()
    return turno


def controlla_ancora_in_bozza(db: Session, settimana: Settimana) -> None:
    db.expire_all()  # dimentica i valori in memoria: i prossimi si rileggono davvero dal database
    assert settimana.stato == "bozza"
    assert settimana.pubblicata_il is None


# --- Rotta: pubblicazione riuscita ----------------------------------------------------------------------


def test_pubblica_settimana_senza_problemi(
    client_responsabile: TestClient, db: Session, settimana: Settimana, mario: Dipendente
) -> None:
    crea_turno(db, settimana, mario)

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})

    assert risposta.status_code == 200
    corpo = risposta.json()
    assert set(corpo) == {"id", "data_inizio", "stato", "pubblicata_il"}
    assert corpo["id"] == settimana.id
    assert corpo["stato"] == "pubblicata"
    assert corpo["pubblicata_il"] is not None
    db.expire_all()
    assert settimana.stato == "pubblicata"
    assert settimana.pubblicata_il is not None


def test_ripubblicare_aggiorna_pubblicata_il(
    client_responsabile: TestClient, db: Session, settimana: Settimana
) -> None:
    client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})
    db.expire_all()
    prima_pubblicazione = settimana.pubblicata_il

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})

    assert risposta.status_code == 200
    db.expire_all()
    assert settimana.stato == "pubblicata"
    assert settimana.pubblicata_il > prima_pubblicazione


# --- Rotta: avvisi e bloccanti --------------------------------------------------------------------------


def test_avvisi_senza_conferma_rispondono_409_e_non_cambiano_nulla(
    client_responsabile: TestClient, db: Session, settimana: Settimana, mario: Dipendente
) -> None:
    crea_turno(db, settimana, mario, assegnato=False)

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "AVVISI_DA_CONFERMARE"
    assert errore["messaggio"] == "La settimana contiene 1 avviso. Confermi la pubblicazione?"
    # Gli stessi problemi, nella stessa forma, di GET /settimane/{data}.
    problemi = client_responsabile.get("/settimane/2026-12-07").json()["problemi"]
    assert [p["codice"] for p in problemi] == ["TURNO_NON_ASSEGNATO"]
    assert errore["dettagli"] == {"problemi": problemi}
    controlla_ancora_in_bozza(db, settimana)


def test_avvisi_con_conferma_si_pubblica(
    client_responsabile: TestClient, db: Session, settimana: Settimana, mario: Dipendente
) -> None:
    crea_turno(db, settimana, mario, assegnato=False)

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": True})

    assert risposta.status_code == 200
    assert risposta.json()["stato"] == "pubblicata"


@pytest.mark.parametrize("conferma_avvisi", [False, True])
def test_bloccanti_impediscono_la_pubblicazione_anche_con_conferma(
    client_responsabile: TestClient, db: Session, settimana: Settimana, mario: Dipendente, conferma_avvisi: bool
) -> None:
    crea_turno(db, settimana, mario)
    mario.attivo = False  # disattivato DOPO aver ricevuto il turno: il turno salvato diventa un problema bloccante
    db.commit()

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": conferma_avvisi})

    assert risposta.status_code == 409
    errore = risposta.json()["errore"]
    assert errore["codice"] == "SETTIMANA_CON_ERRORI"
    problemi = client_responsabile.get("/settimane/2026-12-07").json()["problemi"]
    assert [p["codice"] for p in problemi] == ["DIPENDENTE_INATTIVO"]
    assert errore["dettagli"] == {"problemi": problemi}
    controlla_ancora_in_bozza(db, settimana)


def test_ripubblicazione_rifiutata_lascia_la_pubblicazione_precedente(
    client_responsabile: TestClient, db: Session, settimana: Settimana, mario: Dipendente
) -> None:
    client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})
    db.expire_all()
    prima_pubblicazione = settimana.pubblicata_il
    crea_turno(db, settimana, mario, assegnato=False)

    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})

    assert risposta.status_code == 409
    db.expire_all()
    assert settimana.stato == "pubblicata"
    assert settimana.pubblicata_il == prima_pubblicazione


# --- Rotta: modificato_dopo_pubblicazione (D09) ----------------------------------------------------------


def test_modificato_dopo_pubblicazione_prima_e_dopo(
    client_responsabile: TestClient, settimana: Settimana, mario: Dipendente
) -> None:
    def modificati() -> list[bool]:
        turni = client_responsabile.get("/settimane/2026-12-07").json()["turni"]
        return [turno["modificato_dopo_pubblicazione"] for turno in turni]

    # Turno di lunedì salvato PRIMA della pubblicazione, turno di martedì salvato DOPO.
    client_responsabile.post("/turni", json=dati_turno(settimana, mario, 7))
    client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})
    assert modificati() == [False]
    client_responsabile.post("/turni", json=dati_turno(settimana, mario, 8))
    assert modificati() == [False, True]

    # Ripubblicando, i dipendenti vedono la versione nuova: nessun turno è più "modificato dopo".
    client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})
    assert modificati() == [False, False]


# --- Rotta: settimana inesistente o data sbagliata --------------------------------------------------------


def test_settimana_inesistente_risponde_404(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post(PUBBLICA, json={"conferma_avvisi": False})

    assert risposta.status_code == 404
    assert risposta.json()["errore"]["codice"] == "SETTIMANA_NON_TROVATA"


def test_data_non_lunedi_risponde_422(client_responsabile: TestClient) -> None:
    risposta = client_responsabile.post("/settimane/2026-12-09/pubblica", json={"conferma_avvisi": False})

    assert risposta.status_code == 422
    assert risposta.json()["errore"]["codice"] == "DATA_NON_LUNEDI"
