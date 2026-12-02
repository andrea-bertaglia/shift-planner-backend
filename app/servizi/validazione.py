"""Motore di validazione: controlli sul singolo turno (T12) e sull'intera settimana (T13). Funzioni pure: niente DB e niente FastAPI.

`controlla_turno` riceve dati già caricati dalla rotta e restituisce una lista di `Problema`
(vuota = tutto in ordine). Non solleva eccezioni: decide la rotta cosa fare dei bloccanti (docs/04).

PERCHÉ SI CONFRONTA IN UTC
Se due datetime hanno lo stesso fuso (`ROMA`), Python li confronta e li sottrae "da orologio", ignorando
il cambio ora. Nella notte di ottobre l'ora 02:00–03:00 esiste due volte: un turno 02:00–03:00 della
"seconda volta" verrebbe considerato sovrapposto a uno 02:00–03:00 della "prima volta", anche se sono
due ore diverse. In UTC ogni istante ha un solo valore, quindi sovrapposizioni e durate sono sempre giuste.
"""

from datetime import date, timedelta
from typing import Literal

from app.modelli import Dipendente, Fabbisogno, Indisponibilita, Turno
from app.servizi.copertura import calcola_copertura, problemi_copertura
from app.servizi.problemi import Problema, chi, giorno_e_data, nome_competenza, ora, ore
from app.servizi.riepilogo_ore import calcola_riepilogo_ore, problemi_monte_ore
from app.servizi.tempo import (
    appartiene_alla_settimana,
    durata_ore,
    fascia_del_giorno,
    fine_dopo_inizio,
    giorno_con_articolo,
    in_ora_italiana,
    in_utc,
    si_sovrappongono,
)

# D10: un turno può durare al massimo 8 ore reali (8 esatte vanno bene). Una giornata spezzata = due turni.
DURATA_MASSIMA_ORE = 8


def controlla_turno(
    turno: Turno,
    dipendente: Dipendente | None,
    altri_turni_dipendente: list[Turno],
    indisponibilita: list[Indisponibilita],
) -> list[Problema]:
    """Tutti i problemi di UN turno: bloccanti (orario, durata, sovrapposizioni, dipendente) e avvisi.

    - `turno`: può essere nuovo (id None, POST) o già salvato (PATCH), con la relazione `competenza` caricata;
    - `dipendente`: quello assegnato, oppure None se il turno è da assegnare;
    - `altri_turni_dipendente`: i turni del dipendente vicini a questo (anche di un'altra settimana).
      Può contenere il turno stesso: viene escluso confrontando l'id;
    - `indisponibilita`: le fasce ricorrenti del dipendente.

    Ordine dei controlli: prima l'orario. Se fine <= inizio non ha senso calcolare durata, sovrapposizioni
    e indisponibilità (darebbero risultati strani), quindi quei controlli si saltano.
    """
    problemi: list[Problema] = []
    orario_valido = fine_dopo_inizio(in_utc(turno.inizio), in_utc(turno.fine))

    if not orario_valido:
        problemi.append(_orario_non_valido(turno))
    else:
        problemi += _durata_eccessiva(turno)

    if dipendente is None:
        # Nessuno a cui fare controlli: c'è solo da ricordare che il turno va assegnato.
        problemi.append(_turno_non_assegnato(turno))
        return problemi

    if orario_valido:
        problemi += _turni_sovrapposti(turno, dipendente, altri_turni_dipendente)
    if not dipendente.attivo:
        problemi.append(_problema(turno, dipendente, "DIPENDENTE_INATTIVO", "bloccante",
                                  f"{chi(dipendente)} non è più attivo e non può ricevere turni."))
    problemi += _competenza_non_posseduta(turno, dipendente)
    if orario_valido:
        problemi += _indisponibilita_colpite(turno, dipendente, indisponibilita)
    return problemi


