"""Dati di prova per la demo (vedi docs/02-database.md, sezione «Dati di prova (seed)»).

Uso, dalla root della repository con il .venv attivo:

    python seed.py

Il seed si può rilanciare quante volte si vuole: prima svuota tutte le tabelle, poi le ripopola.
Account demo (password `demo1234`, salvata come hash): responsabile@demo.it e mario.rossi@demo.it (D001).

La settimana demo è quella corrente e contiene APPOSTA quattro problemi, così la demo mostra subito gli avvisi:
  1. indisponibilità violata: Sara Esposito (D003) lavora mercoledì sera, ma il mercoledì 18-23 non è disponibile;
  2. monte ore superato:      Mario Rossi (D001) ha 45 ore pianificate su 40;
  3. turno da assegnare:      sabato sera c'è un turno di Sala senza dipendente;
  4. fascia sotto fabbisogno: domenica a pranzo nessuno in Cucina (serve almeno 1 persona).
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.modelli import Competenza, Dipendente, Fabbisogno, Indisponibilita, Settimana, Turno, Utente
from app.sicurezza import calcola_hash_password

ROMA = ZoneInfo("Europe/Rome")

# Giorni della settimana come nel database: 0 = lunedì ... 6 = domenica
LUN, MAR, MER, GIO, VEN, SAB, DOM = range(7)

COMPETENZE = ["Cassa", "Cucina", "Sala"]

# (matricola, nome, cognome, monte ore settimanale, competenze, attivo)
DIPENDENTI = [
    ("D001", "Mario", "Rossi", 40, ["Cassa", "Sala"], True),
    ("D002", "Giulia", "Bianchi", 30, ["Cassa"], True),
    ("D003", "Sara", "Esposito", 24, ["Sala"], True),
    ("D004", "Paolo", "Romano", 20, ["Cassa", "Sala"], True),
    ("D005", "Chiara", "Colombo", 40, ["Cucina"], True),
    ("D006", "Marco", "Ricci", 30, ["Cucina"], True),
    ("D007", "Luca", "Verdi", 24, ["Cucina"], False),  # l'unico non più attivo
    ("D008", "Elena", "Marino", 20, ["Cucina", "Sala"], True),
    ("D009", "Andrea", "Greco", 40, ["Sala"], True),
    ("D010", "Francesca", "Bruno", 30, ["Sala", "Cassa"], True),
    ("D011", "Davide", "Gallo", 24, ["Cucina"], True),
    ("D012", "Martina", "Conti", 20, ["Sala"], True),
    ("D013", "Simone", "De Luca", 40, ["Cucina", "Sala"], True),
    ("D014", "Alessia", "Mancini", 30, ["Cassa"], True),
    ("D015", "Matteo", "Costa", 24, ["Sala"], True),
    ("D016", "Valentina", "Giordano", 20, ["Cassa", "Cucina"], True),
    ("D017", "Lorenzo", "Rizzo", 30, ["Cucina"], True),
    ("D018", "Sofia", "Lombardi", 24, ["Sala", "Cassa"], True),
    ("D019", "Federico", "Moretti", 20, ["Cassa", "Cucina", "Sala"], True),
    ("D020", "Giorgia", "Barbieri", 20, ["Sala"], True),
]

# Account per il login: (email, ruolo di accesso, matricola del dipendente collegato o None).
# Password uguale per tutti, SOLO per la demo (è scritta anche nel README).
PASSWORD_DEMO = "demo1234"
ACCOUNT = [
    ("responsabile@demo.it", "responsabile", None),
    ("mario.rossi@demo.it", "dipendente", "D001"),
]

# Fasce ricorrenti in cui il dipendente NON lavora: (matricola, giorno, inizio, fine)
INDISPONIBILITA = [
    ("D001", LUN, time(8, 0), time(10, 0)),
    ("D003", MER, time(18, 0), time(23, 0)),  # violata apposta nella settimana demo
    ("D006", DOM, time(8, 0), time(16, 0)),
    ("D010", MAR, time(14, 0), time(18, 0)),
    ("D012", VEN, time(18, 0), time(23, 0)),
    ("D015", SAB, time(9, 0), time(13, 0)),
]

# Fabbisogno: per ogni giorno e ogni competenza serve almeno 1 persona a pranzo e a cena
FASCE_FABBISOGNO = [(time(12, 0), time(15, 0)), (time(19, 0), time(23, 0))]
MINIMO_PERSONE = 1

# Orari dei turni: iniziano un'ora prima della fascia per preparare il locale
ORARI_TURNI = {
    "pranzo": (time(11, 0), time(15, 0)),  # 4 ore
    "cena": (time(18, 0), time(23, 0)),  # 5 ore
}

# Turni della settimana demo: (giorno, turno, competenza, matricola). None = turno da assegnare.
TURNI_DEMO = [
    # Cassa: Mario Rossi lavora troppo -> 45 ore su 40 (MONTE ORE SUPERATO)
    (LUN, "pranzo", "Cassa", "D001"), (LUN, "cena", "Cassa", "D001"),
    (MAR, "pranzo", "Cassa", "D001"), (MAR, "cena", "Cassa", "D001"),
    (MER, "pranzo", "Cassa", "D001"), (MER, "cena", "Cassa", "D001"),
    (GIO, "pranzo", "Cassa", "D001"), (GIO, "cena", "Cassa", "D001"),
    (VEN, "pranzo", "Cassa", "D001"), (VEN, "cena", "Cassa", "D002"),
    (SAB, "pranzo", "Cassa", "D014"), (SAB, "cena", "Cassa", "D002"),
    (DOM, "pranzo", "Cassa", "D014"), (DOM, "cena", "Cassa", "D018"),
    # Cucina: domenica a pranzo manca apposta (FASCIA SOTTO FABBISOGNO)
    (LUN, "pranzo", "Cucina", "D005"), (LUN, "cena", "Cucina", "D005"),
    (MAR, "pranzo", "Cucina", "D011"), (MAR, "cena", "Cucina", "D017"),
    (MER, "pranzo", "Cucina", "D005"), (MER, "cena", "Cucina", "D013"),
    (GIO, "pranzo", "Cucina", "D017"), (GIO, "cena", "Cucina", "D005"),
    (VEN, "pranzo", "Cucina", "D011"), (VEN, "cena", "Cucina", "D017"),
    (SAB, "pranzo", "Cucina", "D006"), (SAB, "cena", "Cucina", "D013"),
    (DOM, "cena", "Cucina", "D011"),
    # Sala
    (LUN, "pranzo", "Sala", "D009"), (LUN, "cena", "Sala", "D003"),
    (MAR, "pranzo", "Sala", "D003"), (MAR, "cena", "Sala", "D009"),
    (MER, "pranzo", "Sala", "D012"),
    (MER, "cena", "Sala", "D003"),  # Sara non è disponibile il mercoledì 18-23 (INDISPONIBILITÀ VIOLATA)
    (GIO, "pranzo", "Sala", "D020"), (GIO, "cena", "Sala", "D010"),
    (VEN, "pranzo", "Sala", "D015"), (VEN, "cena", "Sala", "D009"),
    (SAB, "pranzo", "Sala", "D020"), (SAB, "cena", "Sala", "D001"),
    (SAB, "cena", "Sala", None),  # rinforzo per il sabato sera ancora senza nome (TURNO DA ASSEGNARE)
    (DOM, "pranzo", "Sala", "D012"), (DOM, "cena", "Sala", "D010"),
]


def lunedi_corrente() -> date:
    """Il lunedì della settimana in corso (ora italiana)."""
    oggi = datetime.now(ROMA).date()
    return oggi - timedelta(days=oggi.weekday())  # weekday(): 0 = lunedì


def svuota_tabelle(db: Session) -> None:
    """Cancella tutti i dati, così il seed si può rilanciare.

    TRUNCATE svuota le tabelle in un colpo; RESTART IDENTITY fa ripartire gli id da 1 (D001 avrà id 1).
    """
    db.execute(text(
        "TRUNCATE turni, settimane, fabbisogno, indisponibilita, dipendenti_competenze, "
        "utenti, competenze, dipendenti RESTART IDENTITY CASCADE"
    ))
    # Gli oggetti eventualmente rimasti in memoria nella sessione non esistono più nel database: li dimentichiamo.
    db.expunge_all()


def crea_competenze(db: Session) -> dict[str, Competenza]:
    """Crea le competenze e le restituisce per nome: {"Cassa": <Competenza>, ...}."""
    competenze = {nome: Competenza(nome=nome) for nome in COMPETENZE}
    db.add_all(competenze.values())
    return competenze


def crea_dipendenti(db: Session, competenze: dict[str, Competenza]) -> dict[str, Dipendente]:
    """Crea i 20 dipendenti e li restituisce per matricola: {"D001": <Dipendente>, ...}."""
    dipendenti = {}
    for matricola, nome, cognome, monte_ore, nomi_competenze, attivo in DIPENDENTI:
        dipendenti[matricola] = Dipendente(
            matricola=matricola,
            nome=nome,
            cognome=cognome,
            monte_ore=Decimal(monte_ore),
            attivo=attivo,
            competenze=[competenze[n] for n in nomi_competenze],
        )
    db.add_all(dipendenti.values())
    return dipendenti


def crea_account(db: Session, dipendenti: dict[str, Dipendente]) -> None:
    """Crea gli account demo. Nel DB va solo l'hash della password, mai la password in chiaro."""
    password_hash = calcola_hash_password(PASSWORD_DEMO)
    for email, ruolo, matricola in ACCOUNT:
        db.add(Utente(
            email=email,
            password_hash=password_hash,
            ruolo_accesso=ruolo,
            dipendente=dipendenti[matricola] if matricola else None,
        ))


