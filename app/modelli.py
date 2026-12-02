"""Modelli SQLAlchemy: una classe per ogni tabella di schema.sql.

Le classi DESCRIVONO le tabelle, non le creano: le tabelle si creano con `psql -f schema.sql`.
Se si cambia schema.sql, va aggiornata anche la classe corrispondente.

`Mapped[tipo]` dice a SQLAlchemy (e all'editor) il tipo Python della colonna.
`Mapped[int | None]` significa che la colonna può essere NULL.
"""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import Column, ForeignKey, Numeric, SmallInteger, Table, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import DateTime


class Base(DeclarativeBase):
    """Classe madre di tutti i modelli."""


# Tabella ponte molti-a-molti "chi sa fare cosa": non ha colonne proprie, quindi niente classe.
dipendenti_competenze = Table(
    "dipendenti_competenze",
    Base.metadata,
    Column("dipendente_id", ForeignKey("dipendenti.id", ondelete="CASCADE"), primary_key=True),
    Column("competenza_id", ForeignKey("competenze.id"), primary_key=True),
)


class Dipendente(Base):
    __tablename__ = "dipendenti"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricola: Mapped[str] = mapped_column(unique=True)
    nome: Mapped[str]
    cognome: Mapped[str]
    # Numeric(5, 2) -> Decimal: 37.5 ore senza errori di arrotondamento dei float
    monte_ore: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    attivo: Mapped[bool] = mapped_column(default=True, server_default="true")

    # Lista delle competenze del dipendente, letta passando dalla tabella ponte, in ordine alfabetico
    competenze: Mapped[list["Competenza"]] = relationship(
        secondary=dipendenti_competenze, order_by="Competenza.nome"
    )
    indisponibilita: Mapped[list["Indisponibilita"]] = relationship(back_populates="dipendente")


class Competenza(Base):
    __tablename__ = "competenze"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(unique=True)


class Utente(Base):
    __tablename__ = "utenti"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    ruolo_accesso: Mapped[str]  # "responsabile" oppure "dipendente"
    # None per il responsabile; un dipendente ha al massimo un account (unique)
    dipendente_id: Mapped[int | None] = mapped_column(ForeignKey("dipendenti.id"), unique=True)

    dipendente: Mapped["Dipendente | None"] = relationship()


class Indisponibilita(Base):
    __tablename__ = "indisponibilita"

    id: Mapped[int] = mapped_column(primary_key=True)
    dipendente_id: Mapped[int] = mapped_column(ForeignKey("dipendenti.id", ondelete="CASCADE"))
    giorno_settimana: Mapped[int] = mapped_column(SmallInteger)  # 0 = lunedì ... 6 = domenica
    inizio: Mapped[time]
    fine: Mapped[time]

    dipendente: Mapped["Dipendente"] = relationship(back_populates="indisponibilita")


class Fabbisogno(Base):
    __tablename__ = "fabbisogno"

    id: Mapped[int] = mapped_column(primary_key=True)
    competenza_id: Mapped[int] = mapped_column(ForeignKey("competenze.id"))
    giorno_settimana: Mapped[int] = mapped_column(SmallInteger)  # 0 = lunedì ... 6 = domenica
    inizio: Mapped[time]
    fine: Mapped[time]
    minimo: Mapped[int]

    competenza: Mapped["Competenza"] = relationship()


class Settimana(Base):
    __tablename__ = "settimane"

    id: Mapped[int] = mapped_column(primary_key=True)
    data_inizio: Mapped[date] = mapped_column(unique=True)  # sempre un lunedì
    stato: Mapped[str] = mapped_column(default="bozza", server_default="bozza")  # "bozza" | "pubblicata"
    pubblicata_il: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    turni: Mapped[list["Turno"]] = relationship(back_populates="settimana")


class Turno(Base):
    __tablename__ = "turni"

    id: Mapped[int] = mapped_column(primary_key=True)
    settimana_id: Mapped[int] = mapped_column(ForeignKey("settimane.id", ondelete="CASCADE"))
    # None = turno da assegnare
    dipendente_id: Mapped[int | None] = mapped_column(ForeignKey("dipendenti.id"))
    competenza_id: Mapped[int] = mapped_column(ForeignKey("competenze.id"))
    # DateTime(timezone=True) = TIMESTAMPTZ: i datetime letti hanno sempre il fuso orario
    inizio: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fine: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    aggiornato_da: Mapped[int | None] = mapped_column(ForeignKey("utenti.id"))
    aggiornato_il: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    settimana: Mapped["Settimana"] = relationship(back_populates="turni")
    dipendente: Mapped["Dipendente | None"] = relationship()
    competenza: Mapped["Competenza"] = relationship()