def controlla_settimana(
    turni: list[Turno],
    dipendenti: list[Dipendente],
    indisponibilita: list[Indisponibilita],
    fabbisogno: list[Fabbisogno],
    data_inizio: date,
) -> list[Problema]:
    """Tutti i problemi della settimana del lunedì `data_inizio` (GET /settimane/{data}, pubblicazione).

    - `turni`: quelli della settimana più quelli a cavallo (fino a 8 ore prima e dopo, docs/04 punto 5).
      Si CONTROLLANO solo i turni che iniziano nella settimana; gli altri servono come "vicini" per le
      sovrapposizioni e per la copertura del lunedì mattina / domenica notte;
    - `dipendenti`: almeno tutti quelli assegnati ai turni, più gli attivi (per il riepilogo ore);
    - `indisponibilita`: quelle di tutti i dipendenti, insieme: qui si separano per dipendente;
    - `fabbisogno`: tutte le righe ricorrenti, con `competenza` caricata.

    Ordine dei problemi, sempre lo stesso a parità di dati:
    1. i problemi dei singoli turni (`controlla_turno`), in ordine di inizio del turno: si leggono come il calendario;
    2. MONTE_ORE_SUPERATO, per matricola (l'ordine del riepilogo ore);
    3. COPERTURA_INSUFFICIENTE, per giorno, competenza e orario.

    Restituisce solo i problemi, come dice docs/04. La rotta (T14) mostra anche riepilogo e copertura chiamando
    `calcola_riepilogo_ore` e `calcola_copertura`: rifare quei calcoli costa pochi millisecondi (~40 turni) e così
    ogni funzione fa una cosa sola.
    """
    dipendenti_per_id = {dipendente.id: dipendente for dipendente in dipendenti}
    problemi: list[Problema] = []

    turni_settimana = [t for t in turni if appartiene_alla_settimana(t.inizio, data_inizio)]
    # A parità di inizio decide l'id, così l'ordine è sempre lo stesso.
    turni_settimana.sort(key=lambda t: (in_utc(t.inizio), t.id or 0))
    for turno in turni_settimana:
        if turno.dipendente_id is None:
            problemi += controlla_turno(turno, None, [], [])
            continue
        dipendente = dipendenti_per_id[turno.dipendente_id]
        # Gli "altri" contengono anche il turno stesso: controlla_turno lo esclude confrontando l'id.
        suoi_turni = [t for t in turni if t.dipendente_id == dipendente.id]
        sue_indisponibilita = [i for i in indisponibilita if i.dipendente_id == dipendente.id]
        problemi += controlla_turno(turno, dipendente, suoi_turni, sue_indisponibilita)

    problemi += problemi_monte_ore(calcola_riepilogo_ore(turni, dipendenti, data_inizio))
    problemi += problemi_copertura(calcola_copertura(turni, fabbisogno, data_inizio))
    return problemi


# --- Un controllo per funzione -------------------------------------------------------------------------


def _problema(
    turno: Turno,
    dipendente: Dipendente | None,
    codice: str,
    gravita: Literal["bloccante", "avviso"],
    messaggio: str,
    **dettagli,
) -> Problema:
    """Costruisce un Problema compilando sempre turno_id e dipendente_id allo stesso modo."""
    return Problema(
        codice=codice,
        gravita=gravita,
        messaggio=messaggio,
        turno_id=turno.id,
        dipendente_id=dipendente.id if dipendente is not None else None,
        dettagli=dettagli,
    )


def _orario_non_valido(turno: Turno) -> Problema:
    inizio, fine = ora(turno.inizio), ora(turno.fine)
    # Se fine cade in un altro giorno (es. il giorno prima), il solo orario confonderebbe: si aggiunge il giorno.
    if giorno_e_data(turno.inizio) != giorno_e_data(turno.fine):
        inizio = f"{giorno_e_data(turno.inizio)} {inizio}"
        fine = f"{giorno_e_data(turno.fine)} {fine}"
    return _problema(turno, None, "ORARIO_NON_VALIDO", "bloccante",
                     f"L'orario di fine ({fine}) deve essere successivo all'inizio ({inizio}).",
                     inizio=ora(turno.inizio), fine=ora(turno.fine))


def _durata_eccessiva(turno: Turno) -> list[Problema]:
    durata = durata_ore(turno.inizio, turno.fine)  # ore REALI: già convertite in UTC dentro durata_ore
    if durata <= DURATA_MASSIMA_ORE:
        return []
    # "Quando": se il turno finisce in un altro giorno (es. turno di notte) si scrive il giorno anche alla fine.
    if giorno_e_data(turno.inizio) == giorno_e_data(turno.fine):
        quando = f"di {giorno_e_data(turno.inizio)} dalle {ora(turno.inizio)} alle {ora(turno.fine)}"
    else:
        quando = (f"dalle {ora(turno.inizio)} di {giorno_e_data(turno.inizio)} "
                  f"alle {ora(turno.fine)} di {giorno_e_data(turno.fine)}")
    return [_problema(turno, None, "DURATA_ECCESSIVA", "bloccante",
                      f"Il turno {quando} dura {ore(durata)} ore: il massimo consentito è {DURATA_MASSIMA_ORE}.",
                      durata_ore=str(durata), massimo_ore=DURATA_MASSIMA_ORE,
                      data=in_ora_italiana(turno.inizio).date().isoformat(),
                      inizio=ora(turno.inizio), fine=ora(turno.fine))]


