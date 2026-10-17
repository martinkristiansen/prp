# PRP — Future Capability Backlog

**Dokumenttype:** Opportunity / Discovery Backlog  
**Status:** Kandidater — **ikke godkjente leveranseforpliktelser**  
**Dato:** 2026-10-17  
**Gjeldende prioritet:** Bedre lokal registrering i Assets. Integrasjoner utsettes.  
**Arkitekturhenvisning:** [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)

## Hensikt

Beholde viktige produktmuligheter uten å trekke framtidige behov inn i v0.1.x som ukontrollert omfang. Hver mulighet må gjennom Discovery, dokumentert datatilgang, sikkerhetsvurdering og egen prioritering før implementering. Ingen prioriteringsrekkefølge nedenfor er en roadmap-forpliktelse.

## Prioriteringskoder

- **NOW / Discovery & delivery:** Kandidat til det neste avgrensede inkrementet; dette dokumentet er ikke en utviklingsordre.
- **NEXT / Discovery:** Aktuelt å undersøke etter at lokal registrering er forbedret og validert.
- **LATER / Explore:** Bevares som hypotese uten fastlagt tidspunkt eller teknisk løsning.
- **DEPENDENT:** Avhenger av dokumentert ekstern tilgang, personvern, tredjepartsvilkår eller modne domenekontrakter.

## Kandidater

| ID | Mulighet | Mulig brukerresultat | Fase | Viktigste ukjente / Discovery-gate |
|---|---|---|---|---|
| PRP-CAP-001 | **Quick Capture** i valgt container | Registrere mange gjenstander raskt uten å gjenta plassering | NOW | Gir kortere total tid og minst like god gjenfinnbarhet? |
| PRP-CAP-002 | **Progressiv berikelse** | Supplere detaljer senere uten å miste en enkel registrering | NEXT | Hvilke egenskaper gir faktisk verdi for hvilke objektkategorier? |
| PRP-CAP-003 | **Fasong + relativ størrelse** | Omtrentlig romlig størrelse uten manuell oppmåling | LATER | Er 3×3 formvalg + referanseslider forståelig og presist nok? |
| PRP-CAP-004 | **Fysiske referanseobjekter** | Gjenkjennelige størrelsesankre og estimerte dimensjoner | LATER | Kildelisens, representativitet og avgrensning mot presise mål |
| PRP-CAP-005 | **Handleliste** | Planlegge kjøp og gjenbruke planlagte varer i beholdning | NEXT | Skal håndtere generiske behov, konkrete produkter eller begge? |
| PRP-CAP-006 | **Strekkodeskanning i butikk** | Identifisere og avkrysse varer med mobilkamera | LATER | Gevinst vs. ekstra skanning; produktdekning og feiltreff |
| PRP-CAP-007 | **Produktidentifikasjon og katalogoppslag** | Gjenbruke produktnavn, størrelse, modell og kategori | DEPENDENT | Datadekning, lisenser, EAN/GTIN-kvalitet, usikkerhet og kilde |
| PRP-CAP-008 | **Kvitteringsimport fra fil** | Skape strukturerte kjøpsobservasjoner fra PDF/bilde/CSV | NEXT | Parsingskvalitet, personopplysninger, duplikater og validering |
| PRP-CAP-009 | **E-postkvitteringer** | Fange ordrebekreftelser og kvitteringer uten dobbel inntasting | DEPENDENT | Brukerinitiert videresending først? E-posttilgang, samtykke og sikkerhet |
| PRP-CAP-010 | **Oda-ordreintegrasjon** | Gjenbruke varelinjer og leveringsstatus fra nettbutikken | DEPENDENT | Finnes dokumentert, autorisert tilgang for brukeren? Hva er faktisk levert? |
| PRP-CAP-011 | **REMA/Coop kvitteringsimport** | Gjenbruke eksisterende digital handlehistorikk | DEPENDENT | Eksport/API-rettigheter, format og vilkår; unngå uoffisiell scraping som standard |
| PRP-CAP-012 | **Anskaffelses- og leveringslivssyklus** | Skille planlagt, plukket, betalt, levert og beholdningsført | LATER | Hendelsesgrenser, korreksjoner og idempotente varelinjer |
| PRP-CAP-013 | **Standardplassering / plasseringforslag** | Foreslå «melk → kjøleskap» uten manuell navigering | LATER | Forslag vs. bekreftet lokasjon; kontekst og unntak, som holdbar melk |
| PRP-CAP-014 | **Forbruk / avhending** | Unngå at historiske kjøp skaper feil beholdning | LATER | Hvor mye vedlikehold aksepterer brukeren? Hvordan modellere usikkerhet? |
| PRP-CAP-015 | **Duplikatkontroll og kildeproveniens** | Unngå dobbel import og kunne rette kildefeil | DEPENDENT | Nøkler og matching på tvers av ordre/kvittering/API, personvern |
| PRP-CAP-016 | **Generelt Integration Framework** | La flere leverandører levere observasjoner gjennom avgrensede adaptere | LATER | Først når reelle integrasjoner dokumenterer felles kontrakter |
| PRP-CAP-017 | **Home Assistant — videreutvikling** | Videreutvikle eksisterende HA-import ved reelt behov | LATER | Hva mangler i dagens spesialintegrasjon? Ingen automatisk refaktorering |
| PRP-CAP-018 | **Bulkregistrering via fil eller sesjon** | Effektiv inventarisering av mange eksisterende objekter | NEXT | Om gjentatt enkeltregistrering er tilstrekkelig før batch-API |

