# TODO — SAGA

<!-- REGOLA DI POTATURA: questo file NON e' append-only (quello sono gli ADR).
     Si cancella tutto cio' che un lettore puo' recuperare da CHANGELOG.md, da un ADR,
     dal git log o da una GitHub issue. Si tiene solo cio' che andrebbe perso:
     lavoro aperto, avvertimenti operativi, e decisioni non scritte altrove.
     I BUG non stanno qui: vanno su GitHub issue (AGENTS.md "Issue Convention"). -->

## NOW / prossimi

### Ordine di ripresa

Ordine di ripresa concordato (2026-10-20), prima di nuove funzionalita':

- [ ] **Watchlist cache/reasoning** (baseline 2026-11-30, aggiornata 2026-12-05)
  cached token, costo e latenza con marker espliciti, e il confronto input con/senza replay del reasoning, restano `UNVERIFIED` — nessuna run live autorizzata. Tool list e system prompt sono ora byte-identici a ogni step e il reasoning e' ri-inviato come `reasoning_details` verbatim: se la hit resta parziale, la causa e' upstream (da confermare col dump opt-in `context.cache.wire_dump`, che scrive request+response in `scratch/wire-dump/`). Trigger: se un confronto causale su OpenRouter non mostra hit aggiuntivi, disattivare `context.cache.enabled`; se `all_turns` alza i token input senza beneficio qualitativo, passare a `context.reasoning.context: current_turn`. Numeri e caveat in `scratch/context-cache-baseline/REPORT.md`; ogni run live richiede autorizzazione owner dedicata.

GUI, mappa, avatar e OAuth restano successivi alla stabilizzazione; sotto rimangono i dettagli del backlog esistente.

### Harness modelli (backend/eval)

- [ ] **Completamenti aperti**
  - [ ] Varianti entropia in piu' (`rename`, `death`, `abandoned`, `language`): attendere evidenza della pipeline integrata prima di progettare nuove varianti; i vecchi fixture `bloat`/`contradiction` sono ritirati, la traduzione controllata resta una possibile misura di #51.
  - `npc_followup` resta necessario anche con ADR 0017: i marker non impediscono parafrasi nella prosa libera.

## Qualita' memoria

### Follow-up 2026-11-20

- [ ] **Boilerplate identico nei globali**
  l'incipit della promessa e' byte-identico in 8/9 checkpoint in run-1 e run-2 e in 9/9 in run-3; variare la formulazione mantenendo i fatti, per ridurre rumore e token.

- [ ] **Ordine cronologico dei globali**
  run-1 e run-2 presentano inversioni minori (eventi di t3/t4 in coda, t5 prima di t3) nelle liste; run-3 e' piu' ordinato. Il prompt gia' chiede l'ordine cronologico, ma non e' stabile su n=3.

- [ ] **Contesto identitario nel sidecar**
  lo specialistico conserva `who_am_i`/Shrine of First Light/Thornhaven in tutte e 3 le run, il sidecar mai (0/3). Dato che il contesto e' presente nei delta `before` delle fonti, valutare se aggiungerlo al contratto unified prima di riconsiderare la variante.

### Recall / retrieval (ADR 0022)

- [ ] **Rivalutare boost e ranking lessicale (BM25)** (2026-11-27, accettazione ADR 0022)
  rivedere `entity_name`/`critical` e la query OR/prefix del lessicale, valutando BM25 con estensione Postgres — trigger misurato: con i boost accettati il recall@5 di c2 scende da 0.741 a 0.687 e il ramo lessicale matcha 25/25 candidati in ogni query.

### Eval integrata ADR 0023

- [ ] **Playtest S5 / sessione reale** (2026-11-27)
  ADR 0023 e' validata solo da eval offline e due run integrated-memory (r1b + r2-cap50); giocare una sessione vera per verificare che il grafo relazionale arrivi effettivamente nel prompt DM nei tre blocchi e che la resa resti leggibile con world state crescente. Le run live non catturano i prompt DM (turni con provider offline), ma esiste una cattura offline in `scratch/adr-0023-relational-graph/dm-prompts.jsonl` (66 prompt con tutti i blocchi): resta da verificare il rendering con memoria attiva in sessione reale.

