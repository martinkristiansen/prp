# PRP — Product Vision & Principles

**Produkt:** Personal Resource Planner (PRP)  
**Dokumenttype:** Produktretning / designprinsipper  
**Status:** Aktiv produktretning — oppdatert etter Sprint 1 (Berikelse & Livssyklus) og Sprint 2 (Oppgave-, KCS- & Kjedesystem)  
**Dato:** 2026-11-13  
**Referanse:** `v0.1.0-rc.1` («Find My Stuff» MVP) + Sprint 1 (`PRP-CAP-002`, `014`, `018`, `023A`, `024A`) + Sprint 2 (`PRP-CAP-025`–`029`)

## 1. Produktvisjon

PRP skal hjelpe mennesker med å forstå, finne, organisere og anvende ressursene de disponerer, med minst mulig administrativt arbeid. Ressursoversikten bygges gradvis når brukeren registrerer, anskaffer, flytter, bruker og avhender ressurser. PRP skal være nyttig før oversikten er komplett.

**Kjerneproblem:** Tradisjonell inventarisering forutsetter at brukeren utfører omfattende datainnsamling først, før verdien av registeret blir synlig. For mange husholdninger er denne startkostnaden for høy, og informasjonen forfaller dersom registeret krever kontinuerlig manuell vedlikehold.

**Produktløfte:** Brukeren skal kunne gjøre en liten handling nå, få nytte av den med én gang, og berike informasjonen når det blir relevant — uten å registrere de samme opplysningene på nytt.

## 2. Fire produktprinsipper

### P1 — Capture first. Enrich progressively. Ask only what matters.

PRP prioriterer en fullført, enkel registrering fremfor et omfattende skjema. Manglende data er lovlig. Detaljer kan legges til senere.

- En ny fysisk ressurs skal i enkelttilfellet kunne registreres med **navn i en eksisterende plassering**, mens øvrige verdier bruker veldefinerte standarder.
- Relevant kontekst (for eksempel valgt container) gjenbrukes i samme registreringsøkt.
- Avanserte felter, som tagger, tilstand, serienummer og fremtidig størrelse/fasong, vises ved behov.
- Systemet skal skille mellom *ikke angitt*, *estimert*, *foreslått* og *bekreftet*; ukjent skal aldri fremstilles som kjent.

**Anti-mønster:** Brukeren må angi fasong, presise dimensjoner eller kategori for å få lagret en gjenstand.

### P2 — Capture through action. Reuse across domains.

PRP skal kunne lære av aktiviteter brukeren allerede utfører. Én observasjon kan være relevant for flere domener uten å bli registrert flere ganger.

- Et fremtidig kjøp kan bidra til handleliste, anskaffelse, eiendeler, matbeholdning og økonomi.
- Domener gjenbruker normaliserte fakta eller godkjente endringer, ikke hverandres råskjemaer eller direkte databasetabeller.
- En skanning er en *observasjon*, ikke nødvendigvis et *bekreftet kjøp*; en ordre er ikke nødvendigvis levert.
- Dobbeltregistrering må håndteres før automatiske importer tas i bruk.

**Anti-mønster:** En vare opprettes flere ganger fordi den forekommer i både handleliste, ordrebekreftelse og kvittering.

### P3 — Maintain through use.

Ressursregisteret skal vedlikeholdes gjennom hendelser i ressursenes livsløp, ikke bare separate vedlikeholdsøkter.

- Opprettelse, flytting og redigering skal reflekteres i registeret og være sporbare.
- Fremtidige hendelser som anskaffet, konsumert, lånt bort og avhendet skal kunne videreutvikle registeret.
- Systemet må håndtere feil, korreksjoner og avvik uten å skrive om append-only hendelseshistorikk.
- Beholdningsnivåer og plassering kan være usikre; grensesnittet må vise forskjellen mellom forventning og bekreftet observasjon.

**Anti-mønster:** Innkjøp registreres automatisk, men forbruk og avhending blir aldri fanget opp, slik at beholdningen fremstår presis når den ikke er det.

### P4 — Integrate where users already are.

