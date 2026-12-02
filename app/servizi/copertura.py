"""Copertura del fabbisogno e avviso COPERTURA_INSUFFICIENTE (T13). Funzioni pure: niente DB e niente FastAPI.

Algoritmo (docs/04, "Copertura"):
1. ogni riga di fabbisogno, nel giorno corrispondente della settimana, si divide in slot da 30 minuti;
2. in ogni slot si contano i turni ASSEGNATI con quella competenza che coprono TUTTO lo slot;
3. presenti < minimo → slot scoperto;
4. gli slot scoperti consecutivi si uniscono in un solo avviso (12:00–13:30 invece di tre avvisi da mezz'ora).

I confronti si fanno in UTC con `in_utc` (vedi il commento in cima a validazione.py): nella notte del cambio ora ogni istante
ha così un solo valore.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.modelli import Competenza, Fabbisogno, Turno
from app.servizi.problemi import Problema
from app.servizi.tempo import fascia_del_giorno, in_ora_italiana, in_utc, nome_giorno

DURATA_SLOT = timedelta(minutes=30)


@dataclass
class SlotCopertura:
    """Una riga di `copertura` in GET /settimane/{data_inizio} (docs/03): mezz'ora di una fascia di fabbisogno."""

    giorno_settimana: int  # 0 = lunedì ... 6 = domenica
    data: date
    inizio: time  # ora italiana, "12:00" nel JSON
    fine: time  # "12:30"
    competenza: Competenza  # nel JSON diventa { "id": 2, "nome": "Cucina" }
    minimo: int
    presenti: int
    scoperta: bool  # True se presenti < minimo


def calcola_copertura(turni: list[Turno], fabbisogno: list[Fabbisogno], data_inizio: date) -> list[SlotCopertura]:
    """Tutti gli slot da 30 minuti dei fabbisogni della settimana del lunedì `data_inizio`, con quanti presenti.

    - `fabbisogno`: le righe ricorrenti (giorno_settimana, fascia, competenza, minimo), con `competenza` caricata;
    - `turni`: possono esserci anche turni di altre settimane: un turno domenica 22:00 → lunedì 02:00 copre
      anche gli slot del lunedì mattina (il turno viene "tagliato" sui giorni che tocca, docs/04 punto 5).

    Se la fascia non è un multiplo di 30 minuti (es. 12:00–12:45) l'ultimo slot è più corto (12:30–12:45).
    Ordine: per data, poi competenza (id), poi orario: così gli slot dello stesso giorno e competenza sono vicini.
    """
    slot = []
    for riga in fabbisogno:
        giorno = data_inizio + timedelta(days=riga.giorno_settimana)
        inizio_fascia, fine_fascia = fascia_del_giorno(giorno, riga.inizio, riga.fine)
        inizio_slot = in_utc(inizio_fascia)
        fine_fascia = in_utc(fine_fascia)
        while inizio_slot < fine_fascia:
            fine_slot = min(inizio_slot + DURATA_SLOT, fine_fascia)
            presenti = _conta_presenti(turni, riga.competenza_id, inizio_slot, fine_slot)
            slot.append(SlotCopertura(
                giorno_settimana=riga.giorno_settimana,
                data=giorno,
                inizio=in_ora_italiana(inizio_slot).time(),
                fine=in_ora_italiana(fine_slot).time(),
                competenza=riga.competenza,
                minimo=riga.minimo,
                presenti=presenti,
                scoperta=presenti < riga.minimo,
            ))
            inizio_slot = fine_slot
    slot.sort(key=lambda s: (s.data, s.competenza.id, s.inizio))
    return slot


def _conta_presenti(turni: list[Turno], competenza_id: int, inizio_slot: datetime, fine_slot: datetime) -> int:
    """Quanti turni ASSEGNATI con quella competenza coprono TUTTO lo slot (inizio e fine già in UTC).

    - Un turno da assegnare non conta: non c'è nessuno in servizio (ha già il suo avviso TURNO_NON_ASSEGNATO).
    - Un turno che copre solo metà slot non conta: 12:15–15:00 non copre lo slot 12:00–12:30.
    """
    presenti = 0
    for turno in turni:
        if turno.dipendente_id is None or turno.competenza_id != competenza_id:
            continue
        if in_utc(turno.inizio) <= inizio_slot and in_utc(turno.fine) >= fine_slot:
            presenti += 1
    return presenti


def problemi_copertura(slot: list[SlotCopertura]) -> list[Problema]:
    """Un avviso COPERTURA_INSUFFICIENTE per ogni gruppo di slot scoperti consecutivi.

    Due slot scoperti si uniscono se sono dello stesso giorno e competenza, uno inizia dove finisce l'altro
    e hanno lo stesso "problema", cioè stessi `minimo` e `presenti`. Se i presenti cambiano (12:00–12:30 0 su 2,
    12:30–13:30 1 su 2) restano due avvisi: così ogni messaggio dice un numero vero per tutta la sua fascia.
    """
    gruppi: list[list[SlotCopertura]] = []
    for attuale in sorted(slot, key=lambda s: (s.data, s.competenza.id, s.inizio)):
        if not attuale.scoperta:
            continue
        if gruppi and _continua(gruppi[-1][-1], attuale):
            gruppi[-1].append(attuale)
        else:
            gruppi.append([attuale])
    return [_copertura_insufficiente(gruppo[0], gruppo[-1]) for gruppo in gruppi]


def _continua(precedente: SlotCopertura, attuale: SlotCopertura) -> bool:
    """True se `attuale` prosegue senza interruzioni lo stesso problema di `precedente`."""
    return (
        precedente.data == attuale.data
        and precedente.competenza.id == attuale.competenza.id
        and precedente.fine == attuale.inizio
        and precedente.minimo == attuale.minimo
        and precedente.presenti == attuale.presenti
    )


def _quante_persone(presenti: int, minimo: int) -> str:
    """La parte finale del messaggio, con singolare e plurale giusti.

    Esempi: (1, 2) → "c'è 1 persona su 2 richieste"; (0, 1) → "ci sono 0 persone su 1 richiesta".
    In italiano lo zero vuole il plurale ("0 persone"): il singolare è solo per 1.
    """
    if presenti == 1:
        quanti = "c'è 1 persona"
    else:
        quanti = f"ci sono {presenti} persone"
    richieste = "richiesta" if minimo == 1 else "richieste"
    return f"{quanti} su {minimo} {richieste}"


def _copertura_insufficiente(primo: SlotCopertura, ultimo: SlotCopertura) -> Problema:
    """L'avviso per il gruppo di slot che va da `primo` a `ultimo` (stesso giorno, competenza e presenti)."""
    giorno = f"{nome_giorno(primo.giorno_settimana)} {primo.data:%d/%m}".capitalize()  # "Lunedì 07/12"
    return Problema(
        codice="COPERTURA_INSUFFICIENTE",
        gravita="avviso",
        messaggio=(f"{giorno} dalle {primo.inizio:%H:%M} alle {ultimo.fine:%H:%M} in {primo.competenza.nome} "
                   f"{_quante_persone(primo.presenti, primo.minimo)}."),
        dettagli={
            "data": primo.data.isoformat(),
            "inizio": f"{primo.inizio:%H:%M}",
            "fine": f"{ultimo.fine:%H:%M}",
            "competenza_id": primo.competenza.id,
            "minimo": primo.minimo,
            "presenti": primo.presenti,
        },
    )
