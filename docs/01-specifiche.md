# 01 · Specifiche funzionali — Shift Planner

## 1. Obiettivo

Applicazione web per **pianificare a mano** i turni settimanali di un piccolo punto vendita
(circa 20 dipendenti, es. negozio o fast food).
Il responsabile costruisce i turni; il sistema **non li genera**, ma **controlla** che siano corretti:
segnala conflitti, indisponibilità, ore oltre il contratto e fasce orarie scoperte.

## 2. Glossario (usare sempre questi termini)

| Termine | Significato |
|---|---|
| **Responsabile** | Utente che organizza i turni (il "manager"). Valore `ruolo_accesso = 'responsabile'`. |
| **Dipendente** | Persona che lavora nel punto vendita. Può avere un account con `ruolo_accesso = 'dipendente'`. |
| **Matricola** | Codice leggibile del dipendente (es. `D001`). Univoco. È quello che si mostra all'utente; l'`id` resta interno. |
| **Competenza** | Mansione che un dipendente sa svolgere: cassa, cucina, sala. |
| **Monte ore** | Ore settimanali previste dal contratto del dipendente (es. 40, 24). |
| **Indisponibilità** | Fascia ricorrente in cui un dipendente **non** può lavorare (es. ogni martedì 14:00–18:00). |
| **Fabbisogno** | Numero minimo di persone con una certa competenza in una fascia (es. lunedì 12:00–14:00, cucina, minimo 2). |
| **Settimana** | Da lunedì 00:00 a lunedì successivo 00:00 (escluso), ora italiana. Stato `bozza` o `pubblicata`. |
| **Turno** | Intervallo di lavoro con inizio, fine, competenza e (eventualmente) dipendente assegnato. |
| **Problema** | Risultato di un controllo: **bloccante** (impedisce il salvataggio) o **avviso** (si può salvare). |

## 3. Utenti e permessi

| Azione | Responsabile | Dipendente |
|---|---|---|
| Login, vedere il proprio profilo | ✅ | ✅ |
| Gestire dipendenti, competenze, indisponibilità, fabbisogno | ✅ | ❌ (403) |
| Creare/modificare/eliminare turni, creare e pubblicare settimane | ✅ | ❌ (403) |
| Vedere i **propri** turni delle settimane **pubblicate** | — | ✅ |
| Modificare le proprie indisponibilità | — | ⏳ estensione |

Nell'MVP gli account sono creati dal seed (nessuna registrazione pubblica). La creazione di account
da parte del responsabile è un'estensione.

## 4. Perimetro e priorità