- [ ] **Volume fatti** (playtest ADR 0020, F8)
  con R8/B4/K2 e `facts.max_per_batch=6` sono usciti 6 fatti su 4 turni, di cui micro-delta di trust (±1), primo incontro e branch snap atmosferico — troppo rumore per batch cosi' corti. Valutare B=8, o max=3-4, o combinazione B=6/max=4, misurando con l'eval.

## Audit & debito tecnico (2026-08-04)

### Tipizzazione stato di runtime

- [ ] **Normalizzazione `character_data.abilities`** (residuo di 80fe1ec, owner: `0010-F1`)
  restano tre convenzioni divergenti sulle stesse chiavi — il FE salva nomi pieni lowercase (`{strength, dexterity, …}`, `class-presets.ts`), `core/attack.py:50` e `core/dm/dm_tools_executor.py:191` mappano `"DEX"` → `"dexterity"`, `prompts/dm.py:57` legge flat `char_data["dex"]` che non e' mai popolato (il blocco `<abilities>` non compare mai nel prompt reale). Il dado e' stato allineato; il resto no. Normalizzare a un punto unico quando 0010-F1 ritipizza `character_data` con Pydantic.

- [ ] **Stato di runtime non tipizzato**
  la linea esiste gia' nel repo: il contenuto autorato e' Pydantic (`world.py`, `npc.py`, `npc_class.py`, `npc_fields.py`, `psychology.py`) e non ha una sola chiave morta; lo stato di runtime (`character_data`, `world_state`) e' dict libero e le ha tutte. Candidati, in ordine: (1) `character_data` — lo schema esiste gia' ma scritto in TypeScript (`types/index.ts:25`) e non applicato in Python, cioe' un contratto che una sola sponda rispetta; owner `0010-F1`. (2) `world_state` al confine, non nella scala — le rung lavorano per definizione su forme vecchie, quindi si tipizza l'ingresso/uscita sostituendo `ALLOWED_WORLD_STATE_KEYS` (oggi controlla i nomi e non i tipi, e infatti non ha fermato niente). NON tipizzare `traits` e gli assi `psychology`: sono aperti per progetto (tassonomia autorata dal mondo, 0005/0009).

- [ ] **Il frontend ha la stessa malattia, senza nemmeno il cancello**
  `api.get<Campaign>()` (`client.ts:56`) e' un'asserzione di tipo, non un controllo — zero validazione runtime, nessuno zod, quindi il JSON che arriva non viene mai confrontato con l'interfaccia. `WorldState` (`types/index.ts:82`) ha per giunta `[key: string]: unknown`, quindi non puo' intercettare una chiave sconosciuta: aperto travestito da chiuso. Resta la deriva sulle chiavi: mancano `player_position`, `node_status`, `edge_overrides`, `consumed_encounters`, `pending_travel`, `narrative`, `dm_heals`. Da affrontare insieme alla tipizzazione backend: sono lo stesso schema copiato a mano due volte, e finche' la copia resta a mano ridivergera'. `CharacterData.hp` e `CompanionData` invece combaciano con la produzione.

### Chiavi orfane

- [ ] **Chiavi orfane rimaste, tutte scritture** (VERIFICARE)
  audit 2026-08-04, non bloccanti: `narrative.event_log` cresce a ogni evento e nessuno la consuma; `char_data["notes"]` seedata dal FE e mai letta. Droppare il payload richiede un rung v8→v9 + verifica del round-trip export/import, quindi non e' pulizia — si fa quando c'e' un'altra ragione per toccare lo schema. NB: `dm_heals` (`health.py:65`) vive in `world_state` ma non e' in `ALLOWED_WORLD_STATE_KEYS` — innocua oggi perche' il `ToolResult` scrive diretto, trappola se un domani passasse dal merge generico di `updater.py:186`.