def crea_indisponibilita(db: Session, dipendenti: dict[str, Dipendente]) -> None:
    for matricola, giorno, inizio, fine in INDISPONIBILITA:
        db.add(Indisponibilita(dipendente=dipendenti[matricola], giorno_settimana=giorno, inizio=inizio, fine=fine))


def crea_fabbisogno(db: Session, competenze: dict[str, Competenza]) -> None:
    """Pranzo e cena, per ogni giorno della settimana e ogni competenza (7 x 2 x 3 = 42 righe)."""
    for giorno in range(7):
        for competenza in competenze.values():
            for inizio, fine in FASCE_FABBISOGNO:
                db.add(Fabbisogno(
                    competenza=competenza, giorno_settimana=giorno, inizio=inizio, fine=fine, minimo=MINIMO_PERSONE
                ))


def crea_settimana_demo(
    db: Session, competenze: dict[str, Competenza], dipendenti: dict[str, Dipendente]
) -> None:
    """Crea la settimana corrente (in bozza) con i turni di TURNI_DEMO."""
    lunedi = lunedi_corrente()
    settimana = Settimana(data_inizio=lunedi, stato="bozza")
    db.add(settimana)

    for giorno, tipo_turno, nome_competenza, matricola in TURNI_DEMO:
        data = lunedi + timedelta(days=giorno)
        ora_inizio, ora_fine = ORARI_TURNI[tipo_turno]
        db.add(Turno(
            settimana=settimana,
            competenza=competenze[nome_competenza],
            dipendente=dipendenti[matricola] if matricola else None,
            # datetime con il fuso di Roma: PostgreSQL lo salva in UTC senza perdere l'informazione
            inizio=datetime.combine(data, ora_inizio, tzinfo=ROMA),
            fine=datetime.combine(data, ora_fine, tzinfo=ROMA),
        ))


def popola(db: Session) -> None:
    """Svuota il database e inserisce tutti i dati di prova, in un'unica transazione.

    Riceve la sessione come parametro: `python seed.py` le passa quella del database di sviluppo,
    i test quella del database `shift_planner_test`.
    """
    svuota_tabelle(db)
    competenze = crea_competenze(db)
    dipendenti = crea_dipendenti(db, competenze)
    crea_account(db, dipendenti)
    crea_indisponibilita(db, dipendenti)
    crea_fabbisogno(db, competenze)
    crea_settimana_demo(db, competenze, dipendenti)
    db.commit()


def main() -> None:
    with SessionLocal() as db:
        popola(db)
    print(f"Seed completato: {len(DIPENDENTI)} dipendenti, {len(ACCOUNT)} account, {len(TURNI_DEMO)} turni "
          f"nella settimana demo del {lunedi_corrente():%d/%m/%Y}.")


if __name__ == "__main__":
    main()
