# 02 · Database

> Il file `schema.sql` deve corrispondere esattamente allo SQL di questo documento.
> I modelli SQLAlchemy in `app/modelli.py` rispecchiano le tabelle ma **non le creano**:
> le tabelle si creano con `psql -f schema.sql`.

## Diagramma

```mermaid
erDiagram
    utenti }o--o| dipendenti : "account di"
    dipendenti ||--o{ dipendenti_competenze : ""
    competenze ||--o{ dipendenti_competenze : ""
    dipendenti ||--o{ indisponibilita : "non può lavorare"
    competenze ||--o{ fabbisogno : "serve in"
    settimane ||--o{ turni : "contiene"
    competenze ||--o{ turni : "richiede"
    dipendenti |o--o{ turni : "assegnato a"
    utenti |o--o{ turni : "aggiornato da"

    utenti {
        int id PK
        text email UK
        text password_hash
        text ruolo_accesso "responsabile | dipendente"
        int dipendente_id FK,UK "null per il responsabile"
    }
    dipendenti {
        int id PK
        text matricola UK "es. D001"
        text nome
        text cognome
        numeric monte_ore "ore/settimana"
        bool attivo
    }
    competenze {
        int id PK
        text nome UK
    }
    dipendenti_competenze {
        int dipendente_id PK,FK
        int competenza_id PK,FK
    }
    indisponibilita {
        int id PK
        int dipendente_id FK
        smallint giorno_settimana "0=lun ... 6=dom"
        time inizio
        time fine
    }
    fabbisogno {
        int id PK
        int competenza_id FK
        smallint giorno_settimana
        time inizio
        time fine
        int minimo
    }
    settimane {
        int id PK
        date data_inizio UK "sempre un lunedì"
        text stato "bozza | pubblicata"
        timestamptz pubblicata_il
    }
    turni {
        int id PK
        int settimana_id FK
        int dipendente_id FK "null = da assegnare"
        int competenza_id FK
        timestamptz inizio
        timestamptz fine
        int aggiornato_da FK
        timestamptz aggiornato_il
    }
```

## Descrizione delle tabelle