- [ ] **`companions` e' un fossile** (aggiornata 2026-12-05, owner: ADR 0014)
  nessuno aggiunge mai un compagno — `updater.py:120` muta solo se il target c'e' gia'. Il gate `companion_active` non esiste piu': i tool sono tutti sempre disponibili, quindi il gruppo non viene piu' "spento" ma il fossile resta. Da chiudere con 0014, che gia' prevede di ritirarlo.

### Tool surface

- [ ] **Tool morti e raggruppamento** (2026-11-24, fuori ADR 0022/0023)
  `change_npc_psychology` non viene mai chiamato dal DM, che ottiene gia' gli assi dal risultato di `invoke_npc`; i tre tool di lifecycle (`kill_npc`, `remove_npc`, `restore_npc`) hanno guardie distinte ma potrebbero diventare un unico `manage_npc(action, ...)`. Valutare insieme al fatto che gli schema dei tool viaggiano come parametro nativo `tools` del provider e non nel system prompt: la documentazione dei campi e' li', non negli obblighi `<engine>`.

### UI / polish / installer

- [ ] **UI redesign — polish pass**
  fix visivi minori rimasti su play screen e altrove, segnalati dall'owner ma non bloccanti. Da fare su Figma in parallelo, non bloccante.

- [ ] **Installer: ramo auto-install git/node/uv**
  validare il ramo "auto-installa git/node/uv se mancanti" su VM/PC Windows VERGINE (NON testabile da Linux: il bundle PG sono exe win64, pwsh-su-Linux solo parsa; serve VM Windows o Windows Sandbox).

### Code quality

- [ ] **Funzioni marcate #TODO nel codice**
  passare in rassegna le funzioni marcate #TODO nel codice (capire se servono).

- [ ] **Barrel export puliti**
  `index.ts` per feature/modulo FE che ri-esportano l'API pubblica. Per il BE valutare `__init__.py` con re-export MA attenzione ai cicli d'import (Python preferisce path espliciti — barrel meno idiomatico che in TS; farlo solo dove riduce davvero il rumore).

- [ ] **Pagina di debug UI**
  valutare nella UI una pagina di debug, in cui si vede effettivamente in json chiamate e risposta llm, con vari parametri (filtrabili?) utili nel debug e analisi costi e token.

## Input, prompt e calendario (2026-11-24)

### Cap silenziosi e finestrature

- [ ] **Cap silenziosi e finestrature dell'input** (emersi dalla review di ADR 0022/0023)
  `npc_narrative_max_chars: 1000` fa un taglio silenzioso dalla coda della narrazione DM in `ai/prompts/npc.py:84` — va rimosso o trasformato in errore visibile; `npc_last_interactions_kept: 3` (`saga.config.yaml:131`, `npc_results.py:42-48`) resta come finestra deliberata e documentata; `npc_condition_max_chars: 80` gia' rifiuta con messaggio esplicito (`tools_npc.py:84-87`) e `npc_max_lines: 4` e' gia' un target morbido. Il knob dei caratteri massimi dell'NPC va nel prompt dell'NPC speaker, non in quello del DM: limita l'output dell'attore, non il testo che gli passiamo. Un target vale per l'output generato dal modello; per l'input (narrazione DM, interazioni passate) serve un limite visibile o una finestra dichiarata, non un taglio muto. Il cap dell'azione del player a 2000 caratteri e' invece gia' deciso in ADR 0022 R6: knob `gameplay.max_action_chars` e rifiuto strutturato prima del claim.

### Calendario world-defined

- [ ] **Calendario world-defined** (fuori ADR 0023)
  `GameClock` (`backend/app/memory/world_state.py:18-46`) hardcodata — giorno da 24 ore, ciclo di 120 giorni, 4 stagioni da 30, nomi e fasce orarie nel codice, nessun campo in `models/world.py`. Portare numero/durata/nomi delle stagioni e lunghezza dell'anno nella tassonomia del mondo con default in `saga.config.yaml` (std 14); finche' non succede, la durata mostrata nel grafo segue il motore (anno = 120 giorni).

