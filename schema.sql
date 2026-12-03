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