def _turni_sovrapposti(turno: Turno, dipendente: Dipendente, altri: list[Turno]) -> list[Problema]:
    """Un problema per ogni altro turno del dipendente che si sovrappone a questo."""
    problemi = []
    for altro in altri:
        # Nella modifica (PATCH) il turno è già nel DB: non deve entrare in conflitto con sé stesso.
        if turno.id is not None and altro.id == turno.id:
            continue
        if si_sovrappongono(in_utc(turno.inizio), in_utc(turno.fine), in_utc(altro.inizio), in_utc(altro.fine)):
            problemi.append(_problema(
                turno, dipendente, "TURNO_SOVRAPPOSTO", "bloccante",
                f"{chi(dipendente)} ha già un turno {giorno_e_data(altro.inizio)} "
                f"dalle {ora(altro.inizio)} alle {ora(altro.fine)}.",
                turno_in_conflitto_id=altro.id,
                data=in_ora_italiana(altro.inizio).date().isoformat(),
                inizio=ora(altro.inizio),
                fine=ora(altro.fine),
            ))
    return problemi


def _competenza_non_posseduta(turno: Turno, dipendente: Dipendente) -> list[Problema]:
    # Si confrontano gli id: due oggetti Competenza diversi possono rappresentare la stessa riga del DB.
    if turno.competenza_id in [competenza.id for competenza in dipendente.competenze]:
        return []
    return [_problema(turno, dipendente, "COMPETENZA_NON_POSSEDUTA", "bloccante",
                      f"{chi(dipendente)} non ha la competenza {nome_competenza(turno)}.",
                      competenza_id=turno.competenza_id)]


def _indisponibilita_colpite(
    turno: Turno, dipendente: Dipendente, indisponibilita: list[Indisponibilita]
) -> list[Problema]:
    """Avvisi per le fasce di indisponibilità toccate dal turno.

    Un turno può toccare più giorni (domenica 22:00 → lunedì 02:00): si guarda OGNI giorno toccato e, per
    ognuno, le fasce di quel giorno della settimana, rese concrete con `fascia_del_giorno`. Confrontare il turno
    intero con la fascia di un giorno equivale a confrontare solo il "pezzo" di turno di quel giorno, perché
    la fascia sta tutta dentro quel giorno. Toccarsi soltanto (fine turno = inizio fascia) non è sovrapporsi.
    """
    problemi = []
    inizio, fine = in_utc(turno.inizio), in_utc(turno.fine)
    giorno = in_ora_italiana(turno.inizio).date()
    ultimo_giorno = in_ora_italiana(turno.fine).date()
    while giorno <= ultimo_giorno:
        for fascia in indisponibilita:
            if fascia.giorno_settimana != giorno.weekday():
                continue
            inizio_fascia, fine_fascia = fascia_del_giorno(giorno, fascia.inizio, fascia.fine)
            if si_sovrappongono(inizio, fine, in_utc(inizio_fascia), in_utc(fine_fascia)):
                problemi.append(_problema(
                    turno, dipendente, "DIPENDENTE_INDISPONIBILE", "avviso",
                    f"{chi(dipendente)} non è disponibile {giorno_con_articolo(fascia.giorno_settimana)} "
                    f"dalle {fascia.inizio:%H:%M} alle {fascia.fine:%H:%M}.",
                    indisponibilita_id=fascia.id,
                    data=giorno.isoformat(),
                    inizio=f"{fascia.inizio:%H:%M}",
                    fine=f"{fascia.fine:%H:%M}",
                ))
        giorno += timedelta(days=1)
    return problemi


def _turno_non_assegnato(turno: Turno) -> Problema:
    return _problema(turno, None, "TURNO_NON_ASSEGNATO", "avviso",
                     f"Turno di {nome_competenza(turno)} {giorno_e_data(turno.inizio)} "
                     f"{ora(turno.inizio)}–{ora(turno.fine)} ancora da assegnare.",
                     competenza_id=turno.competenza_id)