## Decisioni e direzioni (punto 5, 2026-10-26)

### Gameplay / UI

- [ ] **Dado in UI per attacchi e azioni del giocatore**
  decidere se e come mostrare i tiri per attacchi, sneak, persuasione, arrampicata e altre prove; oggi `request_dice` espone il tiro, `attack` no, pur calcolandolo. Opzioni aperte: reveal, dettaglio espandibile o nessun dado visibile.

### Provider

- [ ] **Default e fallback sempre su OpenRouter**
  direzione decisa dall'owner; scegliere gli ID dei modelli e precisare il comportamento del fallback prima di implementare, senza introdurre implicitamente una catena di modelli o il consenso alla server key.

## Avvertimenti operativi

- [!] **Tool sempre disponibili** (2026-12-05)
  il gating per stato e' stato rimosso per tenere stabile il prefisso di cache; il DM vede tutti i 17 tool in ogni step e puo' chiamarne uno le cui precondizioni mancano (es. `invoke_npc` senza NPC). Il tool risponde con errore strutturato; allo step di chiusura i tool non terminal-safe vengono rifiutati prima dell'esecuzione. Rivedere se i retry diventano un costo misurabile.

- [!] **`context.prefix.recent_turns` non limita la history prima della compaction**
  con `compaction_style: true` i turni restano tutti finche' non arriva un summary (nessun turno viene perso senza riassunto). Se la memoria di produzione si ferma, la coda cresce senza limite e il prefisso si allunga — da tenere d'occhio con campagne molto lunghe.

- [!] **vulture**
  e' euristico. Se un falso positivo blocca una PR (route FastAPI, fixture pytest, `relationship` SQLAlchemy, attributi dinamici) NON abbassare la soglia — aggiungere un file whitelist (equivalente di `knip.json`). NB: a `--min-confidence 80` NON ha intercettato `decrypt_api_key`, funzione pubblica mai chiamata (vedi #65) — la soglia lascia passare proprio il caso che sarebbe servito.

- [!] **Fixture scritte a mano = secondo schema**
  il test costruisce lo stato di input E asserisce sull'output: la fixture e' una seconda definizione dello schema che nessuno confronta col produttore. Il baco hp (`test_dm_prompt_xml.py`) e' gia' corretto; resta da fare il conformance check fixture↔seed (check di forma, non di uguaglianza), gate: tipizzazione `0010-F1`.

## Follow-up ADR 0020 (2026-11-12)

### Contratti API

- [ ] **Contratti API e pulizia locale**
  valutare un formato errore comune per `detail` stringa e `{code,message}`, il rate limit di `/memory/retry`, la risposta tipizzata del journal e le docstring descrittive rimaste in journal/saves, senza allargare S6.

### Provider e recall

- [ ] **Provider e recall**
  riesaminare i default di metodo `gemini-2.5-pro`/`gpt-4o`, lo scope dei retry fra `generate`/`generate_with_tools`, il wrapper `validate_user_generation` e l'osservabilita' degli errori recall oggi convertiti in lista vuota.

### Dati e schema

- [ ] **Compatibilita' dati e schema**
  distinguere campi legacy esportati (`scene_summary`, `global_summary`, colonne di `MemoryFact`) da veri orfani prima di rimuoverli; verificare FK `saves.campaign_id`/ondelete, evoluzione di `SNAPSHOT_FORMAT` e conformita' SQL/ORM delle migrazioni memoria.

### Config e strumenti operatore

- [ ] **Config e strumenti operatore**
  valutare CORS configurabile, ritiro di `memory_capture.py` quando non serve piu' catturare sorgenti legacy e separazione degli import offline dalla lettura delle impostazioni applicative.

## Infra / distribuzione