## Discovery-scenarier

### SC-01 — Bod / Quick Capture (nå)

Brukeren velger «Bod → Hylle A → Boks 3», registrerer 20 gjenstander på rad og finner dem igjen senere. Sammenlikn eksisterende modal med en enklere registreringsflyt. Måling: reell tid, antall fullførte, feilplasseringer og gjenfinnbarhet. **Dette er den eneste anbefalte utviklingsleveransen nå.**

### SC-02 — Handleliste og lokal skanning (senere)

Brukeren har melk på listen, skanner en vare i butikk, får et mulig treff og krysser den av. Skanning er ikke kjøpsbekreftelse; behovet for et ekstra steg må testes mot innsatsen det krever.

### SC-03 — Oda / kvittering til beholdning (senere)

Brukeren laster opp en ordrebekreftelse for 20 varer og senere en kvittering. PRP gjenkjenner revisjoner, unngår dobbelttelling og foreslår nye beholdningsendringer. Varelinjer skal ikke automatisk bli «fysisk i kjøleskapet» uten tydelig tillitsstatus.

### SC-04 — Størrelse, fasong og lagring (senere)

Brukeren skal plassere en upraktisk gjenstand. Sammenlikn en referansebasert slider, fasongsgalleri og enkle dimensjonsfelter. Mål nyttig prediksjon, ikke bare opplevd enkelhet. Grovt volum alene er ikke tilstrekkelig til å fastslå om objektet passer.

## Håndtering av eksterne avhengigheter

- **Tilgjengelig data ≠ tilgjengelig API.** Oppslag eller integrasjon for Oda, REMA eller Coop forutsetter dokumenterte rettigheter og teknisk tilgang; vi antar ikke at offentlige API-er finnes.
- **Source facts ≠ domain truth.** Strekkodeskann, e-post og ordrebekreftelse er observasjoner med varierende pålitelighet.
- **Betaling ≠ varelinjer.** En banktransaksjon alene forteller normalt ikke hvilke varer som er kjøpt.
- **Sikkerhet/personvern:** Tillatelser, minste privilegium, dataminimering, tokenhåndtering, inputvalidering, duplikater og audit vurderes før integrasjonen bygges.

## Klare inntakskriterier før en backlog-kandidat kan bli en Epic

1. Konkret brukerproblem og observasjon som kan falsifisere hypotesen.
2. Forventet nytte og merkostnad for brukeren (inkludert vedlikehold) er beskrevet.
3. Dataeier, datakilde, kvalitet, rettigheter og usikkerhet er undersøkt.
4. Domenekontrakt og grense mellom observasjon og autorisert endring er tydelig.
5. Konsekvenser for eksisterende v0.1.x-kontrakter, RBAC og audit er vurdert.
6. Avgrensede akseptansekriterier er testbare.
7. Prioritering er eksplisitt besluttet; «listed» betyr ikke «committed».

## Ikke-mål for neste inkrement

Ingen Oda/REMA/Coop-kobling, e-postparser, kvitteringsmotor, generisk plugin-loader, databasefelt for provider-IDs eller schema-endring for romlige estimater. Behold dette dokumentet som beslutningsstøtte og Discovery-kø.
