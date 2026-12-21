# Registratore Azioni

Un sostituto di "Registratore azioni utente" (PSR) di Windows, che non esiste più nelle versioni recenti.
A ogni clic, trascinamento o azione da tastiera salva uno screenshot (con un riquadro colorato sul punto cliccato)
e alla fine crea una pagina HTML con tutti i passi, le descrizioni modificabili con un clic e un lettore per le immagini.

Nato per rivedere a casa le lezioni di Cisco Packet Tracer, funziona con qualsiasi programma. Solo Windows.

<p align="center"><img src="screenshot/home.jpeg" alt="Schermata iniziale" width="640"></p>

**Vai a:** [Scaricare](#scaricare-lexe) · [Uso](#uso) · [Cosa fa](#cosa-fa) · [Demo](#demo-interattiva) · [Novità](#novità-della-versione-33) · [Impostazioni](#impostazioni) · [Privacy](#privacy) · [Segnalazioni](#open-source-e-segnalazioni) · [Costruirlo da soli](#costruirlo-da-soli)

## Scaricare l'exe
1. Vai su **Releases** (colonna a destra del repository) e scarica `RegistratoreAzioni.exe` dell'ultima versione.
2. Avvialo. Se Windows mostra SmartScreen: *Ulteriori informazioni → Esegui comunque* (l'exe non è firmato).
3. **L'unico exe ufficiale è quello della pagina Releases di questo repository.** Copie scaricate da altri siti o condivise da altri non sono garantite. Nelle note di ogni release trovi l'impronta **SHA256** dell'exe: puoi confrontarla con PowerShell, `Get-FileHash RegistratoreAzioni.exe`.

## Uso
Apri l'exe, scrivi il nome del progetto e premi **Avvia registrazione**.
**F10** mette in pausa, **F9** finisce e salva. Il pulsante **Guida** (o **F1**, prima di avviare la registrazione) apre nel browser la guida completa.

## Cosa fa
- Uno screenshot per ogni clic, trascinamento o azione da tastiera (la rotellina del mouse è ignorata).
- Un colore per ogni tipo di azione: rosso clic sinistro, blu destro, verde centrale, viola doppio clic, arancione trascinamento, verde acqua tastiera.
- Tutto in una sola finestra, senza popup. Durante la registrazione resta solo una barretta piccola e trascinabile (pallino rosso fisso, pulsanti rotondi per pausa e fine), nascosta dagli screenshot. Con **Fine** la registrazione si ferma ma non si salva: puoi scegliere il nome e salvare, oppure **Riprendere** da dove eri.

<p align="center"><img src="screenshot/barra.png" alt="La barretta durante la registrazione, scura e chiara" width="560"></p>

- **Sezioni**: raggruppano le registrazioni (una materia, un progetto…) in cartelle vere, con nome e colore. Si gestiscono dalla barra laterale (Home · Sezioni · Impostazioni).

<p align="center"><img src="screenshot/sezioni.jpeg" alt="Sezioni" width="520"></p>

- **Demo interattiva** con finestre simulate, collegata a guida e Impostazioni (vedi sopra).
- **Cosa registrare**: nella schermata iniziale si sceglie tra tutto, solo alcuni programmi aperti o tutto tranne alcuni. Clic e tasti fatti negli altri programmi vengono ignorati (utile se trascini una finestra o ne apri un'altra senza accorgertene).
- **Ultimi passi**: il pulsante con le tre righette sulla barretta apre un elenco degli ultimi 5 passi registrati, aggiornato in tempo reale. Una **×** accanto a ogni passo della registrazione in corso lo elimina insieme al suo screenshot (utile per un clic sbagliato).
- Il testo digitato viene raggruppato: una riga di comando = un passo, non uno per lettera.
- Quattro qualità (Minima, Leggera, Normale, Nitida) per tenere leggere le immagini.
- **MozJPEG** (da Impostazioni → Compressione JPEG): file molto più piccoli a parità di leggibilità, con due cursori per qualità e dimensione. `cjpeg` riceve l'immagine e restituisce il JPEG senza file temporanei su disco. Se non c'è o fallisce, si salva con il metodo standard: la registrazione non si rompe mai.
- Una pagina `index.html` per ogni progetto: stesso aspetto dell'app, tema scuro/chiaro, lettore immagini.

<p align="center"><img src="screenshot/index.jpeg" alt="La pagina HTML di un progetto" width="520"></p>

- **Stampa e salva** (icona della stampante o Ctrl+P): anteprima impaginata, scelta dei passi da includere, formato A4/Letter, verticale/orizzontale, margini, passi per pagina, cosa mostrare (descrizioni, ora, screenshot, numero di pagina, sfondo bianco). Poi «Stampa / Salva PDF…» apre la finestra di stampa del browser: scegliendo «Salva come PDF» ottieni il PDF. Si può anche scaricare l'elenco dei passi in Markdown.
- **Cerca** (pagina HTML): il pulsante accanto a tema e stampa apre la ricerca su tutti i passi, con combinazioni di parole e filtri (azione, finestra, ora, solo modificati). Un clic su un risultato porta a quel passo; l'icona a destra copia il testo.
- **Modifica dalla pagina HTML**: clicchi sul titolo o su una descrizione, scrivi e premi **Salva copia**: nasce la cartella `nome_modificato` accanto all'originale, che non cambia. Il browser chiede una volta di scegliere la cartella che contiene il progetto (serve Edge o Chrome).
- **Versione nella pagina**: sotto il titolo si legge con quale versione del programma è stata fatta la registrazione (se un progetto è ripreso con un'altra versione, compaiono entrambe).
- **Salva copia più chiaro**: prima di aprire la scelta della cartella di Windows, un popup con due immagini spiega cosa scegliere. La cartella viene ricordata dal browser.
- **Elimina passo dalla pagina HTML**: il cestino sull'immagine di ogni passo toglie il passo; i numeri si ricalcolano e **Annulla** rimette tutto a posto. Nella copia `_modificato` non finiscono né il passo né il suo screenshot.
- **Esporta file unico**: da una sezione chiede dove salvare e crea un solo file HTML con le immagini incorporate del progetto scelto, da mandare come un solo allegato. Non sostituisce la cartella del progetto.
- **Gestione dei backup** (Impostazioni → Backup cancellati → Gestisci): elenco di tutto ciò che è stato annullato o salvato come copia di sicurezza, con data, passi e peso. Da lì si può **ripristinare** un backup tra i progetti, **aprirlo**, **eliminarlo** (con conferma) o aprire la cartella. La cartella `backup cancellati` ha un `indice.json` sempre allineato; i backup fatti con le versioni precedenti vengono aggiunti da soli, e quelli senza pagina (riprese annullate) ricevono il loro `index.html`.
- Non sovrascrive mai nulla: se un nome esiste già aggiunge `_2`, `_3`…
- Non lascia file in giro: i `.tmp` di una chiusura anomala e le vecchie cartelle `_MEI` dell'exe in Temp vengono tolti all'avvio successivo, i backup hanno un limite (si tolgono i più vecchi), i report vecchi sul Desktop spariscono dopo 14 giorni, una «Salva copia» fallita non lascia cartelle a metà.
- La barra del registratore viene nascosta dagli screenshot (Windows 10 2004 o successivi).
- Funziona solo su Windows.

## Demo interattiva
Una finta schermata di Windows: sul desktop ci sono le guide delle varie sezioni (come si usa, un solo programma, registrazione avanzata, barretta, pagina HTML, sezioni, riprendere, backup, impostazioni, finestra e menu, avanzate). Aprendone una, il programma si muove da solo in finestre simulate e ogni passo viene spiegato: si clicca sull'elemento che lampeggia, oppure si preme Avanti, senza registrare niente.
- Si apre da **Impostazioni → Demo interattiva → Apri**, dal pulsante ▶ in alto nella Guida e dai pulsanti «Guarda la demo» di ogni sezione della Guida.
- Alla **prima volta** che si apre il programma compare «Sembra la tua prima volta qui» con **Guarda la demo** o **Salta**. Non torna più.

<p align="center"><img src="screenshot/benvenuto.jpeg" alt="Benvenuto al primo avvio" width="560"></p>

## Novità della versione 3.3

- **Sensibilità regolabile nella registrazione avanzata**: sulla barretta c'è un nuovo tasto che apre uno slider (1–10). Si muove mentre registri e vale subito: più è alto, più «Schermata cambiata» salva. Due tasti: **Salva** (per questa registrazione) e **Definitivo** (anche per le prossime). Chiudendo il pannello senza scegliere torna il valore di prima.
- Demo e guida (italiano e inglese) aggiornate con il nuovo tasto.

<details>
<summary><b>Versione 3.2</b></summary>

### Versione 3.2

Solo correzioni:

- Correzioni generali all'animazione delle Impostazioni: la barra laterale resta ferma anche con lo sfondo e le icone mentre la pagina scorre.
- Tolta l'ombra che compariva durante lo scorrimento e poi spariva di colpo; più spazio nella pagina «Info» tra «Sei aggiornato» e il numero della versione.
- Demo (italiano e inglese): sistemata la logica della pausa nella parte della barretta.

</details>

<details>
<summary><b>Versione 3.1</b></summary>

### Versione 3.1

Solo correzioni:

- **Scorrimento delle Impostazioni**: tornando indietro (freccia rotonda o Esc) l'animazione non partiva e scriveva un errore nel log («Scorrimento non avviato»); ora la pagina esce verso destra come previsto.
- **Barra laterale ferma**: durante lo scorrimento a volte spariva e riappariva; ora resta al suo posto.
- **Pagina «Info»** (prima «Aggiornamento software»): il testo «Sei aggiornato» non si sovrappone più a «Versione…»; il nome è più semplice e dentro ci sono ancora le novità e i pulsanti per aggiornare.
- **Qualità delle immagini** scorre come le altre pagine delle Impostazioni (prima compariva con la vecchia animazione).
- **Demo**: corretta la barretta con gli «Ultimi passi» (le righe uscivano dal riquadro); quando l'elemento da cliccare è fuori schermo la demo scorre da sola fino a lì.

</details>

<details>
<summary><b>Versione 3.0</b></summary>

### Versione 3.0
- **Impostazioni a gruppi, come sul telefono**: un elenco con icone (Info, Registrazione, Qualità delle immagini, Aspetto e lingua, Cartelle e backup, Notifiche e avvisi, Demo). Ogni gruppo apre una pagina che scorre da destra; la freccia rotonda in alto a sinistra (o Esc) torna indietro con l'animazione inversa.
- **Pagina «Info» (aggiornamenti)**: riquadro colorato con la nuova versione, «Cosa cambia» rispetto alla tua (preso dalle note della release) e i pulsanti **Scarica ora**, **Più tardi** e «Salta questa versione». Il pallino rosso resta anche dopo un riavvio.
- **MozJPEG di partenza**: i nuovi utenti partono con MozJPEG (le impostazioni già salvate non cambiano).
- **Salvataggio nella pagina HTML**: quando premi «Salva copia» lo sfondo si scurisce e compare una finestra «Salvataggio in corso» con barra di avanzamento e, premendo «Mostra i dettagli», immagini copiate, elementi che mancano e file in corso.
- **Pagina HTML in inglese**: corretto un apice che bloccava lo script della pagina quando la lingua era English.

- **Correzioni dal log**: ora non possono più comparire gli errori `unknown option "-image"` (cambio schermata con il mouse sopra), `invalid command name …listbox` (barra trascinata mentre si cambia schermata) e `BitBlt` (lo schermo non leggibile per un momento: il programma aspetta e riprova, senza notifiche).
- **Demo aggiornata** (italiano e inglese): benvenuto, notifiche, lingua, avvisi, Segnala e «Sposta in…».

</details>

<details>
<summary><b>Versioni precedenti</b> (2.0 – 2.11)</summary>

### versione 2.11
- **Benvenuto nella finestra**: non è più a schermo intero. È una normale finestra (si sposta, si allarga, si chiude) e le animazioni restano al suo interno, anche allargandola.
- **Barra laterale chiusa**: l'icona di Sezioni/Notifiche non sparisce più quando si cambia schermata.
- **Segnala senza programma di posta** (per esempio Windows Server senza Outlook): il report viene creato sul Desktop, l'indirizzo viene copiato e un messaggio dice a chi mandarlo.
- **Senza internet**: il controllo degli aggiornamenti fallisce in silenzio (solo nel log, come informazione); non crea notifiche.

### versione 2.10
- **Avvia registrazione avanzata** (prima «VM»): se in Impostazioni accendi «Modalità avanzata», sotto **Avvia registrazione** compare un secondo tasto. Fa come la registrazione normale e in più guarda lo schermo: ogni volta che cambia e si ferma salva un passo **«Schermata cambiata»**, anche senza che tu tocchi niente. Serve con le macchine virtuali, che «prendono» mouse e tastiera e a Windows non fanno arrivare i clic. Rispetta «Cosa registrare»; se in primo piano c'è una VM, lo screenshot è della sua finestra. Per spegnere i passi «Schermata cambiata»: `"vm_osserva": false` in `config.json`.
- **Finestra sempre della stessa altezza** in tutte le schermate larghe: se il contenuto non ci sta si scorre con la rotellina. 
- **Barra laterale ripensata**: senza logo né nome; il tondo con le tre lineette in alto la chiude (restano le icone) e la riapre, e la scelta si ricorda. **Guida** e **Segnala** in basso hanno icona e grafica come le altre voci.
- **«Cosa registrare», «Backup» e «Compressione JPEG»** si aprono nella stessa finestra larga, con la barra laterale: la finestra non cambia più misura. Quando una schermata scorre (schermi bassi) scorrono anche i riquadri di sfondo, non solo il testo.
- **Finestra ridimensionabile e a tutto schermo**: puoi allargarla, allungarla o ingrandirla con il pulsante di Windows. Mai sotto la misura attuale; il contenuto resta centrato e non esce mai dai bordi. Il menu chiuso/aperto non cambia la misura della finestra.
- Menu: un pulsante a pillola in alto («✕ Chiudi» a destra, solo ☰ quando è chiuso). In una sezione vuota, «Sicuro? Elimina» non copre più «Modifica». «Sezione» nella Home occupa tutta la larghezza.
- **Animazioni** (senza più il lampo prima che parta): cambiando schermata il contenuto compare con una breve dissolvenza e un piccolo scorrimento verso l'alto (0,2 secondi). Per spegnerle: `"animazioni": false` in `config.json`.
- **Elenco delle registrazioni più ordinato**: a sinistra solo i nomi, a destra una scheda con anteprima, passi, data, qualità e peso della registrazione scelta.

### versione 2.4
- **Sezioni**: per raggruppare le registrazioni (una materia, un progetto…). Sono **cartelle vere** dentro la cartella dei progetti (`Registratore Azioni/Sezione/Progetto`), con nome e colore a scelta; i progetti già esistenti restano in «Senza sezione». Dalla nuova **barra laterale** (Home · Sezioni · Impostazioni) si creano, si rinominano, si colorano, si eliminano (solo se vuote) e si spostano le registrazioni con **Sposta in…**; **Importa…** copia dentro una sezione una registrazione che sta altrove. Nella schermata iniziale compare il campo **Sezione** (solo se ne esiste almeno una).
- **Finestra più larga** con barra laterale: Home, Sezioni e Impostazioni. Il contenuto resta sempre centrato, a qualsiasi dimensione (anche a schermo intero); passando da una schermata all'altra la pagina non «lampeggia» più (si disegna la nuova prima di togliere la vecchia).
- **Avviso di nuove versioni** (Impostazioni › «Avvisami delle nuove versioni», acceso di default): una volta al giorno il programma guarda le Releases di GitHub e, se ne trova una **stabile** più nuova, apre una finestrella con una breve animazione: **Scarica**, **Ricordamelo dopo**, **Salta questa versione**, **Disattiva gli avvisi**. Non scarica e non sostituisce niente da solo. «Controlla ora» in Impostazioni lo fa subito.
  - È «stabile» una release che **non** è in bozza, **non** è spuntata come *pre-release* e ha la parola **stabile** nel titolo o nella descrizione. Le prove non vengono segnalate a nessuno.
  - Come pubblicare: metti un tag `v3.0` (parte la build, che crea la release); quando l'exe ti convince, modifica la release su GitHub e scrivi «stabile» nella descrizione. Fino a quel momento nessuno riceve l'avviso.
  - Il nome del repository è in cima a `registratore.py` (`GITHUB_REPO`): controlla che sia quello giusto.
- **Notifiche** (nuova voce nella barra laterale, sopra Guida e Segnala, con un pallino rosso col numero): raccoglie le **nuove versioni** (restano qui anche dopo «Ricordamelo dopo») e i **possibili errori** (quelli che il programma scrive nei log: solo «Trovato un possibile errore» e il pulsante **Segnala**, senza dettagli tecnici; i dettagli restano nei log). La **✕** toglie la notifica dall'elenco (per una versione = salta quella versione); i **log non vengono mai toccati**. **Cancella tutte** svuota l'elenco, salvato in `notifiche.json` nella cartella di configurazione.
- **Impostazioni › avvisi**: «Avvisami delle nuove versioni», «Anche con una finestrella» (la finestrella compare subito, senza è solo in Notifiche) e «Avvisami dei possibili errori».
- **Lingua** (Italiano / English): si sceglie nel benvenuto (pillola con la bandierina, sotto ai pulsanti) e in **Impostazioni › Lingua**; cambia subito, senza riavviare. Di default segue la lingua di Windows. Traduce tutto il programma e la pagina HTML che crea (anche le frasi dei passi, come «Clic sinistro» → «Left click»). Anche **guida e demo** hanno la versione inglese (`guida_en.html`, `demo_en.html`): il programma apre quella nella lingua scelta. I dati (`passi.json`, log) restano sempre in italiano.
- **Primo avvio**: benvenuto **in una normale finestra** (si sposta e si allarga, mai a schermo intero): titolo grande a sinistra (con sfondo blu notte e curve luminose), pulsanti con icone a destra, con una dissolvenza in entrata e in uscita; propone **Inizia a registrare**, **Guarda la demo** o **Leggi la guida**.
- **Avvio più pulito**: la finestra compare solo quando la prima schermata è pronta (prima si poteva vedere per un attimo una barra scura a destra mentre si assestava).
- **Niente scorrimento per pochi pixel**: se il contenuto sfora la finestra di pochissimo (solo il margine in fondo) la barra di scorrimento non compare più.
- **La demo è stata aggiornata** alla versione attuale: barra laterale, sezioni con elenco e scheda, registrazione avanzata («Schermata cambiata»), Modalità avanzata e Reimposta finestra nelle Impostazioni, e due nuovi argomenti (Registrazione avanzata; Finestra e menu). Nella guida ci sono i pulsanti «Guarda la demo» per ognuno.
- **Il «?» porta al punto giusto della guida**: per esempio quello accanto a «Avvia registrazione avanzata» apre la guida già sul paragrafo «Registrazione avanzata» (e lo evidenzia un attimo), non più all'inizio della scheda; lo stesso vale per «Sezioni».
- **Finestra grande = spazio usato**: nelle schermate **Sezioni**, **elenco delle registrazioni** e **scelta sezione** il contenuto occupa tutta la larghezza e l'altezza della finestra. Più cartelle per riga, elenco più alto, scheda con anteprima più grande, pulsanti a tutta larghezza. Home e Impostazioni restano centrate.
- **Aprire/chiudere la barra laterale** non fa più lampeggiare la finestra: non si riapplicano misura e stile a Windows, e le schermate non passano mai dal bianco.
- **Impostazioni → Finestra → Reimposta**: riporta solo dimensione, posizione e menu laterale a come sono all'inizio, senza toccare le altre impostazioni.
- I **backup** ricordano la sezione e, ripristinati, tornano al loro posto. **Salva copia** nella pagina HTML trova il progetto anche dentro una sezione.
- **Macchine virtuali**: se la VM «cattura» il mouse (Windows tiene il cursore chiuso nella finestra) il riquadro del clic non viene disegnato nel punto sbagliato e il passo dice «dentro la macchina virtuale». Se la barretta compare negli screenshot nonostante «Nascondi barra», il programma lo nota e la copre.

### versione 2.3
- **Tasti «attaccati» sistemati**: alcuni programmi (macchine virtuali, Alt+Tab, Strumento di cattura) «inghiottivano» il rilascio di Alt, Win o Maiusc: da quel momento ogni lettera veniva registrata come scorciatoia («Alt+U», «Win+Maiusc+A»…). Ora il programma controlla quali tasti sono davvero premuti e il testo resta testo.
- **Cosa registrare, a scelta multipla**: **Tutto**, **Solo queste** (si spuntano uno o più programmi) oppure **Tutto tranne** (si spuntano quelli da non registrare, per esempio il programma degli appunti). Prima si poteva scegliere un solo programma.
- **Modalità avanzata** (Impostazioni, spenta di default): fa comparire nella schermata iniziale il tasto **Avvia registrazione avanzata**. Quando in primo piano c'è VMware, VirtualBox o Hyper-V, lo screenshot comprende tutta la finestra del programma (barra laterale, finestre di dialogo e menu compresi). Per tornare allo schermo intero: `"vm_ritaglia": false` in `config.json`.

### versione 2.2
- **Cerca** (prima «Trova testi»): ora cerca in tutti i passi, non solo nei testi digitati. Puoi scegliere se servono **tutte le parole**, **una qualsiasi** o una **frase esatta**; con `-parola` escludi una parola e con le virgolette cerchi una frase. Accenti ignorati, pulsante **Aa** per distinguere maiuscole e minuscole, parole trovate evidenziate. Scorciatoia **Ctrl+K**.
- **Filtri con le spunte** (sempre visibili a sinistra della lista, prima non comparivano sui monitor larghi): dove cercare, tipo di azione e finestra con il numero di passi, «Tutte/Nessuna» per gruppo, «Mostra solo» testi digitati o modificati, fascia oraria. Si azzerano con un clic.

### versione 2.1
- **Esporta file unico** ora si fa dal programma («Sezioni → una sezione → Esporta file unico»): si sceglie dove salvarlo con «Salva con nome» e dentro c'è solo il progetto selezionato. Il pulsante nella pagina HTML, che chiedeva la cartella con tutti i progetti, è stato tolto.
- Nuova guida, con lo stesso aspetto delle pagine di registrazione: schede, tema scuro/chiaro, ricerca e salti rapidi.
- Pagina di registrazione: i pulsanti sull'immagine (apri, elimina) restano davvero invisibili finché non passi il mouse, per evitare ombre residue sotto l'immagine in tema chiaro.

### versione 2.0
- **Elimina l'ultimo passo al volo** dal pannello «Ultimi passi».
- **Elimina un passo dalla pagina HTML**, anche nella copia `_modificato`.
- **Esporta file unico**: da una sezione chiede dove salvare e crea un solo file HTML con le immagini incorporate del progetto scelto (solo quello), da mandare come un solo allegato (WhatsApp, mail). Si sceglie solo dove salvare il file.
- MozJPEG senza file temporanei e scrittura atomica anche delle immagini del doppio clic.
- Corretti la pulizia delle barre di scorrimento tra una schermata e l'altra e la lunghezza del percorso in Impostazioni.
- Nuova guida, più semplice da consultare, con indice e ricerca.

</details>

## Impostazioni
Dentro il programma, **Impostazioni** è un elenco a gruppi (Info, Registrazione, Qualità delle immagini, Aspetto e lingua, Cartelle e backup, Notifiche e avvisi, Demo): ci trovi cartella dei progetti, tema, lingua, nascondere la barra dagli screenshot e **Testo digitato** (se lo spegni compare un avviso: restano solo pallini al posto delle lettere).
Il file `%APPDATA%\RegistratoreAzioni\config.json` contiene anche le qualità, i tasti (`tasto_pausa`, `tasto_fine`),
la pausa che chiude un passo di testo (`pausa_digitazione_sec`), `registra_testo_digitato`, `nascondi_barra`, il tema, la compressione (`jpeg_motore`, `moz_qualita`, `moz_scala`, `moz_444`) e le macchine virtuali (`modalita_vm`, `vm_ritaglia`, `vm_osserva`).

`tools/cjpeg.exe` è MozJPEG 4.1.1 compilato dal sorgente ufficiale ([mozilla/mozjpeg](https://github.com/mozilla/mozjpeg)).

## Privacy
Il programma registra tutto quello che fai e scrivi mentre è in funzione, password comprese: usa la pausa quando serve.
Tutti i dati restano sul tuo PC, nella cartella del progetto. Non viene inviato nulla.
Usalo solo sul tuo PC o con il consenso di chi lo usa: registrare altre persone senza che lo sappiano non è ok.

## Open source e segnalazioni
Il progetto è open source (licenza MIT) e mi fa piacere che circoli: più persone lo provano, più errori si trovano.
Se qualcosa non va o hai un'idea, apri una segnalazione nella scheda **Issues** del repository oppure scrivimi a **domenico.castaldod29@gmail.com**.

Dentro il programma c'è il pulsante **Segnala**: crea un file di report con i dati tecnici utili per
sistemare l'errore (versione, Windows, schermi, impostazioni ed errori registrati). Non contiene screenshot né il testo
digitato, e puoi leggerlo prima di inviarlo. Allegalo alla mail con due righe su cosa stavi facendo.

## Costruirlo da soli
<details>
<summary>Per chi vuole creare l'exe per conto proprio</summary>

Serve solo GitHub: il workflow `.github/workflows/build.yml` crea l'exe con PyInstaller a ogni push su `main`.
Per usare un'icona personalizzata basta aggiungere un `icon.png` quadrato (512×512 va benissimo, anche più grande) nella radice del repository.
La guida (pulsante Guida / F1) e la demo (Impostazioni) sono pagine incluse nell'exe, che prende l'icona da `icon.png`: tienile nel repository. Con ogni nuova versione ricordati di aggiornare il numero in `registratore.py` (`VERSION`) e in `guida.html` (titolo, intestazione, piè di pagina e oggetto della mail).
Ogni tag `v*` pubblica una release; le vecchie restano in Releases (si possono cancellare a mano da GitHub). La build si ferma se `tools/cjpeg.exe` non corrisponde all'impronta SHA256 attesa nel workflow.
Il file `marchio_registratore.txt` serve alla pulizia automatica delle cartelle temporanee: tienilo nel repository.
Gli angoli vengono arrotondati in automatico per l'exe, la finestra e la pagina HTML. I colori dell'interfaccia seguono l'icona (grigio-blu, blu→magenta, pallino rosso). Senza `icon.png` il programma usa un'icona di riserva.

In locale, con Python 3.12:

```
pip install -r requirements.txt pyinstaller
pyinstaller --onefile --windowed --name RegistratoreAzioni --collect-submodules pynput --add-data "marchio_registratore.txt;." --add-data "guida.html;." --add-data "demo.html;." --add-data "guida_en.html;." --add-data "demo_en.html;." --add-data "tools/cjpeg.exe;tools" registratore.py
```

</details>

## Autore
Creato da **Domenico Castaldo**, studente e appassionato di elettronica e informatica. Gli altri miei progetti: [dcastaldo.vercel.app](https://dcastaldo.vercel.app).

---

---

## English summary
Registratore Azioni is a free, open source (MIT) replacement for the Windows Problem Steps Recorder: it saves a screenshot for every click, drag or keyboard action and builds an editable HTML page with all the steps. Windows only. The interface is in Italian.

Download `RegistratoreAzioni.exe` from **Releases**. The exe is not code-signed, so Windows SmartScreen may warn you: *More info → Run anyway*. Everything stays on your PC and nothing is sent anywhere.

Created by Domenico Castaldo — [dcastaldo.vercel.app](https://dcastaldo.vercel.app). Bug reports: open an issue on GitHub.