- [ ] Debug con docker
- [ ] Nginx: serve davvero?
- [ ] Icona custom `saga.ico` per la shortcut desktop (polish; la shortcut funziona anche senza)

- [ ] **Migrazioni frontend separate**
  React 19 + `react-i18next` 17 (regressioni gia' viste nelle PR #17/18/19), con verifica UI/build dedicata; non sono richieste dalla bonifica di sicurezza ([stato sicurezza](docs/DEPENDENCY_SECURITY.md)).

- [ ] **CD: `release.yml` tag-triggered**
  DA FARE INSIEME a Docker→GHCR, non prima. `release.sh` pubblica gia' la Release e allega gli installer; un'Action solo per quello sarebbe over-engineering — si ripaga quando la CI deve BUILDARE artefatti che non vuoi sul laptop. PREREQUISITO: i Dockerfile attuali sono DEV-image (frontend = vite dev server; backend single-stage + bind-mount + `--reload`) → NON pubblicabili. Servono prima Dockerfile di PRODUZIONE e decidere se **una sola** immagine (FastAPI serve la SPA, ADR 0000) o due. Modello scelto: tag-triggered, cosi' la CI non scrive mai su `main`. Quando si fa → ADR "CD artefatti".

## World-building / template

- [ ] **Template + world-building fatti bene**
  tanti yaml indentati per profondita'/dettaglio del mondo. Attenzione a non saturare il contesto → analisi dettagliata.

## Backlog multi-repo (da riverificare)

<!-- Keeper indipendenti dai fork da analisi multi-repo (giu 2026): NEQ, ai_rpg,
     dnd-llm-game, aidm, llm-rpg, open-tabletop-gm, Friends&Fables.
     TUTTE QUESTE SOTTO VANNO VERIFICATE SE ANCORA ATTUALI NEL REPO. -->

### Memoria

- [ ] **Summarization per "scena"**
  cambio location/combat invece che a finestra fissa di turni; conservare i quotes[] dei dialoghi chiave [ai_rpg]

- [ ] **Continuity checklist**
  flag booleani machine-readable per NPC/location ("vivo: true", "sa_di_X: false") accanto alla prosa, per coerenza multi-sessione [aidm]

### Prosa / output

- [ ] **Formattazione della narrazione** (punto 5, 2026-10-26)
  l'owner segnala markdown e frammenti elencati poco leggibili (turno 9); verificare testo grezzo e rendering, poi decidere le convenzioni e se intervenire nel prompt, nel renderer o in uscita. **Aggiunta F14 (bassa priorita')**: i nomi generati dal modello per entita' nuove escono in minuscolo (`pale stalker` invece di `Pale Stalker`); valutare normalizzazione in uscita o nel prompt. NB: F17 (righe NPC incollate senza raccordo) e' stato commentato su #52, non serve voce qui.

- [ ] **Prompt tuning pass dedicato**
  rivedere e calibrare i prompt DM/NPC. Ora ha una base empirica — `model_smoke.py` misura la compliance, e le issue #51/#52/#53 hanno i numeri. Include la qualita' di `axis_changes` (ADR 0005). Da fare col factoring di ADR 0004, non prima. **Owner, playtest ADR 0020 (F16)**: il DM resta troppo passivo — gli hook forniti dai tool (corvi / "something watched you pass", graffi freschi, dragging sound) vengono narrati ma mai trasformati in eventi, e il mondo non agisce finche' il player non scrive la prossima azione. Includere la DM agency nel tuning, senza pero' far parlare il DM al posto del player (vedi #119).

- [ ] **LangSmith: stato completo vs payload**
  distinguere nelle tracce lo stato completo passato ai nodi LangGraph (`world_state` e `world_baseline`) dal payload effettivamente inviato al modello; verificare i prompt reali, non inferirli dalla vista dello stato