| Tabella | A cosa serve | Note |
|---|---|---|
| `utenti` | Account per il login | Il responsabile non ha `dipendente_id`. Un dipendente ha al massimo un account (`UNIQUE`). |
| `dipendenti` | Anagrafica | Mai cancellare: si mette `attivo = false`. `matricola` è il codice "umano", `id` quello tecnico. |
| `competenze` | Cassa, cucina, sala… | Si elimina solo se non usata (le FK lo impediscono comunque). |
| `dipendenti_competenze` | Chi sa fare cosa | Relazione molti-a-molti, chiave primaria composta. |
| `indisponibilita` | Fasce ricorrenti in cui il dipendente **non** lavora | Non attraversano la mezzanotte: 22:00–02:00 si divide in due righe. |
| `fabbisogno` | Minimo di persone per competenza e fascia | Fasce della stessa competenza nello stesso giorno non devono sovrapporsi (controllo nell'API). |
| `settimane` | Stato di pubblicazione | `data_inizio` è il lunedì. |
| `turni` | I turni veri e propri | `inizio`/`fine` con fuso orario. `dipendente_id` null = turno da assegnare. |

## Perché questi tipi

- **`TIMESTAMPTZ` per i turni:** un turno è un momento preciso nel tempo, può superare la mezzanotte e
  cadere nella notte del cambio ora. PostgreSQL lo salva in UTC; l'app lo mostra in `Europe/Rome`.
- **`TIME` per indisponibilità e fabbisogno:** sono regole che si ripetono ogni settimana, non date precise.
- **`DATE` per la settimana:** basta il giorno.
- **`NUMERIC(5,2)` per il monte ore:** permette 37,5 ore senza errori di arrotondamento dei float.
- **`CHECK`** nel database: garantiscono l'integrità dei dati anche in caso di bug nell'API, che comunque valida prima e restituisce un errore descrittivo.

## schema.sql

```sql
-- Shift Planner · schema del database
-- Uso (vedi README):  psql -h localhost -U postgres -d shift_planner -f schema.sql
-- Per ripartire da zero le tabelle vengono prima eliminate.

DROP TABLE IF EXISTS turni, settimane, fabbisogno, indisponibilita,
    dipendenti_competenze, utenti, competenze, dipendenti CASCADE;

CREATE TABLE dipendenti (
    id          SERIAL PRIMARY KEY,
    matricola   TEXT NOT NULL UNIQUE,
    nome        TEXT NOT NULL,
    cognome     TEXT NOT NULL,
    monte_ore   NUMERIC(5,2) NOT NULL CHECK (monte_ore >= 0),
    attivo      BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE competenze (
    id    SERIAL PRIMARY KEY,
    nome  TEXT NOT NULL UNIQUE
);

CREATE TABLE utenti (
    id             SERIAL PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    ruolo_accesso  TEXT NOT NULL CHECK (ruolo_accesso IN ('responsabile', 'dipendente')),
    dipendente_id  INTEGER UNIQUE REFERENCES dipendenti(id),
    -- un dipendente deve avere dipendente_id, un responsabile no
    CHECK (
        (ruolo_accesso = 'dipendente'   AND dipendente_id IS NOT NULL) OR
        (ruolo_accesso = 'responsabile' AND dipendente_id IS NULL)
    )
);

CREATE TABLE dipendenti_competenze (
    dipendente_id  INTEGER NOT NULL REFERENCES dipendenti(id) ON DELETE CASCADE,
    competenza_id  INTEGER NOT NULL REFERENCES competenze(id),
    PRIMARY KEY (dipendente_id, competenza_id)
);

CREATE TABLE indisponibilita (
    id                SERIAL PRIMARY KEY,
    dipendente_id     INTEGER NOT NULL REFERENCES dipendenti(id) ON DELETE CASCADE,
    giorno_settimana  SMALLINT NOT NULL CHECK (giorno_settimana BETWEEN 0 AND 6),
    inizio            TIME NOT NULL,
    fine              TIME NOT NULL,
    CHECK (fine > inizio)
);

CREATE TABLE fabbisogno (
    id                SERIAL PRIMARY KEY,
    competenza_id     INTEGER NOT NULL REFERENCES competenze(id),
    giorno_settimana  SMALLINT NOT NULL CHECK (giorno_settimana BETWEEN 0 AND 6),
    inizio            TIME NOT NULL,
    fine              TIME NOT NULL,
    minimo            INTEGER NOT NULL CHECK (minimo >= 0),
    CHECK (fine > inizio)
);

CREATE TABLE settimane (
    id              SERIAL PRIMARY KEY,
    data_inizio     DATE NOT NULL UNIQUE CHECK (EXTRACT(ISODOW FROM data_inizio) = 1), -- lunedì
    stato           TEXT NOT NULL DEFAULT 'bozza' CHECK (stato IN ('bozza', 'pubblicata')),
    pubblicata_il   TIMESTAMPTZ
);

CREATE TABLE turni (
    id              SERIAL PRIMARY KEY,
    settimana_id    INTEGER NOT NULL REFERENCES settimane(id) ON DELETE CASCADE,
    dipendente_id   INTEGER REFERENCES dipendenti(id),
    competenza_id   INTEGER NOT NULL REFERENCES competenze(id),
    inizio          TIMESTAMPTZ NOT NULL,
    fine            TIMESTAMPTZ NOT NULL,
    aggiornato_da   INTEGER REFERENCES utenti(id),
    aggiornato_il   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (fine > inizio)
);

CREATE INDEX idx_turni_settimana  ON turni (settimana_id);
CREATE INDEX idx_turni_dipendente ON turni (dipendente_id, inizio);
```

## Estensione facoltativa: vincolo anti-sovrapposizione nel database

L'API controlla già le sovrapposizioni. Se due richieste arrivano **nello stesso istante** il controllo
dell'API potrebbe non bastare; questo vincolo lo garantisce a livello di database. Si aggiunge solo
quando tutto il resto funziona (richiede l'estensione `btree_gist`):

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE turni ADD CONSTRAINT turni_no_sovrapposizioni
    EXCLUDE USING gist (dipendente_id WITH =, tstzrange(inizio, fine, '[)') WITH &&)
    WHERE (dipendente_id IS NOT NULL);
```

## Dati di prova (seed)

`seed.py` (Python, perché le password vanno salvate come hash con pwdlib) inserisce:

- **Competenze:** Cassa, Cucina, Sala.
- **20 dipendenti** con matricole `D001`–`D020`, monte ore misti (40, 30, 24, 20), 1 dipendente inattivo,
  la maggior parte con 1–2 competenze.
- **Account:** `responsabile@demo.it` e `mario.rossi@demo.it` (dipendente D001), password `demo1234`
  (solo per la demo, scritta anche nel README).
- **Indisponibilità:** 5–6 fasce ricorrenti sparse.
- **Fabbisogno:** pranzo (12:00–15:00) e cena (19:00–23:00) per ogni giorno e competenza.
- **Una settimana di demo** (il lunedì della settimana corrente) con ~40 turni, che contenga
  **apposta** almeno: un'indisponibilità violata, un monte ore superato, un turno da assegnare,
  una fascia sotto fabbisogno — così la demo mostra subito gli avvisi.

Il seed si può rilanciare: prima svuota le tabelle (oppure si riesegue `schema.sql`).