PRP skal på sikt kunne bruke informasjon fra eksisterende tjenester og arbeidsflyter fremfor å tvinge brukeren over i PRP for enhver aktivitet.

- Aktuelle kilder: e-postkvitteringer, filimport, strekkodeoppslag, nettbutikkordrer og relevante tredjepartsapplikasjoner.
- Integrasjoner er valgfri funksjonalitet og skal respektere brukerens autorisasjon og datakontroll.
- Offisiell, dokumentert tilgang prioriteres; tilgjengelighet til for eksempel Oda- eller butikkapper er en uavklart ekstern avhengighet.
- PRP må kunne fungere uten leverandørintegrasjoner, og ingen enkelt kilde skal være en forutsetning for lokal registrering.

**Anti-mønster:** Å bygge et generisk pluginrammeverk før vi har validert registreringsreisen eller tilgang til de konkrete datakildene.

### 2.5 Konsistent UX-kontrakt på tvers av moduler (`UX-1`–`UX-4`)

Alle moduler i PRP (Lager/Containere, Oppgaver/KCS, og fremtidig innkjøp/restock) skal dele det samme interaksjonsmønsteret slik at brukeren aldri må gjette hvordan ting opprettes eller redigeres:

- **`UX-1` (Progressiv registrering — `P1`):** Alle opprettelsesflyter skal støtte 1-felts Hurtigregistrering (`Enter`) **og** ha en umiddelbart tilgjengelig knapp/utvidelse for flere detaljer (*«+ Detaljer»* / *«Advanced properties»*) i samme arbeidsflyt.
- **`UX-2` (Dobbelttilgang til redigering):** Alle rader og kort (`Container`, `Item`, `TaskInstance`, `TaskDefinition`) skal åpne sitt redigeringsvindu både ved **dobbeltklikk** (`onDoubleClick`) og via en eksplisitt **`Edit` / `Rediger`-knapp** (som stopper klikk-forplantning), med en diskret hjelpetekst i visningen.
- **`UX-3` (Modal- og tastaturlikhet):** Alle modaler skal lukkes med `Escape`, auto-fokusere hovedfeltet ved åpning og beskytte mot dobbeltinnsending.
- **`UX-4` (Enkeltklikk vs. dobbeltklikk):** Enkeltklikk velger eller filtrerer kontekst; dobbeltklikk åpner egenskapsvinduet.

## 3. Prioritering: nyttig datadekning fremfor maks metadata per objekt

Det er en **produkt-hypotese**, ikke en etablert sannhet, at en enklere ressursoversikt med bredere dekning ofte er mer nyttig enn svært detaljert informasjon om få gjenstander. Vi må måle gjenfinnbarhet, datakvalitet og faktisk vedlikehold, ikke bare antall opprettede rader.

Spørsmålet for enhver foreslått input skal være: **Hva kan brukeren gjøre bedre når vi har denne informasjonen, og er denne nytten verdt registreringskostnaden?**

## 4. Første utviklingsfokus — Local Capture

Brukerreise: «Jeg står i boden, har valgt en hylle eller eske og vil registrere mange gjenstander uten å gjenta plasseringen eller åpne et stort skjema hver gang.»

**Første inkrement:**

1. Enkel opprettelse med navn, standard `quantity=1`, `unit=pcs` og `status=AVAILABLE` når brukeren ikke angir annet.
2. Tydelig aktiv plassering med støtte for flere registreringer i samme plassering.
3. Handlingsvalgene **Lagre og avslutt** og **Lagre og registrer neste** (eller tilsvarende), med enkel tastaturbetjening.
4. Valgfrie detaljer som kan åpnes uten å blokkere enkle registreringer.
5. Bekreftelse, feilhåndtering og oppdatering av oversikten etter lagring.

**Ikke inkludert nå:** Strekkodeskanning, kamera/AI, leverandørintegrasjoner, pris/kvittering, shopping, generisk pluginrammeverk eller persistente størrelses-/fasongmodeller.

## 5. Brukerreiser som skal informere fremtidig utvikling