- [ ] **Deliberation sul midturn nel reasoning** (2026-12-05, bassa priorita', solo tuning)
  il modello a volte spende reasoning per decidere se narrare prima del tool result o chiamare il tool; il testo non finisce al giocatore, ma con il replay quei token tornano come input. Il prompt dice solo `RESULT-AWARE NARRATION: Before a tool result you may describe the current scene and an attempt...`: rendere esplicito nel tuning pass se uno step con tool debba emettere solo tool call e lasciare la prosa dopo il risultato. Nessun cambiamento ora.

- [ ] **Slop-buster**
  lista parole/n-gram in saga.config.yaml + check post-prosa nel DM (qualita' prosa = pillar) [ai_rpg]

- [ ] **Popolare suggested_actions**
  oggi None, con blocklist di placeholder per filtrare scelte malformate [dnd-llm-game]

### World / player agency

- [ ] **Override strutturati player→DM**
  NPC_PROTECTION / CONTENT_CONSTRAINT / TONE / NARRATIVE_DEMAND con scope (campaign/session/arc), persistiti e iniettati nel prompt ogni turno [aidm]

- [ ] **WorldBuilder accept-not-reject**
  il DM accetta le asserzioni del player come canon salvo ambiguita' fisica (player co-autore), niente REJECT [aidm]

- [ ] **Meta-channel**
  intent /meta che NON consuma un turno di gioco (feedback al DM fuori dalla narrativa) [aidm]

- [ ] **"Player input come ispirazione"**
  parcheggiato da ADR 0013, e' gameplay non UI → merita un ADR suo

- [ ] **NPC come agenti autonomi**
  entrano/escono dalla scena e agiscono senza input del player; la presenza risolve anche la visibilita' delle relazioni secondarie (ADR 0023) [aidm]

### Homebrew / custom

- [ ] **Obiettivi delle quest create dal DM — futuro**
  valutare una compilazione AI separata; per ora restano vuoti, senza chiamate aggiuntive o obiettivi nel contesto strutturato del DM (ADR 0019).

- [ ] **Import campagne — futuro, non prioritario**
  l'endpoint non esiste; distinto dall'import dei mondi, resta fuori dalle due PR di ADR 0019 e dal fix di #86.

- [ ] **Upload PDF lore homebrew**
  chunking + embedding su pgvector, associato a campagna, recuperato nel recall (riusa pgvector, non LanceDB) [dnd-llm-game]

- [ ] **Schema "pacchetto campagna" export/import**
  formalizzare (aree/NPC/mostri/plot): estende export.py + pillar data-sovereignty [NEQ moduli drop-in]

## Secondari / deferred

### Combat / gioco

- [ ] **Tempo minimo per turno** (punto 5, 2026-10-26)
  valutare un avanzamento minimo configurabile quando nessun tool muove l'orologio; conversazioni e combattimenti hanno lasciato il clock fermo. Coordinare con F1 (doppio avanzamento di `advance_time`), senza aggiungere un'altra applicazione del tempo. **Evidenza playtest ADR 0020 (F10)**: `advance_time` mai chiamato in 21 turni; orologio avanzato solo da 4 `move_to` (480 → 681 minuti). Il modello non percepisce l'obbligo: o il prompt non lo spinge abbastanza, o serve un avanzamento automatico minima.

- [ ] **Toggle prompt combat full/compresso**
  CONFIGURABILE in saga.config.yaml [NEQ]

- [ ] **op_dominant**
  reframe narrativo su tier-gap forte (combattente molto superiore) [aidm]

- [ ] **focus-budget**
  limite caratteri dell'azione come stat di gioco [llm-rpg]

- [ ] **enemy come agente LLM autonomo**
  pipeline simmetrica hero-enemy [llm-rpg]

### Memoria / world

- [ ] **Lorebook "constant entries"**
  sempre iniettate (regole mondo/magia) [ai_rpg]

- [ ] **Tool di ricerca keyword/fulltext**
  sul log di campagna [otgm]

### World-gen / template

- [ ] **Three Truths per elemento**
  Obvious / Discoverable / Secret [otgm]

- [ ] **Threat-Arc table a 5 stadi**
  Now → No Return con trigger e reversal [otgm]

- [ ] **Faction inbound-relationships generator**
  come le fazioni esistenti vedono la nuova [ai_rpg]

- [ ] **Word-steering per nemici tematici**
  liste parole [llm-rpg]

- [ ] **GM-player-calibration notes**
  stile del player, persistente, letto a inizio sessione [otgm]

<!-- nota: calendario fantasy (mesi/stagioni/festivita') = gia' coperto da "template fatti bene" -->

### Infra / dev

- [ ] **Loggatura da rifare — bassa priorita'** (punto 5, 2026-10-26)
  riordinare log applicativi, access log e tracce LLM, rendendo correlabili turno e step; per i probe `/health` oggi in 404, decidere se aggiungere l'endpoint o rimuovere/aggiornare il chiamante, senza nascondere indiscriminatamente gli errori.

- [ ] **narrative-probe v2**
  per valutare la qualita' narrativa dei modelli in uso [otgm] — `model_smoke.py` misura gia' la compliance ai tool.

- [ ] **LLM-fixture-file**
  per test end-to-end deterministici [ai_rpg]

- [ ] **Subprocess isolation**
  per generazione modulo AI lunga [NEQ]

- [ ] **mod-system con scope isolato + route namespaced**
  SCOPE DEFERRED, molto in fondo (ADR quando si progetta l'estensibilita') [ai_rpg]

### v3

- [ ] **TLS self-signed + distribuzione cert per LAN** [otgm]

- [ ] **Hero globali riusabili tra campagne** (Hero vs Character) [dnd-llm-game]

## ADR: follow-up aperti

### Prompt tuning

- [ ] **NPC auto-creati: nome e profilo persistente** (punto 5, 2026-10-26)
  normalizzare il nome-etichetta (`old farmer` → `Old Farmer`) e decidere quando assegnare anche un nome proprio; con `npc_auto_create_detail: rich`, generare e salvare in `world_state.npcs[*].traits` tutti i campi dichiarati in `taxonomy.npc_fields`. Oggi `rich` aggiunge solo guidance al prompt dell'attore, il cui output non restituisce i tratti, quindi non li persiste (ADR 0009 D2).

### ADR 0003

- [ ] **La convenzione di scambio e' l'unico punto di ADR 0003 non chiuso per costruzione** (deciso 2026-08-04, vedi nota su C1c)
  senza round, se il DM si dimentica di chiamare `attack` per i nemici il giocatore mena gratis — fallisce in silenzio e a suo favore. Il backstop deterministico e' stato progettato e rifiutato dall'owner: era fattibile (gli eventi `attack` esistono da S2b, nessun LLM coinvolto), ma la regola di disingaggio sotto non ha una risposta difendibile senza dati di playtest. Da misurare col playtest e poi con la probe nell'harness: **quante volte per scontro gli ostili in scena non rispondono**. Se il numero e' basso resta com'e'.

### ADR 0007

- [ ] **Massima configurabilita' della memoria**
  §2 — direzione; primi frutti: whitelist 0004, famiglia recall.* in 0002 S1.

### ADR 0010

- [ ] **Il prune dei cadaveri non deve mangiare il loot** (vincolo da ADR 0003)
  0003-B2 pota i record `auto_created` morti dopo N giorni-gioco, ma 0010-I8 mette addosso ai mook le pool di oggetti della loro `npc_class`. 0003 fissa il vincolo (`require_empty_inventory: true`); quando 0010 introduce gli oggetti va verificato che il guard regga davvero — e' l'unica cosa che impedisce al bottino di svanire col cadavere.

- [ ] **Implementazione S1-S5** (design pass 2 fatto 2026-07-12)
  rulebook / runtime / progressione / item / FE: piano nell'ADR §7. Gate di 0012, 0014 e 0015.

### ADR 0011

- [ ] **Variante E2E con backend reale + Docker**
  make test-infra-up + DB seedato + action→dado; oggi le /api sono mockate in-browser.
