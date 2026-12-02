"""Riepilogo delle ore della settimana e avviso MONTE_ORE_SUPERATO (T13). Funzioni pure: niente DB e niente FastAPI.

Regola del tempo (docs/04, punti 4–5): un turno conta TUTTE le sue ore nella settimana in cui INIZIA.
Il turno domenica 22:00 → lunedì 02:00 vale 4 ore per la settimana della domenica e 0 per quella dopo.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.modelli import Dipendente, Turno
from app.servizi.problemi import Problema, ore
from app.servizi.tempo import appartiene_alla_settimana, durata_ore


@dataclass
class RigaOre:
    """Una riga di `riepilogo_ore` in GET /settimane/{data_inizio} (docs/03)."""

    dipendente_id: int
    matricola: str
    nome_completo: str  # "Mario Rossi"
    ore_pianificate: Decimal  # somma delle durate reali dei turni della settimana
    monte_ore: Decimal  # ore di contratto
    differenza: Decimal  # ore_pianificate - monte_ore: positiva = ore in più, negativa = ore ancora libere


def calcola_riepilogo_ore(turni: list[Turno], dipendenti: list[Dipendente], data_inizio: date) -> list[RigaOre]:
    """Le ore pianificate di ogni dipendente nella settimana del lunedì `data_inizio`.

    - `turni`: possono esserci anche turni di altre settimane (la rotta li carica per le sovrapposizioni):
      contano solo quelli che INIZIANO in questa settimana. I turni da assegnare non contano per nessuno.
    - Chi compare: tutti i dipendenti ATTIVI (anche con 0 ore, così il responsabile vede chi ha ancora ore libere)
      più gli eventuali inattivi che hanno comunque turni nella settimana (per non far sparire quelle ore).
    - Ordine: per matricola (D001, D002, ...), lo stesso dell'anagrafica.
    """
    ore_per_dipendente: dict[int, Decimal] = {}
    for turno in turni:
        if turno.dipendente_id is None or not appartiene_alla_settimana(turno.inizio, data_inizio):
            continue
        precedenti = ore_per_dipendente.get(turno.dipendente_id, Decimal(0))
        ore_per_dipendente[turno.dipendente_id] = precedenti + durata_ore(turno.inizio, turno.fine)

    righe = []
    for dipendente in sorted(dipendenti, key=lambda d: d.matricola):
        if not dipendente.attivo and dipendente.id not in ore_per_dipendente:
            continue
        pianificate = ore_per_dipendente.get(dipendente.id, Decimal(0))
        righe.append(RigaOre(
            dipendente_id=dipendente.id,
            matricola=dipendente.matricola,
            nome_completo=f"{dipendente.nome} {dipendente.cognome}",
            ore_pianificate=pianificate,
            monte_ore=dipendente.monte_ore,
            differenza=pianificate - dipendente.monte_ore,
        ))
    return righe


def problemi_monte_ore(riepilogo: list[RigaOre]) -> list[Problema]:
    """Un avviso MONTE_ORE_SUPERATO per ogni dipendente con più ore del contratto, nell'ordine del riepilogo.

    Monte ore raggiunto esattamente (40 su 40) va bene: l'avviso scatta solo se si SUPERA (differenza > 0).
    """
    problemi = []
    for riga in riepilogo:
        if riga.differenza <= 0:
            continue
        problemi.append(Problema(
            codice="MONTE_ORE_SUPERATO",
            gravita="avviso",
            messaggio=(f"{riga.nome_completo} ({riga.matricola}) ha {ore(riga.ore_pianificate)} ore pianificate "
                       f"su {ore(riga.monte_ore)} di contratto (+{ore(riga.differenza)})."),
            dipendente_id=riga.dipendente_id,
            dettagli={"ore_pianificate": numero(riga.ore_pianificate), "monte_ore": numero(riga.monte_ore)},
        ))
    return problemi


def numero(valore: Decimal) -> int | float:
    """Un Decimal come numero JSON "pulito": 45.00 → 45, 37.50 → 37.5 (docs/03: `"ore_pianificate": 43`)."""
    return int(valore) if valore == valore.to_integral_value() else float(valore)
