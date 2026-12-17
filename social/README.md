# FG Social · guida pratica

**Per collegare le pagine con una sola chiave, segui [Attivazione di Instagram e LinkedIn](ATTIVAZIONE.md).** La rassegna mattutina e serale funziona senza API OpenAI. Questa guida riguarda il flusso separato degli approfondimenti su una singola notizia.

FG Social crea tre immagini JPEG da 1080 × 1350 per Instagram, un documento PDF per LinkedIn, due didascalie in inglese e i testi alternativi. La configurazione iniziale non invia post e non usa servizi a pagamento. Si può provare anche senza un profilo social.

Il repository è pubblico. Considera pubblici i materiali, i campi del modulo, i registri delle esecuzioni e le anteprime scaricabili. Inserisci solo contenuti destinati alla diffusione. Le chiavi vanno esclusivamente in **Secrets**.

## 1. Prova il modello senza spese

1. Apri [FG Social su GitHub Actions](https://github.com/filippogiannettibusiness-lab/fg-news/actions/workflows/social.yml) con un account che ha accesso in scrittura.
2. Scegli **Run workflow**, seleziona il ramo `main` e l'opzione `example`. Lascia vuoti gli altri campi e premi **Run workflow**.
3. Apri la nuova esecuzione. Quando il lavoro `compose` ha la spunta verde, scorri fino ad **Artifacts** e scarica **FG-News-Social** entro sette giorni. Il passaggio `share` deve risultare saltato.
4. Estrai lo ZIP e apri la cartella con il codice della notizia. Troverai il PDF, i tre JPG in ordine numerico, le didascalie e `brief.json`, il testo modificabile. Per pubblicare manualmente seleziona i tre JPG in ordine su Instagram. Per LinkedIn crea un post di tipo documento e carica il PDF. Usa la didascalia del canale corrispondente.

La copertina usa la bandiera UE per Europe e il globo per gli altri temi. La seconda slide mostra un dato o una parola chiave. Quando il testo conferma un rapporto numerico, inserisci numeratore e totale nei campi `big` e `of`. In assenza di un rapporto lascia `of` uguale a `""`. La terza slide risponde a una domanda. [Il comunicato originale sul Montenegro](https://www.consilium.europa.eu/en/press/press-releases/2026/12/15/enlargement-eu-and-montenegro-provisionally-close-accession-negotiations-on-financial-services-and-transport-policy/) spiega perché i capitoli sono chiusi solo in via provvisoria.

## 2. Usa una vera notizia senza pagare API

1. Apri [FG News](https://filippogiannettibusiness-lab.github.io/fg-news/) e copia l'indirizzo del titolo di una notizia del flusso automatico, per esempio da Global. Usa l'indirizzo originale dell'ente, senza aggiungere parametri.
2. Avvia `latest` e incolla quel link nel campo **article**. Se lo lasci vuoto verrà selezionata la notizia più recente.
3. Con `FG_AI` disattivata ricevi `sources.json` e `prompt.txt`. Apri il link e controlla la fonte. Puoi usare ChatGPT manualmente con questi due file e il testo della fonte per ottenere un oggetto JSON completo come [l'esempio](example.json). Controlla nomi, date, numeri e significato. Mantieni i valori di `source`, `desk`, `at` e `url` che trovi in `sources.json`.
4. Avvia `custom` e incolla il JSON completo nel campo **brief**, dalle parentesi graffe iniziali a quelle finali, senza recinzioni Markdown. Scarica le slide. Se un testo è troppo lungo, accorcialo e riprova. Usa solo dati pubblici.
5. Con `FG_SOCIAL_MODE=draft` le nuove uscite vengono elencate dopo ogni aggiornamento che modifica l'edizione. Le prove manuali si trovano in FG Social. Le esecuzioni collegate al sito si trovano in [Refresh FG News](https://github.com/filippogiannettibusiness-lab/fg-news/actions/workflows/refresh.yml).

## 3. Attiva le bozze automatiche con API opzionali

In **Settings → Secrets and variables → Actions** ci sono due schede. In [Secrets](https://github.com/filippogiannettibusiness-lab/fg-news/settings/secrets/actions) usa **New repository secret**. In [Variables](https://github.com/filippogiannettibusiness-lab/fg-news/settings/variables/actions) usa **New repository variable**. Copia i nomi esattamente, senza virgolette.

1. Per l'elaborazione automatica dei testi controlla la [fatturazione API](https://platform.openai.com/settings/organization/billing/overview) e i [prezzi](https://developers.openai.com/api/docs/pricing). Le API e la ricerca web possono generare costi separati dal piano ChatGPT. Imposta avvisi e controlla l'uso.
2. Crea una [chiave API di progetto](https://platform.openai.com/api-keys) e salvala come secret `OPENAI_API_KEY`.
3. Crea le variabili `FG_SOCIAL_MODE` con valore `draft`, `FG_LIMIT` con valore `1` e infine `FG_AI` con valore `yes`. Il valore predefinito del modello è `gpt-5-mini`. Puoi scegliere un altro modello compatibile con ricerca web e output strutturati tramite `FG_MODEL`.
4. Esegui `latest` per provare una sola notizia. L'API cerca sul dominio della fonte. Il codice controlla che l'URL compaia nelle fonti consultate e che il testo sia impaginabile. Non verifica la verità di ogni affermazione. Rileggi il risultato prima di consegnarlo.
5. Dopo ciascun aggiornamento pubblicato vengono confrontate le ultime due edizioni. Si elaborano solo gli URL aggiunti, dai più recenti. Il limite predefinito è 3 per aggiornamento, configurabile da 0 a 100. È un limite di notizie, non di spesa giornaliera. Una notizia può richiedere più ricerche. Se vuoi tentare tutte le nuove notizie scegli 100 soltanto dopo aver valutato costi, volume e tempi di esecuzione. Restano applicabili i limiti delle piattaforme e il tempo massimo di 30 minuti per ciascuna fase.
6. Gli URL oltre il limite o senza un testo utilizzabile finiscono in `review.json`. Per recuperarli usa `latest` o prepara il testo con `custom`. Non vengono rimessi automaticamente in coda. Se cambia solo il cambio BCE non si generano nuovi caroselli.

## 4. Collega i canali, uno alla volta

### Instagram

1. Passa a un profilo professionale Creator o Business per FG News.
2. Apri [Meta for Developers](https://developers.facebook.com/apps/), crea un'app Business quando richiesto e aggiungi Instagram. Usa **API setup with Instagram login**. Seleziona l'account di FG News, completa il collegamento e accetta l'eventuale invito come tester.
3. Abilita `instagram_business_basic` e `instagram_business_content_publish`. Nella configurazione Instagram scegli **Generate token** accanto all'account. Il livello di accesso e l'eventuale revisione dipendono dai ruoli e dall'app.
4. Salva il token in `IG_ACCESS_TOKEN` tra i secrets. Salva l'ID numerico dell'account professionale in `IG_USER_ID` tra le variabili. Se serve puoi leggerlo con lo strumento locale descritto sotto.
5. Imposta la variabile `FG_CHANNELS` su `instagram`. Per la consegna Meta deve poter scaricare i JPEG. Il primo invio crea il ramo pubblico `fg-social-media` con file e registro degli invii. Le immagini restano nella cronologia Git. Questo è indipendente dalla home del giornale.

### LinkedIn

1. Apri [LinkedIn Developers](https://www.linkedin.com/developers/apps) e crea un'app. Associa la pagina richiesta e completa la verifica dell'amministratore.
2. Per il tuo profilo scegli i prodotti **Share on LinkedIn** e **Sign In with LinkedIn using OpenID Connect**. Seleziona gli ambiti `w_member_social`, `openid` e `profile`. Per una pagina aziendale richiedi l'accesso a **Community Management API** e il permesso `w_organization_social`. Serve un ruolo idoneo sulla pagina. L'accesso a documenti e post dipende dall'approvazione dell'app.
3. Apri il [generatore di token](https://www.linkedin.com/developers/tools/oauth/token-generator), scegli l'app, i permessi e autorizza. Salva il token come secret `LI_ACCESS_TOKEN`.
4. Imposta `LI_AUTHOR` tra le variabili. Per una pagina usa `urn:li:organization:123456` sostituendo il numero con il vero ID organizzazione. Per il profilo usa `urn:li:person:IDENTIFICATIVO` con il valore dell'utente per quella app. Il nome visibile nel link del profilo non è l'ID.
5. Imposta `FG_CHANNELS` su `linkedin`. Dopo aver verificato separatamente i due account, imposta `both` per usare entrambi. La versione LinkedIn attuale nello script è `202609`, modificabile con `LI_VERSION` nel formato AAAAMM.

### Recupera l'ID sul tuo computer Linux

Scarica [accounts.py](accounts.py) con **Download raw file** nella cartella Scaricati. Apri un terminale in quella cartella ed esegui il comando seguente.

```bash
python3 accounts.py
```

Scrivi `ig` o `li`, premi Invio e incolla il token quando richiesto. Il testo rimane nascosto. Lo script contatta soltanto il servizio selezionato e mostra il valore da usare. Per una pagina LinkedIn serve invece l'ID della pagina. Non incollare token nel modulo di GitHub Actions, in un commit o in chat.

## 5. Pubblica soltanto quando hai deciso

| Valore di FG_SOCIAL_MODE | Effetto |
| --- | --- |
| Assente oppure `off` | Nessuna elaborazione dopo la pubblicazione RSS. Le prove manuali restano disponibili. |
| `draft` | Prepara il materiale, senza invii social. |
| `review` | Prepara il materiale e consente l'invio manuale di un singolo JSON tramite `publish`. |
| `live` | Invia automaticamente ogni nuovo carosello generato ai canali scelti. Abilita anche `publish`. |

1. Parti con `review`. Apri il PDF e verifica le immagini, i dati e i due testi. Se vuoi pubblicare davvero, avvia FG Social, scegli `publish`, incolla il contenuto del `brief.json` approvato in **brief** e premi **Run workflow**. Questo invia un post pubblico. Le opzioni `example`, `latest` e `custom` non inviano post.
2. Controlla il profilo e il lavoro `share`. Prima di scegliere `live`, prova entrambi i canali. Per l'intero processo automatico servono anche `FG_AI=yes`, una chiave API funzionante, credenziali social valide e `FG_CHANNELS` configurato.
3. Per sospendere le nuove pubblicazioni seleziona `draft`. Per sospendere anche l'elaborazione dopo il feed usa `off`. Imposta `FG_AI=no` per impedire nuove richieste al modello. Annulla separatamente eventuali esecuzioni già partite.
4. Se un invio è incerto, controlla il profilo prima di riprovare. Il registro `ledger.json` sul ramo `fg-social-media` protegge dai duplicati per URL e canale. Una voce `reserved` può indicare un errore o un invio riuscito senza conferma. Solo dopo aver escluso la pubblicazione, rimuovi quella singola voce dal registro e rilancia `publish` con lo stesso JSON.
5. Controlla le scadenze dei token. Quello generato dal pannello Instagram dura normalmente 60 giorni. Per LinkedIn consulta il tempo residuo nello strumento del portale. Sostituisci i secrets prima della scadenza. Il flusso non rinnova i token.

## Riferimenti

- [GitHub Actions e secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [Instagram Login](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/get-started/) e [pubblicazione](https://developers.facebook.com/docs/instagram-platform/content-publishing/)
- [LinkedIn accessi](https://learn.microsoft.com/en-us/linkedin/shared/authentication/getting-access), [documenti](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/documents-api) e [post](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api)
- [Ricerca sul web tramite API](https://developers.openai.com/api/docs/guides/tools-web-search/)