- **Organiserer hjemmet:** Rom → hylle → eske → gjenstand; gjenfinner senere riktig objekt.
- **Handler:** Planlagt → plukket → kjøpt → levert → antatt/registrert plassering, med tydelige hendelsesgrenser.
- **Mottar varer:** Ordre og kvitteringer gir mulige nye ressurser; samme varelinje importeres ikke to ganger.
- **Forbruker eller avhender:** Registreringen blir korrigert når beholdningen endres (inkl. automatisk trekk av forbruksmateriell når vedlikeholds- eller husarbeidsoppgaver fullføres).
- **Utfører vedlikehold og husarbeid (KCS):** Oppretter en oppgave med kun tittel (`DRAFT`), utfører kjedede steg (f.eks. klesvask → oppheng → bretting), dokumenterer fallgruver og faktisk tid underveis ved fullføring (`VERIFIED`), og tjener rettferdige poeng i en uforanderlig logg.
- **Beriker:** Et grovt størrelsesanslag kan senere suppleres med målt bredde/høyde/dybde og kilde.

Dette er scenarioer og hypoteser, ikke leveranseforpliktelser.

## 6. Avklaringer og produktmålinger

Før lokale UX-endringer fastlåses, sammenlikn eksisterende flyt med hurtigregistrering på en realistisk oppgave, for eksempel 20 gjenstander i én container.

| Måling | Spørsmål | Foreløpig status |
|---|---|---|
| Tid per registrering | Ble faktisk samlet arbeidsmengde redusert? | Baseline må måles |
| Ferdigføringsrate | Hvor mange gjenstander ble registrert? | Hypotese |
| Riktig plassering | Havnet de i riktig Space/container? | Verifiseres |
| Gjenfinnbarhet | Kan brukeren finne dem igjen senere? | Verifiseres |
| Datakvalitet | Er navn, antall og status korrekte nok til bruk? | Verifiseres |
| Vedlikehold | Blir opplysningene faktisk oppdatert over tid? | Krever senere test |

Unngå å behandle vilkårlige mål, som «5 sekunder per objekt», som dokumenterte suksesskriterier før det finnes en baseline.

## 7. Prosjektforankring

I `v0.1.0-rc.1`-grunnmuren finnes Space-isolerte ressurser, et containerhierarki, Item-CRUD, søk og append-only audit-hendelser. Videre er følgende levert og verifisert i kodebasen (`147` beståtte backend-tester):
- **Quick Capture & Sprint 1:** Hurtigregistrering i valgt container (`PRP-CAP-001`, `AddItemModal.tsx`, `tests/test_quick_capture.py`), progressiv berikelse (`PRP-CAP-002`), full livssyklus i bruk (`PRP-CAP-014`), batch-innliming (`PRP-CAP-018`), automatiske kategori-ikoner (`PRP-CAP-023A`) og klikkbare KCS-/dokumentasjonslenker (`PRP-CAP-024A`).
- **Sprint 2 — Oppgave-, Kunnskaps- (KCS), Kjede- og Belønningssystem (`PRP-CAP-025`–`PRP-CAP-029`):** Hurtigregistrering av oppgaver (`DRAFT`), innebygd KCS-forbedring ved fullføring (`TaskCompletionModal.tsx`), `FIXED`/`FLOATING`/`TRIGGER`-gjentakelse, DAG-validerte oppgavekjeder (`TaskBoardView.tsx`), rettferdig fordeling med uforanderlig `RewardLedger`, samt direkte ressurskobling som automatisk trekker brukt forbruksmateriell fra `Item.quantity`.

Den eksisterende Home Assistant-importen er fortsatt et avgrenset spesialtilfelle, **ikke** et generelt integrasjonsrammeverk. Nye funksjoner skal gjenbruke den etablerte `space_id`-isolasjonen, autorisasjonen, API-ene og eventreglene. Se [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md), [ADR-0002](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md), [Task System Spec](spesifikasjon_og_backlog_task_system.md) og [Future Capability Backlog](FUTURE_CAPABILITY_BACKLOG.md).

---

**Prinsipp for videre produktbeslutninger:** Beskriv ønsket brukerresultat og observasjonen som kan falsifisere hypotesen før en bestemt UI-løsning (slider, galleri, skanner) gjøres til krav.
