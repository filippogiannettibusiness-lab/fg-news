# FG News su Instagram e LinkedIn

Il flusso [FG News · Instagram & LinkedIn](https://github.com/filippogiannettibusiness-lab/fg-news/actions/workflows/briefing.yml) prepara una rassegna in inglese. Con Buffer ogni uscita include da una a tre notizie. A ogni notizia corrispondono una foto verticale su Instagram e una pagina del PDF su LinkedIn. Le fonti sono indicate sulle slide e collegate nel PDF e nel testo LinkedIn. Usa l'edizione pubblicata dal giornale. Non richiede chiavi OpenAI né un computer acceso.

## Attivazione con una chiave

1. Crea un account Instagram professionale (Business o Creator) e una pagina aziendale LinkedIn di cui sei super amministratore. Imposta **FG News** come nome visibile su entrambe.
2. In [Buffer](https://publish.buffer.com/) collega i due canali alla stessa organizzazione. Scegli la pagina LinkedIn e autorizza la pubblicazione automatica su Instagram. Verifica che entrambi siano attivi. Il sistema riconosce un nome visibile o un handle come FG News, @fg.news, fg_news o fgnews.it. Se l'handle è diverso può bastare il nome visibile.
3. In [Buffer → Settings → API](https://publish.buffer.com/settings/api) crea una chiave personale con `account:read`, `assets:write`, `posts:write` e `posts:read`. Copiala.
4. In [GitHub → New repository secret](https://github.com/filippogiannettibusiness-lab/fg-news/settings/secrets/actions/new) inserisci **FG_BUFFER_LIVE_KEY** nel campo **Name** e la chiave nel campo **Secret**. Premi **Add secret**. Da quel momento la prossima esecuzione utile può inviare post pubblici su entrambi i canali.

**Non incollare la chiave in chat, nel codice, nelle variabili o nel modulo Run workflow.** Il repository e i log sono pubblici. I permessi della chiave Buffer possono estendersi ad altre organizzazioni. Usa solo i permessi indicati.

## Prove e pausa

Da [Actions](https://github.com/filippogiannettibusiness-lab/fg-news/actions/workflows/briefing.yml), scegli **Run workflow** sul ramo `main`.

| Azione | Effetto |
| --- | --- |
| `preview` | Crea i file senza chiavi e senza invio. Scarica **FG-News-Instagram-LinkedIn** da **Artifacts** entro sette giorni. Mostra una selezione di esempio senza consultare il registro. |
| `check` | Legge i canali e ne controlla tipo, stato e autorizzazioni disponibili. Non carica né pubblica file. Solo un invio effettivo verifica i permessi di scrittura. |
| `publish` | Può pubblicare subito. Rispetta gli stessi limiti e interruttori della programmazione. |

Per provare la connessione prima di abilitare l'invio, imposta prima `FG_SOCIAL_MODE` su `draft` in [Variables](https://github.com/filippogiannettibusiness-lab/fg-news/settings/variables/actions). Dopo `check` rimuovi quella variabile per partire. Per fermare gli invii automatici e l'elaborazione del flusso precedente usa `off`. Rimuovere il secret disattiva l'integrazione Buffer. Annulla separatamente eventuali esecuzioni o post già in coda.

## Come viene scelta l'edizione

- La pianificazione è alle 07:17 e 17:17 UTC, in Italia alle 08:17 e 18:17 in inverno, 09:17 e 19:17 in estate. GitHub può avviare i lavori in ritardo. Su un repository pubblico inattivo controlla che GitHub Actions mantenga attiva la pianificazione.
- Ciascun canale può ricevere al massimo due rassegne al giorno, una prima delle 16 e una dalle 16 in poi, ora italiana. Un recupero a pranzo usa la fascia del mattino. Buffer usa fino a tre titoli delle ultime 24 ore, con priorità alla varietà delle sezioni. Scarta URL già usati, testi non idonei e date future. Se non resta alcun titolo, salta l’invio e segnala un avviso. Il metodo diretto facoltativo richiede ancora tre titoli.
- I testi derivano dai titoli attribuiti e dai sommari disponibili in `fg-news-data/edition.json`. Quando manca il sommario, resta il titolo attribuito. La selezione è automatica e non verifica i fatti in modo indipendente.
- Per inviare su un solo canale imposta `FG_CHANNELS` su `instagram` o `linkedin`. Il valore predefinito è `both`. Se ci sono più corrispondenze o il nome è diverso, specifica `FG_BUFFER_INSTAGRAM_ID` o `FG_BUFFER_LINKEDIN_ID` nelle variabili. Usa gli ID canale di Buffer ottenibili dalla [query channels](https://developers.buffer.com/guides/data-model.html), non gli ID di Meta o LinkedIn. I profili personali restano esclusi.
- Se un canale manca o il nome è ambiguo, il controllo iniziale ferma l'invio. Dopo la verifica, gli invii sono indipendenti. Il registro su `fg-social-media` riserva gli URL e la fascia prima della richiesta di pubblicazione. Nel registro sono inclusi gli indirizzi pubblici dei canali confermati. Le immagini e il PDF vengono caricati direttamente su Buffer. L'eventuale invio nativo Instagram usa JPEG accessibili su GitHub.
- Solo `sent` conferma l'esito Buffer. Con `reserved`, `sending`, `scheduled` o errori, controlla il canale, la coda e il riepilogo dell'esecuzione prima di riprovare. La prenotazione impedisce doppi invii anche se la risposta si perde. Se è certo che nessun post è uscito o uscirà, puoi eliminare solo le voci del tentativo interessato (fascia e relativi URL per quel canale) da `ledger.json` nel ramo `fg-social-media`. La cronologia mostra quali voci sono state aggiunte insieme.
- Dopo il primo invio confermato per un canale, il successivo aggiornamento del sito aggiunge il link nel piè di pagina se l’indirizzo è valido. Il browser legge soltanto gli indirizzi pubblici dall’edizione di FG News. Per nasconderli al prossimo aggiornamento imposta `FG_HIDE_SOCIAL_LINKS=yes`.
- Se le autorizzazioni scadono, riconnetti il canale su Buffer o aggiorna il secret. `FG_RELEASE_STOP=yes` ferma anche gli aggiornamenti del giornale. Per fermare solo i social usa `FG_SOCIAL_MODE=off`.

## Collegamento diretto facoltativo

Se disponi delle autorizzazioni delle piattaforme, puoi usare la rassegna senza Buffer. Segui [la configurazione dei singoli canali](README.md#4-collega-i-canali-uno-alla-volta). Usa i secret `IG_ACCESS_TOKEN` e `LI_ACCESS_TOKEN`, le variabili `IG_USER_ID` e `LI_AUTHOR` nel formato `urn:li:organization:123456` per LinkedIn. Lascia assente `FG_BUFFER_LIVE_KEY`. Imposta `FG_BRIEFING_DIRECT=yes` per attivare questo percorso. Con `check` si verifica l'identità di Instagram e, per LinkedIn, il formato della configurazione locale. LinkedIn richiede l'accesso alla pubblicazione per le organizzazioni. Se l'app non lo ottiene, usa il percorso Buffer.

Le rassegne funzionano con `FG_SOCIAL_MODE` assente o `live`. Il precedente [FG Social](README.md), dedicato agli approfondimenti su una sola notizia, resta disponibile. Lascia assente `FG_SOCIAL_MODE` se desideri solo la rassegna. Se scegli `live` con `FG_AI=yes` puoi attivare anche gli approfondimenti a pagamento e i relativi invii diretti.

## Riferimenti

[Accesso API Buffer](https://developers.buffer.com/guides/authentication.html) · [Caricamento dei media](https://developers.buffer.com/guides/hosting-media.html) · [Pubblicazione](https://developers.buffer.com/guides/posts-and-scheduling.html) · [Instagram professionale](https://support.buffer.com/en-us/articles/connecting-your-instagram-account-to-buffer-n9Ad6veXsu) · [Approvazione diretta LinkedIn](https://learn.microsoft.com/en-us/linkedin/marketing/community-management-app-review)