| Priorità | Funzionalità |
|---|---|
| **MVP** | Login JWT con account di prova · anagrafica dipendenti (con matricola) · competenze · indisponibilità ricorrenti · fabbisogno · settimane · CRUD turni · timeline giornaliera con form · vista settimanale · controlli bloccanti e avvisi · ore residue · copertura · errori "parlanti" |
| **Priorità alta** (dopo l'MVP) | Pubblicazione della settimana · vista "I miei turni" del dipendente, usabile da telefono |
| **Estensioni facoltative** | Duplicazione settimana · riposo minimo 11 ore · indisponibilità su data specifica · modifica autonoma delle indisponibilità · simulazione senza salvataggio · drag & drop sulla timeline · creazione di un turno cliccando la timeline · validazione in tempo reale · vincolo di esclusione PostgreSQL |
| **Fuori perimetro** | Registrazione/attivazione account · ferie · scambi turno · notifiche · paghe · più sedi · team · generazione automatica · certificazione normativa · pause |

## 5. User story con criteri di accettazione

Formato: *Come … voglio … per …* — **Fatto quando:** elenco verificabile.
Il codice tra parentesi (es. `US-01`) si usa nella roadmap e nei commit.

### Accesso

**US-01 · Login** — Come utente voglio accedere con email e password per usare l'app.
Fatto quando:
- con credenziali corrette ricevo un token e vengo portato alla mia pagina iniziale (responsabile → pianificazione, dipendente → i miei turni);
- con credenziali errate vedo "Email o password non corretti" (senza dire quale dei due è sbagliato);
- senza token, ogni pagina protetta mi riporta al login;
- un dipendente che apre una pagina del responsabile vede "Non hai i permessi per questa pagina".

### Anagrafica (responsabile)

**US-02 · Elenco dipendenti** — Voglio vedere tutti i dipendenti per avere il quadro del personale.
Fatto quando: vedo matricola, nome, cognome, competenze, monte ore e stato; posso filtrare attivi/inattivi.

**US-03 · Creare/modificare un dipendente** — Voglio inserire e aggiornare i dati di un dipendente.
Fatto quando:
- posso salvare matricola, nome, cognome, monte ore (≥ 0) e competenze;
- una matricola già usata dà l'errore "La matricola D001 è già assegnata a Mario Rossi";
- posso disattivare un dipendente (non si cancella mai); un dipendente inattivo non compare tra quelli assegnabili.

**US-04 · Competenze** — Voglio gestire l'elenco delle competenze (cassa, cucina, sala…).
Fatto quando: posso crearle, rinominarle ed eliminarle; l'eliminazione di una competenza usata da dipendenti, turni o fabbisogno è rifiutata con un messaggio che dice dove è usata.

**US-05 · Indisponibilità** — Voglio registrare quando un dipendente non può lavorare.
Fatto quando: per un dipendente posso aggiungere/modificare/eliminare fasce ricorrenti (giorno della settimana, ora inizio, ora fine); una fascia con fine ≤ inizio è rifiutata; senza fasce il dipendente è considerato sempre disponibile.

**US-06 · Fabbisogno** — Voglio indicare quante persone servono per competenza e fascia.
Fatto quando: posso creare/modificare/eliminare righe (giorno, inizio, fine, competenza, minimo ≥ 0); due fasce sovrapposte della stessa competenza nello stesso giorno sono rifiutate.

### Pianificazione (responsabile)

**US-07 · Timeline del giorno** — Voglio pianificare un giorno alla volta su una linea del tempo.
Fatto quando:
- scelgo la settimana (frecce ← →) e il giorno (schede Lun … Dom); se la settimana non esiste posso crearla con un pulsante;
- vedo una riga per ogni dipendente attivo, con i suoi turni come barre posizionate su un asse orario (06:00 → 02:00 del giorno dopo), più una riga "Da assegnare";
- accanto al nome di ogni dipendente vedo le **ore residue della settimana** (monte ore − ore già pianificate), es. "Residuo 3 h"; se è negativo è evidenziato;
- posso filtrare le righe per competenza;
- cliccando una barra si apre il turno nel form; il pulsante "Nuovo turno" apre il form vuoto con il giorno già impostato.

**US-08 · Creare/modificare/eliminare un turno** — Voglio gestire i turni da un form.
Fatto quando:
- il form chiede giorno, ora inizio, ora fine, competenza e dipendente (facoltativo);
- quando scelgo il dipendente vedo le sue ore residue; se la durata del turno le supera il form lo segnala **prima** di salvare
  (es. "Mario Rossi ha 3 h residue, questo turno è di 4 h"). È solo un'informazione: l'avviso ufficiale arriva dal backend;
- se c'è un problema **bloccante** il turno non viene salvato e vedo il messaggio accanto al form;
- se ci sono solo **avvisi** il turno viene salvato e gli avvisi compaiono nel pannello;
- modificando un turno, il turno stesso non viene considerato in conflitto con sé.

**US-09 · Pannello avvisi** — Voglio vedere tutti i problemi della settimana in un unico posto.
Fatto quando: vedo l'elenco con icona/colore per gravità e un messaggio leggibile (nome dipendente, giorno, orario); cliccando un avviso relativo a un turno si apre la timeline di quel giorno con il turno selezionato.

**US-10 · Ore pianificate** — Voglio tenere sotto controllo le ore di ogni dipendente.
Fatto quando: nella timeline vedo il residuo (US-07); nella vista settimanale vedo ore pianificate / monte ore; chi supera il monte ore è evidenziato in entrambe.

**US-11 · Copertura** — Voglio sapere quali fasce sono sotto il fabbisogno.
Fatto quando: in fondo alla timeline del giorno, per ogni competenza con un fabbisogno, una riga mostra le fasce sotto il minimo (es. "Cucina 1/2" sopra 12:00–13:30); nella vista settimanale ogni giorno indica quante fasce sono scoperte.

**US-12 · Vista settimanale** — Quando ho finito i singoli giorni voglio vedere tutta la settimana per controllarla.
Fatto quando: una tabella mostra una riga per dipendente (+ "Da assegnare") e una colonna per giorno, con i turni scritti nelle celle ("09–14 Cassa") e colorati se hanno avvisi; l'ultima colonna mostra ore pianificate / monte ore; cliccando l'intestazione di un giorno torno alla sua timeline; cliccando un turno si apre il form.

### Priorità alta

**US-13 · Pubblicare la settimana** — Voglio rendere visibili i turni ai dipendenti.
Fatto quando: il pulsante "Pubblica" è disabilitato se esistono problemi bloccanti; se ci sono avvisi mi viene chiesta conferma ("Ci sono 3 avvisi. Pubblicare comunque?"); dopo la pubblicazione la settimana mostra "Pubblicata il …".
Una settimana pubblicata resta modificabile: le modifiche sono visibili subito ai dipendenti.

**US-14 · I miei turni** — Come dipendente voglio vedere i miei turni.
Fatto quando: vedo solo i miei turni delle settimane pubblicate, raggruppati per giorno; un turno modificato dopo la pubblicazione mostra l'etichetta "Modificato il …"; la pagina è leggibile su telefono.

## 6. Esperienza utente (schermate)

> Dettagli dell'interfaccia (timeline, vista settimanale, componenti): repository frontend,
> [`docs/01-interfaccia.md`](https://github.com/andrea-bertaglia/shift-planner-frontend/blob/main/docs/01-interfaccia.md).

| Pagina | Chi | Contenuto |
|---|---|---|
| `/login` | tutti | Form email + password |
| `/pianificazione` | responsabile | Selettore settimana, schede Lun … Dom + "Settimana"; nella scheda di un giorno la timeline con ore residue e righe di copertura; nella scheda "Settimana" la tabella d'insieme; form turno in un pannello laterale; pannello avvisi; pulsante pubblica |
| `/dipendenti` | responsabile | Tabella dipendenti + pulsante "Nuovo" |
| `/dipendenti/[id]` | responsabile | Dati anagrafici, competenze, indisponibilità del dipendente |
| `/competenze` | responsabile | Elenco competenze modificabile |
| `/fabbisogno` | responsabile | Tabella fabbisogno per giorno |
| `/miei-turni` | dipendente | Elenco turni pubblicati per giorno |

## 7. Demo finale (scaletta)

1. Login come responsabile (`responsabile@demo.it`).
2. Aprire la settimana di demo (già popolata dal seed) sulla timeline del lunedì.
3. Creare un turno valido → salvato, residuo ore aggiornato.
4. Creare un turno sovrapposto → errore bloccante "parlante".
5. Assegnare un turno in una fascia di indisponibilità → salvato con avviso.
6. Mostrare una fascia sotto fabbisogno nella riga di copertura.
7. Passare alla vista settimanale.
8. Pubblicare (conferma avvisi) → login come dipendente → "I miei turni".
