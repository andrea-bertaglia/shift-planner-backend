# 09 · Registro delle decisioni

> Formato: decisione · motivazione · alternativa scartata.
> Quando una decisione cambia, si aggiorna questo file e i documenti collegati.

<a id="d02"></a>
**D02 · Database creato con `schema.sql`, niente Alembic**
Lo SQL è esplicito e leggibile in un unico file. Lo schema non cambierà spesso; per cambiarlo si modifica `schema.sql`
e si ricrea il DB (poi si rilancia il seed). Scartato: Alembic (strumento in più, poco utile con uno schema stabile), `create_all` di SQLAlchemy
(nasconde lo SQL e non gestisce bene i `CHECK`).

<a id="d03"></a>
**D03 · "Ruoli" rinominati "competenze"**
Evita la confusione con `ruolo_accesso` (responsabile/dipendente). Scartato: tenere "ruoli".

<a id="d04"></a>
**D04 · Matricola come campo univoco, non come chiave primaria** *(suggerimento senior)*
`id` intero resta la chiave tecnica (FK, URL); `matricola` (es. `D001`) è il codice che vede l'utente.
Se una matricola cambia, nessuna FK si rompe. Scartato: matricola come PK.

<a id="d05"></a>
**D05 · Nessun raggruppamento per team**
Un solo punto vendita con ~20 persone: le competenze raggruppano già. Scartato: tabella `team`.

<a id="d06"></a>
**D06 · Indisponibilità ricorrenti invece di "disponibilità con tipo"**
Regola semplice: senza righe il
dipendente è sempre disponibile; ogni riga è una fascia in cui **non** lo è. Solo il responsabile le gestisce
nell'MVP. Scartato: fasce "disponibile" + "indisponibile" (regole di precedenza complicate).

<a id="d07"></a>
**D07 · Orari: TIMESTAMPTZ nel DB, ora italiana "senza fuso" nelle richieste**
Il frontend manda `"2026-12-07T09:00"`, il backend la interpreta come `Europe/Rome` e risponde con il fuso.
Così il frontend non deve calcolare offset né cambi d'ora. Scartato: frontend che invia UTC.

<a id="d08"></a>
**D08 · Errori: formato unico, 409 per le regole di business** *(suggerimento senior)*
Vedi 05-errori.md. Scartato: 422 per i vincoli bloccanti (si confonde con gli errori di Pydantic).

<a id="d09"></a>
**D09 · Settimana pubblicata modificabile**
Le modifiche sono visibili subito ai dipendenti; i turni modificati dopo la pubblicazione mostrano
"Modificato il …" (`turni.aggiornato_il > settimane.pubblicata_il`). Scartato: ritorno in bozza, blocco.

<a id="d10"></a>
**D10 · Durata massima turno 8 ore (bloccante)**
Valore in una costante (`DURATA_MASSIMA_ORE = 8`). Senza gestione delle pause, una giornata spezzata
(es. 10–14 e 18–22) si inserisce come due turni.

<a id="d11"></a>
**D11 · Nessuna gestione delle pause**
Le ore sono la durata reale del turno. Fuori perimetro.

<a id="d14"></a>
**D14 · Login: `POST /login`, `GET /me`, pwdlib, HTTPBearer**
Risposta del login `{access_token, token_type}` (formato standard OAuth2) più i dati dell'utente.
L'unica differenza: si accede con `email` invece di `username`.

<a id="d15"></a>
**D15 · Account solo dal seed nell'MVP**
Niente registrazione né attivazione. Creazione account dal responsabile = estensione E8.

<a id="d16"></a>
**D16 · Due repository: `shift-planner-backend` e `shift-planner-frontend`**
Ognuna ha la propria documentazione e rimanda all'altra. Il contratto delle API (`docs/03-api.md`) sta nel backend,
che lo implementa; il frontend lo consuma. Una modifica che tocca entrambi richiede due pull request, una per repository.

<a id="d17"></a>
**D17 · Default di `config.py` uguali a `.env.example`**
Ogni campo di `Impostazioni` ha come default il valore di `.env.example`: l'app e `pytest` partono in locale anche
senza `.env`. Il default di `JWT_SECRET` è un segreto finto ma lungo almeno 32 caratteri (requisito di pyjwt per HS256),
così l'app e i test partono senza avvisi. In produzione il `.env` va sempre compilato e `JWT_SECRET` va sostituito
con uno generato (`secrets.token_hex(32)`): il default è pubblico, quindi non è sicuro.
Scartato: campi obbligatori senza default (l'app non parte finché non si crea il `.env`).

<a id="d18"></a>
**D18 · Versioni fissate con `==` in `requirements.txt`**
Solo le librerie dirette (oggi 8), con la versione installata: chiunque ricrei il `.venv` ottiene le stesse versioni
e il progetto non si rompe per un aggiornamento. Per aggiornare una libreria si cambia la versione a mano e si rilancia `pytest`.
Scartato: versioni libere (installazioni diverse nel tempo), `pip freeze` completo (lista lunga e poco leggibile).

<a id="d19"></a>
**D19 · Risposte 500 senza header CORS (limite noto)**
Starlette esegue il gestore delle `Exception` generiche (500 `ERRORE_INTERNO`) fuori dal `CORSMiddleware`: le risposte 500
non hanno l'header CORS e nel browser il frontend vede un errore di rete invece del messaggio. Per 401/403/404/405/409/422
il CORS funziona. Lo accettiamo: su errore di rete il frontend mostra un messaggio generico.
Scartato: middleware `@app.middleware("http")` con try/except registrato dentro il CORS (più codice e più difficile da
spiegare per un caso che è comunque un bug).

Le decisioni sul frontend (Next.js, timeline, token) sono nella repository frontend, [`docs/05-decisioni.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/05-decisioni.md).
