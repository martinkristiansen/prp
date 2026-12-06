# PRP — Videre produktvisjon: Food & Economy

**Produkt:** Personal Resource Planner (PRP)  
**Dokumenttype:** Revidert produkt- og mulighetsutredning (forankret i kodebase, ADR-0001 og ADR-0002)  
**Status:** Revidert retning — oppdatert etter kritisk arkitektur- og risikogjennomgang  
**Dato:** 2026-11-30 *(statusnotater oppdatert 2026-12-03 etter leveranse av EPIC 4–5 og EPIC UX-1/UX-2)*  
**Grunnlag og referanser:**
- [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) (`P1`–`P4`, `UX-1`–`UX-4`)
- [Backlog](BACKLOG.md) (`PRP-CAP-005`, `013`, `020`, `021`, `030`–`032`, `035`–`037`)
- [Future Vision: The Learning Household](FUTURE_VISION_THE_LEARNING_HOUSEHOLD.md) *(utforskende langsiktig visjonskonsept — ikke godkjent for implementering)*
- [ADR-0001 — Defer General Integration Framework](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)
- [ADR-0002 — Stage Unified Slot & Containment Architecture](adr/ADR-0002-STAGE-SLOT-AND-CONTAINMENT-ARCHITECTURE.md)
- [PRP System Architecture & Rules](../.antigravity/rules.md)

---

Introduksjonen av mat og økonomi bør benyttes til å løfte produktvisjonen for PRP som helhet, fremfor å betrakte dem som to nye, isolerte applikasjoner.

Eksisterende [PRODUCT_VISION_AND_PRINCIPLES.md](PRODUCT_VISION_AND_PRINCIPLES.md), datamodellen og backloggen viser at produktprinsippene (`P1`–`P4`) er godt egnet for begge disse domenene. Dokumentasjonen omtaler allerede et fremtidig kjøp som en hendelse som kan bidra til handleliste, anskaffelse, eiendeler, matbeholdning og økonomi.

Det er nettopp dette samspillet — kombinert med klare domenegrenser og realistiske vedlikeholdskrav — som danner grunnlaget for neste fase av PRP.

---

## 1. Den overordnede produktvisjonen

PRP skal hjelpe mennesker med å forstå, organisere, anvende og planlegge ressursene de disponerer, med minst mulig administrativt arbeid.

Med fire moduler begynner produktet å få en interessant helhet.

**Foreslått konseptuell produktarkitektur:** Fire domener med felles fundament, men selvstendig forretningslogikk.

| Domene | Ressurs | Primær verdi |
|---|---|---|
| **Assets** | Fysiske eiendeler | Oversikt og tilgjengelighet |
| **Tasks & KCS** | Tid, arbeid og kunnskap | Gjennomføring og læring |
| **Food** | Matvarer og ernæring | Forbruk og måltidsplanlegging |
| **Economy** | Penger og forpliktelser | Prioritering og økonomisk handlingsrom |

På sikt kan PRP bevege seg fra å være et **System of Record**, som beskriver hva man har, til også å være et **System of Planning**, som hjelper brukeren med å beslutte hva man skal gjøre med det man har.

---

## 2. Food – mat, ernæring og måltidsplanlegging

### Produktvisjon

Food-modulen skal hjelpe brukeren med å få mest mulig verdi ut av tilgjengelige matvarer, planlegge måltider og innkjøp, redusere matsvinn og forstå eget kosthold.

Modulen skal være nyttig selv om brukeren ikke registrerer alle matvarer eller hvert eneste måltid.

Seks primære funksjonsområder:

- **Food Inventory:** Oversikt over kjøleskap, fryser, kjøkkenskap og tørrvarer. Mengder, holdbarhet, åpnet emballasje og tilgjengelighet.
- **Recipes & Knowledge:** Personlig oppskriftsbibliotek med ingredienser, alternativer, porsjoner, fremgangsmåter, erfaringer og utstyrsbehov.
- **Meal Planning:** Planlegge måltider basert på tilgjengelige ingredienser, tid, preferanser, kosthold og budsjett.
- **Shopping & Restock:** Handlelister basert på planlagte måltider, manglende ingredienser og ønsket minimumsbeholdning.
- **Nutrition & Dietary Profiles:** Oversikt over kosthold, næringsinnhold, allergener, preferanser og individuelle mål.
- **Food Lifecycle & Waste:** Bruk av rester, prioritering av mat som nærmer seg utløpsdato, registrering av forbruk og matsvinn.

### 2.1 Matvarer er allerede fysiske ressurser

Vi bør ikke opprette et separat fysisk inventarsystem for mat.

PRP har allerede `Container`, `Item`, `quantity`, `unit`, metadata, livssyklus og hendelser. Food-modulen bør gjenbruke dette fundamentet gjennom etablerte ressursoperasjoner.

Eksempel på eksisterende containerhierarki med matvarer:

```text
Hjem
└── Kjøkken
    ├── Kjøleskap
    │   ├── Melk (1 liter)
    │   ├── Egg (6 stk.)
    │   └── Gulrøtter (500 g)
    ├── Fryser
    │   ├── Kjøttdeig (400 g)
    │   └── Grønnsaker (750 g)
    └── Tørrvareskap
        ├── Ris (1 kg)
        └── Pasta (500 g)
```

Food-modulen tilfører egenskaper og funksjonalitet som er spesifikke for matvarer:

| Egenskap | Eksempel |
|---|---|
| Food type | Meieriprodukt |
| Product | Tine lettmelk |
| Quantity | 1 |
| Unit | Liter |
| Perishable | Ja |
| Opened | Ja |
| Best before | 05.12.2026 |
| Allergens | Melk |
| Nutritional information | Per 100 ml |
| Acquisition cost | 23 kr |
| Preferred location | Kjøleskap |
| Restock threshold | 0,5 liter |

Alle disse egenskapene skal være valgfrie. Man skal fremdeles kunne registrere «Melk» og trykke `Enter` i tråd med `P1` og `UX-1`.

#### Skille mellom ingrediens, produkt og fysisk beholdning

Dette er et viktig arkitekturvalg som Food-modulen introduserer:

| Konsept | Eksempel |
|---|---|
| Ingredient | Melk |
| Product | Tine Lettmelk 1 % |
| Inventory item / lot | Én bestemt kartong i kjøleskapet |
| Recipe requirement | 300 ml melk |
| Shopping requirement | Kjøp 1 liter melk |

En oppskrift behøver vanligvis ikke et bestemt merke. Samtidig kan to kartonger med samme produkt ha forskjellige utløpsdatoer og plasseringer.

PRP bør derfor kunne forstå relasjonen mellom et generisk behov, et konkret produkt og en fysisk forekomst, uten at brukeren trenger å administrere disse som tre separate registre.

#### Nødvendige tilpasninger mot dagens kodebase

En gjennomgang mot eksisterende datamodell (`app/models.py`) og servicelag (`app/services/task_service.py`) viser fire konkrete begrensninger som må løses før Food kan bygge på `Item`:

1. **Multi-lot og støyseparering i søk og visning:** *(Levert i EPIC 4)* `Item.domain` (`ASSET | CONSUMABLE | FOOD`), `GET /api/spaces/<space_id>/items/search` (`domain` / `exclude_domain`) og `Lager & Bokser` skiller varige eiendeler («Multimeter») fra flyktige matvarer («Gulrøtter 500 g») slik at dagligvarebeholdning ikke forringer «Find My Stuff»-opplevelsen.
2. **Enhetsnormalisering ved forbruk:** *(Levert i EPIC 3 & EPIC 4)* Grunnleggende enhetsnormalisering (`app/services/unit_service.py` for masse/volum/antall) og ren `Decimal`-presisjon på `Item.quantity` ble levert i EPIC 3; i EPIC 4 er `_deduct_consumable_resources`, `consume_food`, `register_food_waste` og multi-lot aggregert restock-sjekk koblet fullt til `unit_service` slik at f.eks. `300 ml` trekkes presist fra `1 l` melk på tvers av lotter. Videre porsjonsskalering for oppskrifter ferdigstilles i EPIC 5.
3. **Generisk ressursoppslag i stedet for hardkoblet `items.id`:** *(Levert i EPIC 4)* `TaskResourceRequirement` støtter nå valgfritt generisk oppslag via `template_id` og `ingredient_key` + `unit` (`resource_id` er gjort valgfri i `007_food_inventory_lifecycle`), og løses deterministisk med FEFO (*First Expired, First Out*) over tilgjengelige lotter via `food_service` og `task_service`.
4. **Katalogharmonisering og gjenbruk av eksisterende backlog:** *(Levert i EPIC 4)* `Item.template_id` og `ProcurementItem.template_id` harmoniserer generisk ingrediens/produkt med `ItemTemplate` (`PRP-CAP-021`) og `ingredient_key`, og `lifecycle_service` (`PRP-CAP-020`) leverer felles proaktiv varsling for utløp (`expiry_date`), garanti (`warranty_until`) og service (`next_service_date`) på tvers av `ASSET`, `CONSUMABLE` og `FOOD`.

### 2.2 Fra «nøyaktig beholdning» til «nyttig beholdning»

Den største utfordringen med Food-modulen vil være datavedlikehold, ikke teknisk implementasjon.

En bruker vil sannsynligvis ikke registrere hver gang vedkommende tar to skiver ost eller heller melk i kaffen.

Det bør derfor støttes flere nivåer av presisjon:

| Vare | Presisjonsnivå | Visning / tilstand |
|---|---|---|
| **Melk** | Bekreftet mengde | 750 ml – oppdatert ved siste registrering |
| **Ost** | Estimert mengde | Omtrent 40 % igjen |
| **Hvetemel** | Kun tilgjengelighet | Har på lager |
| **Egg** | Ubekreftet beholdning | Bør kontrolleres |

En slik modell vil kunne gi verdi uten å forutsette perfekt registreringsdisiplin.

Systemet kan også be om bekreftelse på tidspunktet informasjonen faktisk blir relevant, for eksempel når egg inngår i morgendagens planlagte middag. Dette følger direkte av prinsippet *Ask only what matters* (`P1`).

### 2.3 Oppskrifter som kunnskap og arbeidsprosesser

Det eksisterende Tasks & KCS-systemet gir et betydelig forsprang.

En oppskrift har mange av de samme egenskapene som en `TaskDefinition`:

| Oppskrift | Eksisterende PRP-konsept |
|---|---|
| Ingredienser | Resource Requirements (`TaskResourceRequirement`) |
| Kjøkkenutstyr | Non-consumable Resources (`is_consumable=False`) |
| Fremgangsmåte | KCS Checklist (`knowledge_content.steps`) |
| Tilberedningstid | Estimated Duration (`estimated_minutes`) |
| Faktisk tidsbruk | Execution History (`TaskInstance.actual_minutes`) |
| Personlige erfaringer | Knowledge Improvement (`KCSCompletionUpdates`) |
| Forberedelser | Task Chaining (`TaskFollowUpRule`) |
| Gjennomført matlaging | Task Completion |

En oppskrift kan dermed være både et informasjonsobjekt og en gjennomførbar arbeidsprosess.

Eksempel — **Hjemmelaget pizza:**
- Lag pizzadeig.
- La deigen heve.
- Forbered topping.
- Stek pizza.
- Pakk og oppbevar eventuelle rester.

Gjennom bruk kan PRP lære at oppskriften vanligvis tar lengre tid enn forventet, at brukeren foretrekker andre mengder, eller at fremgangsmåten bør justeres.

`Recipe` bør likevel ikke implementeres som en subtype av `TaskDefinition`. Oppskrifter har egne domenebehov knyttet til næringsinnhold, porsjonsskalering og ingrediensalternativer. Det er bedre at oppskrifter kan generere eller kobles til oppgaver.

**Avgrensning mot `RewardLedger`:** Dersom matlaging eller handling utføres via en koblet oppgave, kan fullføringen naturlig gi poeng i eksisterende append-only `RewardLedger`. Poeng skal imidlertid aldri blandes sammen med monetære beløp i Economy.

### 2.4 Intelligent måltidsplanlegging

Brukeren behøver ikke nødvendigvis velge hva vedkommende skal spise, men kan beskrive hvilke betingelser måltidsplanen bør tilfredsstille:

| Constraint | Type |
|---|---|
| Ingen peanøtter | Hard |
| Maksimalt 30 minutter på hverdager | Hard eller soft |
| Bruk varer som snart går ut på dato | Soft |
| Middagsbudsjett på 700 kr per uke | Hard eller soft |
| Fisk to ganger i uken | Soft |
| Minst mulig oppvask | Soft |
| Varierte måltider | Soft |
| Gjenbruk ingredienser på tvers av måltider | Soft |

#### Illustrativt scenario (fiktiv beholdning og kostnadsestimater)

| Dag | Måltid | Begrunnelse | Estimert kostnad |
|---|---|---|---|
| Mandag | **Kyllingwok med ris** | Bruker ferske grønnsaker | 45 kr |
| Tirsdag | **Pasta bolognese** | Kjøttdeig fra fryseren | 35 kr |
| Onsdag | **Wraps med rester** | Gjenbruker mandagens kylling | 25 kr |
| Torsdag | **Ovnsbakt laks** | Variasjon i kostholdet | 65 kr |
| Fredag | **Hjemmelaget pizza** | Bruker rester av ost | 50 kr |
| **Sum** | | **Estimert ingredienskostnad** | **220 kr** |

Systemet bør ikke bare finne oppskrifter som passer tilgjengelige ingredienser, men også kunne optimalisere på tvers av flere dager — for eksempel foreslå to måltider som bruker samme pakke med tortillas. Dette kan på sikt bli et generelt mønster i PRP: **Planlegging under begrensede ressurser.**

**Pragmatisk oppstart før CSP:** En full *Constraint Satisfaction Problem* (CSP)-solver er data-sulten og krever høy datatetthet (tid, pris, allergener, kategori, oppvask, porsjoner) på et stort antall oppskrifter før resultatene blir gode. I første leveranse (EPIC 5) bør planleggingen derfor starte med **enkel regelbasert filtrering og rangering** (ekskluder harde allergener → prioriter varer nær utløpsdato → vis estimert manglende innkjøpskostnad), noe som gir høy verdi også med 5–15 personlige oppskrifter og ufullstendig metadata. En full CSP-solver utsettes til EPIC 7 og innføres kun dersom datagrunnlaget dokumenterer behovet.

**Hard sikkerhetsinvariant for allergener:** Ukjent informasjon skal alltid behandles som *ukjent*, aldri som *bekreftet trygg*. En planleggings- eller anbefalingsalgoritme kan aldri garantere at et måltid er allergisikkert uten tilstrekkelig, verifisert produktinformasjon.

### 2.5 Kosthold uten tradisjonell kaloritelling

Kostholdsregistrering bør være valgfritt og gradvis:

| Nivå | Registrering | Verdi |
|---|---|---|
| 0 | Ingen | Bruk Food som inventar |
| 1 | Registrere måltid | Måltidshistorikk |
| 2 | Registrere oppskrift | Estimert næringsinnhold |
| 3 | Registrere porsjon | Personlig kostholdsoversikt |
| 4 | Registrere faktiske mengder | Mer detaljert ernæringsanalyse |

Når en oppskrift markeres som gjennomført, kan systemet allerede vite omtrent hva som er tilberedt. Men tilberedt mat er ikke nødvendigvis konsumert mat. Måltider kan deles mellom personer, spises senere eller delvis kastes. Det bør derfor være en tydelig hendelsesgrense mellom matlaging og personlig matinntak.

Kosthold handler dessuten om mer enn kalorier:
- Variasjon og sammensetning av kosthold.
- Allergier og intoleranser.
- Matpreferanser og mat man ønsker å unngå.
- Proteiner, fett, karbohydrater og fiber.
- Individuelle mål.
- Måltidsrytme og historikk.

Individuelle kostholdsprofiler legges på **personnivå** (`PRIVATE` innenfor `Space`), mens matbeholdningen normalt er delt på **Space-nivå**.

---

## 3. Economy – personlig ressursøkonomi

Det er spesielt viktig å ikke automatisk utvikle en tradisjonell budsjett- og kontoføringsapplikasjon.

De fleste økonomisystemer tar utgangspunkt i transaksjoner som allerede har skjedd (*hvor mye kom inn, hvor mye gikk ut, hvilke kategorier?*). PRP har muligheten til å kontekstualisere økonomien ved hjelp av de andre modulene:

**Hva trenger jeg penger til, hva disponerer jeg allerede, og hvilke fremtidige behov kan jeg forutse?**

### 3.1 Foreslått produktvisjon

Economy-modulen skal hjelpe brukeren med å forstå sitt økonomiske handlingsrom, planlegge bruken av penger, synliggjøre fremtidige forpliktelser og forstå sammenhengen mellom økonomisk forbruk og andre ressurser.

Den skal være nyttig uten at brukeren må gi tilgang til bankkontoer eller registrere alle transaksjoner.

### 3.2 Mulige funksjonsområder

| Funksjonsområde | Beskrivelse |
|---|---|
| Accounts | Kontoer, kontanter og tilgjengelige midler |
| Transactions | Inntekter, utgifter og overføringer |
| Budgeting | Planlagt ressursallokering |
| Commitments | Faste og fremtidige betalingsforpliktelser |
| Cash Flow | Forventet økonomisk utvikling over tid |
| Financial Goals | Sparemål og planlagte anskaffelser |
| Purchase Planning | Ønsker, behov og innkjøpsbeslutninger |
| Asset Economics | Anskaffelseskostnader, vedlikehold og eierkostnader (TCO) |
| Household Economy | Delte utgifter og individuell fordeling |
| Scenario Planning | Alternative økonomiske fremtidsscenarioer |

**Prioritert innsteg uten bankintegrasjon:** I motsetning til Assets og Food har løpende kontant-/disponibilitetsberegning en *asymmetrisk sannhetsfelle* (se 3.2A). Derfor bør Economy i første fase (EPIC 6) lede med **Faste forpliktelser (B)**, **Total Cost of Ownership (C)** og **Anskaffelsesplanlegging (D)** — områder med lav endringsfrekvens der PRP gir unik verdi uten daglig manuell bokføring.

#### A. Økonomisk handlingsrom (med tidsstemplede saldobilder)

Et sentralt spørsmål er: *Hvor mye penger kan jeg disponere akkurat nå, gitt de forpliktelsene og behovene jeg kjenner til?*

Konseptskisse (fiktive tall):

```text
Mitt økonomiske handlingsrom
Tilgjengelige penger (bekreftet for 2 dager siden)   ...
− Forpliktelser før neste inntekt                    ...
− Planlagte nødvendige innkjøp                       ...
− Reservert buffer                                   ...
= Estimert disponibelt handlingsrom                5 000 kr
```

**Risiko — den asymmetriske sannhetsfellen:** `Handlingsrom = Tilgjengelige penger − Forpliktelser − Planlagte innkjøp − Buffer` er en subtraksjonsregning der glemte eller uregistrerte hverdagsutgifter gjør at tallet blir **systematisk for høyt (falskt trygt)**. Uten bankimport vil en beregnet kontosaldo raskt drive ut av synk ved vanlig kortbruk.

For å unngå falsk trygghet skal tilgjengelige midler i PRP uten bankintegrasjon alltid modelleres som et **eksplisitt manuelt saldobilde med ferskhetsstempel** (*«Saldo bekreftet for X dager siden – oppdater nå»*), og beregningen skal tydelig markere at den kun omfatter registrerte forpliktelser og planlagte kjøp.

#### B. Fremtidige forpliktelser

PRP kan modellere utgifter som fremtidige hendelser:

| Forpliktelse | Frekvens | Beløp |
|---|---|---|
| Internett | Månedlig | 799 kr |
| Forsikring | Månedlig | 1 500 kr |
| Strøm | Månedlig, variabelt | Estimert 1 200 kr |
| Programvareabonnement | Årlig | 1 200 kr |
| Bilservice | Årlig | Estimert 5 000 kr |
| Utskifting av utstyr | Om 18 måneder | Estimert 4 000 kr |

Det eksisterende gjentakelsessystemet i Tasks (`RecurrenceRule`) kan være relevant som inspirasjon for varsling og oppfølging. En økonomisk forpliktelse bør likevel **ikke** være det samme som en oppgave: en betaling kan gjennomføres automatisk uten at brukeren gjør noe, og en oppgave kan fullføres uten at betalingen har skjedd.

#### C. Total Cost of Ownership – TCO

Her kan PRP skille seg tydelig fra tradisjonelle privatøkonomiske verktøy ved å knytte fysiske eiendeler til økonomiske hendelser gjennom hele livssyklusen:

- **Eksempel: Gaming-PC**
  - Anskaffelse: `15 000 kr`
  - Oppgraderinger: `3 500 kr`
  - Strøm (estimert): `1 800 kr`
  - Vedlikehold: `550 kr`
  - **Akkumulerte kostnader:** `20 850 kr`
  - Estimert salgsverdi i dag: `8 000 kr`
  - **Netto kostnad ved salg til estimert verdi:** `12 850 kr`

Dette kan anvendes på bil, bolig, datamaskiner, verktøy, hvitevarer, hobbyutstyr og andre ressurser, slik at brukeren forstår både innkjøps- og eierkostnad.

#### D. Anskaffelsesplanlegging

Et alternativ til en tradisjonell ønskeliste er å la PRP registrere et fremtidig ressursbehov, for eksempel *«Jeg trenger en ny fryser»*, og koble det til:

| Perspektiv | Informasjon |
|---|---|
| Assets | Hvilken fryser har jeg allerede? |
| Physical constraints | Hvilken størrelse har jeg plass til? |
| Food | Hvor mye frysekapasitet trenger jeg? |
| Tasks | Må gammel fryser repareres eller fjernes? |
| Economy | Hva er tilgjengelig budsjett? |
| Market | Hvilke alternativer finnes? |
| Lifecycle | Hva kan eksisterende fryser selges for? |

#### E. Scenario Planning

Economy kan benyttes som en sandkasse for hypotetiske beslutninger:
- *Hva om jeg reduserer matbudsjettet med 1 000 kr per måned?*
- *Hva om jeg selger utstyr jeg ikke lenger bruker?*
- *Hva om jeg utsetter en planlagt anskaffelse i tre måneder?*
- *Hva om jeg får en uventet reparasjonskostnad?*
- *Hva om jeg erstatter en ressurs med en billigere løsning?*

Slike scenarioer skal være helt adskilt fra faktiske transaksjoner og må aldri endre reell beholdning eller registrert økonomisk tilstand. Scenario Planning prioriteres fremfor investerings-, skatte- eller porteføljeverktøy.

**Valuta og delte husholdningsutgifter:** Valuta (`currency`, f.eks. default `NOK`) bør ligge eksplisitt på kontoer og transaksjoner fra første dag. For husholdninger i samme `Space` må delte utgifter kunne fordeles eller markeres uten at samme kjøp telles dobbelt i privatøkonomi og fellesoversikt.

---

## 4. Shopping & Procurement – bindeleddet mellom modulene

Én funksjonalitet fortjener særskilt oppmerksomhet før Food og Economy utvikles videre: **anskaffelse av ressurser**.

Handlelisten (`PRP-CAP-005`) og automatisk restock ved oppgaveforbruk (`PRP-CAP-032`) er nå levert i kodebasen som del av **EPIC 3** (`ProcurementItem` / `ShoppingTrip`, migrasjon `005_procurement_restock`, se [BACKLOG.md](BACKLOG.md)).

Shopping & Procurement bør bygges som en felles, tverrgående capability fremfor å gjøre handlelisten til en eksklusiv del av Food. En handleliste kan inneholde melk, skruer, vaskemiddel, en ny skjerm eller reservedeler til bilen — den underliggende prosessen er i stor grad den samme.

### Eksempel på én sammenhengende brukerreise

| Steg | Handling | Berørte moduler |
|---|---|---|
| 1 | Planlegger taco på fredag | Food |
| 2 | PRP kontrollerer ingrediensbehov | Food, Assets |
| 3 | Manglende ingredienser legges på handlelisten | Procurement |
| 4 | Estimert innkjøpskostnad beregnes | Economy |
| 5 | Brukeren handler og bekrefter kjøpet | Procurement |
| 6 | Faktisk kostnad registreres | Economy |
| 7 | Varene mottas og plasseres i kjøleskapet | Assets, Food |
| 8 | Brukeren lager taco | Tasks, KCS |
| 9 | Ingredienser trekkes fra beholdningen | Assets, Food |
| 10 | Rester registreres som tilgjengelig mat | Food |
| 11 | Spiste porsjoner bekreftes, dersom ønskelig | Nutrition |
| 12 | Erfaringer med oppskriften registreres | KCS |

### 4.1 Steg-komprimering og mobil-først-ergonomi

Selv om stegene 1–12 illustrerer dataflyten på tvers av moduler, representerer de **fem separate tidspunkter** der brukeren må frem med appen (planlegging, i butikken, utpakking, etter matlaging, etter måltid). Erfaring viser at beholdningskvaliteten oftest bryter sammen ved utpakking og etter middag.

For at *Capture through action* (`P2`) og *Maintain through use* (`P3`) skal fungere i hverdagen, stiller Procurement og Food følgende UX-krav:

1. **Makrobevegelser (1-klikks steg-komprimering):**
   - *«Fullfør handletur»* skal i én samlet handling kunne bekrefte avkryssede varer, registrere valgfri total kvitteringssum og automatisk plassere varer i deres `preferred_location` (f.eks. Kjøleskap/Tørrvareskap) uten at brukeren må plassere én og én vare manuelt.
   - *«Fullfør middag»* skal samtidig trekke antatte ingredienser og gi et valgfritt hurtigvalg for rester.
2. **Mobil-først-ergonomi i butikk og på kjøkken:** Opprinnelig var [App.tsx](../frontend/src/App.tsx) primært desktop-orientert. I EPIC 3 ble `ProcurementView` levert med mobil bunnavigasjon og enhåndsvennlig handletur, men høy toleranse for ustabil mobildekning inne i butikker og ytterligere kjøkkenergonomi er fortsatt viktige fokusområder gjennom Discovery Gate 1 og EPIC 4.

---

## 5. Et nytt perspektiv på ressursmodellen

Konseptuelt er det nyttig å skille mellom fire overordnede informasjonsområder i PRP:

- **Resources:** *Hva disponerer jeg?* (Eiendeler, matvarer, penger, tid og kapasitet.)
- **Intentions:** *Hva ønsker eller trenger jeg?* (Oppgaver, måltidsplaner, innkjøp, mål og budsjetter.)
- **Events:** *Hva har faktisk skjedd?* (Kjøp, forbruk, betaling, flytting, utførelse og avhending.)
- **Knowledge:** *Hva vet jeg?* (Oppskrifter, erfaringer, regler, preferanser og fremgangsmåter.)

Dette er ment som en konseptuell modell, ikke et forslag om å opprette fire universelle databasetabeller eller refaktorere hele eksisterende kodebase.

Et vesentlig prinsipp blir å holde intensjoner og faktiske hendelser adskilt:

| Intensjon | Faktisk hendelse |
|---|---|
| Planlagt innkjøp | Gjennomført kjøp |
| Planlagt måltid | Tilberedt måltid |
| Tilberedt måltid | Konsumert måltid |
| Budsjettert utgift | Gjennomført betaling |
| Forventet inntekt | Mottatt inntekt |
| Planlagt oppgave | Fullført oppgave |
| Estimert beholdning | Bekreftet beholdning |

Dette skillet er avgjørende for at PRP skal kunne støtte fremtidig planlegging uten å forringe kvaliteten på eksisterende data.

---

## 6. Mulig fremtidig dashboard og navigasjonsskall

Over tid kan PRP gi brukeren en helhetlig situasjonsforståelse fremfor fire forskjellige dashboards som må sjekkes hver for seg.

Konseptskisse (*My PRP* — fiktive data):

- **Toppkort:** Handlingsrom (`5 000 kr` etter kjente forpliktelser) · Oppgaver (`3` planlagt i dag) · Måltider (`4 dager` planlagt fremover) · Innkjøp (`345 kr` estimert handleliste)
- **Dagens plan:** *Pasta bolognese* — alle nødvendige ingredienser antas tilgjengelige · 30 minutter · 2 porsjoner
- **Trenger oppmerksomhet:**
  - *Melk og kylling* — nærmer seg registrert holdbarhetsdato
  - *Internettabonnement* — 799 kr · forfaller om 3 dager
  - *Vedlikehold av vaskemaskin* — planlagt i morgen · utstyr tilgjengelig
  - *5 varer på handlelisten* — 2 varer fra måltidsplan · 3 fra restock

**Implikasjon for applikasjonsskallet:** [App.tsx](../frontend/src/App.tsx) startet med to desktop-orienterte faner (`Lager & Bokser` og `Oppgaver & KCS`), ble i EPIC 3–4 utvidet til `Handleliste` og `Mat & Holdbarhet`, og er i `EPIC UX-1` og `EPIC UX-2` oppgradert til fem primærfaner med **Hjem & I dag** (`TodayView`) først, tospråklig grensesnitt (`NO`/`EN`), `SpaceSwitcher` for tomme Spaces, og ergonomiske bunnskuffer på mobil uten å bryte `UX-1`–`UX-4`-kontrakten. Når PRP vokser videre til Economy (EPIC 6+), er navigasjonsstrukturen og den daglige startflaten allerede klargjort for det femte hoveddomenet.

---

## 7. Revidert utviklingsstrategi og roadmap

Utviklingen av Food og Economy bør **ikke** startes i full bredde samtidig.

Food er det mest naturlige domenet å introdusere først, fordi det utfordrer og videreutvikler eksisterende PRP-funksjonalitet uten å kreve en helt ny teknisk grunnmur — forutsatt at vi rydder opp i `inventory_service`-grensen og validerer brukerreisen med korte Discovery-gates underveis.

### Foreslått roadmap (retningsforslag — ikke sprintforpliktelse)

1. **EPIC 3 — Resource Acquisition & Restock** *(Levert i kodebasen (`PRP-CAP-005` & `PRP-CAP-032`) — Discovery Gate 1 gjenstår; Sprint 3-maler `PRP-CAP-021` & guidet plassering `PRP-CAP-013` også levert)*
   - Handleliste (`ProcurementItem` / `ShoppingTrip`) og restock-forslag fra oppgaveforbruk.
   - Skille mellom planlagt/foreslått, kjøpt og mottatt, med 1-klikks handletur og direkte mottak til container.
   - Valgfri estimert og faktisk kjøpspris.
   - **Levert kodebase-grunnmur:** Delt `inventory_service` (`app/services/inventory_service.py` i tråd med [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)), ren `Decimal` på `Item.quantity`, grunnleggende `unit_service`, mobil-først handleliste-UX, samt `ItemTemplate` (`domain`-felt for `ASSET | CONSUMABLE | FOOD` via `PRP-CAP-021`) og guidet plassering (`PRP-CAP-013`).
   - **→ Discovery Gate 1 (14 dagers driftstest):** Test Procurement & Restock i egen husholdning før Food-skjemaer utvides.

2. **EPIC 4 — Food Inventory & Lifecycle** *(Levert i kodebasen)*
   - Domeneklassifisering av varer og filtrering i søk/visning (`Item.domain`, `exclude_domain=FOOD` som standard i `Lager & Bokser` og `GlobalSearchModal`).
   - Mengder, enheter, åpnet-status og holdbarhet med felles varslingsmekanisme (`lifecycle_service`, `PRP-CAP-020`) for både utstyr og mat.
   - Generisk ingrediensidentitet og multi-lot FEFO-håndtering harmonisert med `ItemTemplate` (`PRP-CAP-021`) og `007_food_inventory_lifecycle`.
   - Alle fire presisjonsnivåer (`CONFIRMED`, `ESTIMATED`, `AVAILABLE_ONLY`, `UNCONFIRMED`), forbruk (`CONSUMED`), matsvinn (`FOOD_WASTED`) og hard allergen-invariant (`UNKNOWN` inntil verifisert).

3. **EPIC 5 — Food MVP: Recipes & Meal Planning** *(Levert i kodebasen (`PRP-CAP-034`, `008_recipes_meal_mvp`) — Discovery Gate 2 gjenstår)*
   - Oppskriftsbibliotek (`P1`), ingredienser (`template_id` / `ingredient_key`), matlagingsenheter (`ts`/`ss`/`dl`) og porsjonsskalering.
   - Regelbasert «Hva kan jeg lage?»-rangering (allergenfilter med hard `UNKNOWN` ≠ trygg-invariant + utløpsprioritering + beholdningsdekning) — før evt. CSP i EPIC 7.
   - Lettvekts måltidsplan (`MealPlanEntry`), idempotent 1-klikks handlelistebro (`source="MEAL_PLAN"`) og 1-klikks «Lag mat nå» med FEFO-trekk, rester og KCS-oppdatering.
   - Valgfri kobling til Tasks & KCS (uten subtyping av `TaskDefinition`).
   - **→ Discovery Gate 2 (14 dagers «From Inventory to Dinner»-test):** Valideres i egen husholdning etter EPIC 5 og danner grunnlag for justeringer i `EPIC UX-2`.

4. **EPIC UX-1 & EPIC UX-2 — UX & Interface Consolidation** *(Levert i kodebasen — 2026-12-02 / 2026-12-03)*
   - To dedikerte iterasjoner for brukervennlighet og grensesnitt på tvers av modulene: handlingsro på rader/kort (`PRP-UX-003`), samlet «Hjem & I dag»-startflate og 5-faners navigasjon (`PRP-UX-004`), tospråklig `NO`/`EN`-UI (`PRP-UX-006`), `SpaceSwitcher` + «Start fra scratch»-onboarding (`PRP-UX-007`), mobil-ergonomi/bunnskuffer + 1-trykks beholdningsbekreftelse (`PRP-UX-005`) og romisolert bildeopptak/datahygiene (`PRP-CAP-023B` / `PRP-CAP-022`) — levert før `Economy` introduseres.

5. **EPIC 6 — Economy Foundations** *(Neste planlagte domene-epic — etter `PRP-CAP-035` og Discovery Gate 1 & 2)*
   - **Arkitektur-forutsetning:** Innføre `Event`-synlighet (`SPACE` | `PRIVATE`) og `owner_user_id`-filtrering i `app/api/events.py` og `ActivityFeed`.
   - Faste økonomiske forpliktelser, anskaffelsesplanlegging og TCO koblet til `Item` (lav vedlikeholdsfriksjon).
   - Manuelt registrerte kontoer med eksplisitte, tidsstemplede saldobilder og enkelt handlingsrom.
   - Inntekter, utgifter og overføringer med eksplisitt `currency` og eksakte desimaler/minste valutaenhet.
   - Kobling til registrerte kjøp fra EPIC 3 (uten sammenblanding med `RewardLedger`).

6. **EPIC 7 — Intelligent Planning** *(Beslutningsstøtte på tvers av domener)*
   - Personlige kostholdsprofiler (`PRIVATE`) og frivillig næringsoversikt.
   - Constraint-basert måltidsplanlegging (CSP) — kun dersom regelbasert rangering møter påviste begrensninger og datatettheten i oppskriftsbasen er tilstrekkelig.
   - Kostnadsoptimalisering på tvers av måltider og handlelister.
   - Økonomiske scenarioer (isolert sandkasse).
   - Utvidet TCO og livssyklusanalyse.

7. **Future — External Integrations** *(Aktualiseres først når lokale arbeidsprosesser er validert, jf. ADR-0001)*
   - Strekkodeoppslag, kvitteringsbehandling, nettbutikkordrer, matvaredatabaser, banktransaksjoner og kontoinformasjon.

*Nummereringen er et forslag til retning og avhengigheter, ikke en endring av forpliktede sprinter i eksisterende backlog.*

---

## 8. Arkitekturvalg og nye domeneinvarianter

| Tema | Anbefalt retning |
|---|---|
| Inventory | Én autoritativ fysisk ressursbeholdning (`Container` / `Item`) med delt `inventory_service` |
| Food | Egen domenelogikk koblet til Inventory, med enhetsnormalisering og generisk ingrediensoppslag |
| Economy | Egen finansiell domenemodell og transaksjonshistorikk, adskilt fra `RewardLedger` |
| Procurement | Felles anskaffelsesprosess på tvers av Assets, Tasks, Food og Economy |
| Planning | Planlagte hendelser (intensjoner) skal aldri endre faktisk tilstand |
| Events | Gjenbruk eksisterende append-only prinsipp, utvidet med `visibility` (`SPACE` \| `PRIVATE`) |
| Identity | Gjenbruk eksisterende autentisering (`Remote-User`/`Remote-Subject`) og `Space`-kontekst |
| Privacy | Individuell og delt tilgang differensieres innenfor et delt `Space` |
| Integration | Behold [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md): utsett generisk integrasjonsrammeverk |
| Automation | Start med forslag, steg-komprimering og bekreftelse fremfor uverifiserte automatiske endringer |

### Kritiske kodebase-forutsetninger og domeneinvarianter (skal dokumenteres før implementasjon)

1. **Personvern i `events` og `ActivityFeed`:** Dagens `GET /api/spaces/<space_id>/events` returnerer alle hendelser til alle med `space:read`. Fordi alle mutasjoner skal logges append-only, må `Event` utvides med `visibility` (`SPACE` | `PRIVATE`) og `owner_user_id` (samt streng filtrering i event-API og søk) før private kostholds- eller økonomidata registreres.
2. **Delt `inventory_service` ([ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md)):** *(Levert i EPIC 3)* `Item`-mutasjoner er flyttet inn i `app/services/inventory_service.py` slik at `items`, `procurement_service`, `task_service` og `template_service` bruker samme transaksjonssikre servicelag.
3. **Eksakte talltyper og valuta:** Økonomiske beløp skal representeres med eksakte desimaler (`Numeric`/`Decimal`) eller heltall i minste valutaenhet — **aldri flyttall**. Opprydding til ren `Decimal` på `Item.quantity` ble levert i EPIC 3; kontoer og økonomiske transaksjoner (EPIC 6) skal bruke eksakt `Decimal` og eksplisitt `currency` (f.eks. default `NOK`).
4. **Overføringer og delte utgifter:** Overføringer mellom egne kontoer skal aldri telles som inntekt eller forbruk. Delte husholdningsutgifter i et `Space` må kunne fordeles uten dobbelttelling.
5. **Allergener (hard sikkerhetsinvariant):** Ukjent ingrediens- eller produktinformasjon skal alltid behandles som *ukjent*, aldri som *bekreftet trygg*.
6. **Skarp grense mot `RewardLedger`:** Poeng i `RewardLedger` og monetære verdier i Economy skal aldri blandes eller konverteres automatisk.
7. **Katalog- og varslingsharmonisering:** *(Levert i EPIC 4)* `Item.template_id`, `ProcurementItem.template_id` og `TaskResourceRequirement.template_id`/`ingredient_key` harmoniserer generisk ingrediens-/produktkatalog med `PRP-CAP-021` (Item Templates) og legger grunnlag for `PRP-CAP-019` (`ADR-0002`), og `lifecycle_service` (`PRP-CAP-020`) samler holdbarhets-, garanti- og servicevarsler på tvers av domener.
8. **UX-paritet og mobil-ergonomi:** Alle nye entiteter og modaler skal oppfylle `UX-1`–`UX-4` i [rules.md](../.antigravity/rules.md), og innkjøps-/kjøkkenflyter skal støtte enhånds mobilbetjening og ustabil dekning.

---

## 9. Assumption Register – hva må valideres?

Et omfattende system er ikke automatisk nyttig i praktisk bruk. Den største risikoen er å bygge et system som er imponerende når dataene er komplette, men som krever mer arbeid å vedlikeholde enn verdien brukeren får tilbake.

| # | Hypotese | Hva kan falsifisere den? |
|---|---|---|
| 1 | Brukere ønsker oversikt over matbeholdningen | Beholdningen blir utdatert etter få dager |
| 2 | Måltidsplanlegging vedlikeholder inventaret | Brukere avviker ofte fra planlagte måltider |
| 3 | Oppskrifter gir bedre registrering av forbruk | Faktiske ingrediensmengder avviker for mye |
| 4 | Felles handleliste reduserer dobbeltarbeid | Brukere foretrekker butikkens eksisterende handleliste |
| 5 | Økonomisk planlegging gir verdi uten bankintegrasjon | Manuell registrering blir for arbeidskrevende |
| 6 | Tverrgående funksjonalitet er PRPs konkurransefortrinn | Separate spesialiserte apper er enklere å bruke |
| 7 | Detaljerte økonomiske data forbedrer beslutninger | Informasjonen samles, men påvirker ikke handlinger |
| 8 | Tidsstemplede saldobilder gir tilstrekkelig tillit i Economy | Uregistrert kortbruk gjør at brukere uansett slutter å stole på handlingsrommet |

---

## 10. Trinnvise Discovery-tester med falsifiseringskriterier

For å unngå å bygge tre komplette epics før kjerneantakelsene prøves i praksis, deles valideringen i to avgrensede 14-dagers tester i egen husholdning:

### Discovery Gate 1 — Procurement & Restock i drift (etter EPIC 3)

| Dimensjon | Spesifikasjon |
|---|---|
| **Hypotese** | Felles handleliste + 1-klikks mottak og automatisk restock fra oppgaveforbruk reduserer dobbeltarbeid og holder forbruksvarer oppdatert. |
| **Varighet & bruker** | 14 dager i egen husholdning (vanlige dagligvarer og forbruksartikler fra eksisterende lager/oppgaver). |
| **Målinger** | Tid brukt på oppdatering per uke; andel handleturer der PRP-handlelisten faktisk brukes; andel mottatte varer som bekreftes inn i lager. |
| **Falsifiseringsterskel** | Hvis vedlikehold tar **> 10 min/uke**, eller handlelisten velges bort i **> 50 %** av handleturene, forenkles eller omarbeides mobilflyten før EPIC 4 startes. |

### Discovery Gate 2 — «From Inventory to Dinner» (tynn vertikal skive før full EPIC 4/5-skalering)

| Dimensjon | Spesifikasjon |
|---|---|
| **Hypotese** | Eksisterende matbeholdning (med fleksible presisjonsnivåer) og enkle oppskrifter reduserer arbeid med måltidsplanlegging og innkjøp. |
| **Varighet & bruker** | 14 dagers faktisk bruk i egen husholdning. |
| **Omfang** | 15–30 vanlige matvarer og 5–10 oppskrifter (uten full CSP, næringsanalyse eller bankimport). |
| **Primær brukerreise** | Registrere → planlegge (regelbasert) → handle → tilberede (1-klikk) → forbruke, inkl. valgfri estimert/faktisk kjøpspris. |
| **Falsifiseringsterskel** | Hvis beholdningen stemmer **< 60 %** av stikkprøvene etter dag 7, vedlikeholdet krever **> 10 min/uke**, eller PRP påvirker **< 2** faktiske middags-/innkjøpsbeslutninger over 14 dager, droppes detaljert mengdesporing til fordel for enkel tilgjengelighetsstatus (*«Har / Bør kjøpes»*). |

---

## 11. Utvidet produktvisjon – engelsk kjerneformulering

# PRP — Extended Product Vision

## Vision

Personal Resource Planner helps individuals and households understand, organize, utilize and plan the resources available to them.

PRP brings physical resources, food, financial resources, tasks and knowledge into a shared operational context, enabling users to make informed decisions and maintain their resource overview through everyday activities.

## Mission

Reduce the administrative effort required to manage everyday life by capturing information once, reusing it across domains and progressively improving its quality through use.

## Product domains

- **Assets:** Understand what resources are available, where they are and how they are used.
- **Tasks & Knowledge:** Plan and execute activities while retaining and improving practical knowledge.
- **Food:** Manage food resources, plan meals and purchases, reduce waste and understand dietary habits.
- **Economy:** Understand financial capacity, anticipate commitments, plan expenditure and evaluate resource-related decisions.

## Product principles

1. Capture first. Enrich progressively. Ask only what matters.
2. Capture through action. Reuse across domains.
3. Maintain through use.
4. Integrate where users already are.

## Extended design principles

- Distinguish intentions from actual events.
- Make uncertainty explicit (including precision levels and timestamped balance snapshots).
- Enable planning without requiring complete information, while never treating unknown allergen or safety data as verified safe.
- Optimize across domains without coupling their internal implementations, and compress repetitive multi-step flows for mobile-first capture.
- Preserve individual privacy within shared `Space` environments (including event visibility).
- Allow each module to provide independent value.

## Long-term ambition

PRP should evolve from a system that describes available resources into a system that helps users decide how to allocate and utilize those resources.

The objective is not to maximize the amount of personal data collected, but to maximize the practical value derived from the information already available.

---

## 12. Langsiktig perspektiv og avgrensning

Naturlige fremtidige produktmuligheter i samme retning (kun registrert som muligheter, ikke utviklingsforpliktelser):

| Potensielt domene | Ressurs |
|---|---|
| Time & Capacity | Tid og tilgjengelig kapasitet |
| Energy | Strøm og energiforbruk |
| Skills | Kompetanse og læring |
| Projects | Koordinering av flere ressurstyper |
| Community | Delte ressurser mellom husholdninger |
| Marketplace | Anskaffelse, utlån, gjenbruk og salg |

Det viktigste på kort sikt er å etablere en fungerende sammenheng mellom det man har, det man trenger, det man gjør, og det det koster:

**Assets → Tasks → Procurement → Food → Economy**

### Neste visjonslag: Fra System of Planning til The Learning Household

Når grunnmuren i **Manage (Household Operations)** (`Assets → Tasks → Procurement → Food → Economy`) er validert i praktisk husholdningsbruk, peker det utforskende konseptet i [Future Vision: The Learning Household](FUTURE_VISION_THE_LEARNING_HOUSEHOLD.md) mot neste opplevelseslag:

- **Manage (Household Operations):** Ressursoversikt, planlegging og hverdagsgjennomføring som beskrevet i dette dokumentet.
- **Develop (Household Collaboration & Development):** Gradvis, valgfri introduksjon av kapabiliteter, felles prosjekter, praktiske *Learning Paths* og ekspert-støttede *Household Playbooks*, kognitiv tilgjengelighet (*Focus Mode*, *Task Variants*, *Data Confidence*) og *Recovery by Design*.
- **Learn (Household Learning):** Frivillig refleksjon, *double-loop learning* (utfordre premisser og antakelser), små reversible husholdningseksperimenter og videreutvikling av KCS til kollektiv *Household Memory*.

*Dette laget er et utforskende visjonskonsept (ikke godkjent for implementering) og forblir nedstrøms for aktive gates (`OPS-GATE-01`, Discovery Gate 1 & 2, `PRP-CAP-035` og `EPIC 6` i [Backlog](BACKLOG.md)).*

*Avgrensning: Dette er en revidert produkt- og mulighetsutredning forankret i eksisterende kildekode, ADRs og produktdokumentasjon per 2026-11-30. Foreslåtte entiteter, dashboards, epics og planleggingsmekanismer er retningsgivende arkitektur- og produktrammer, ikke ferdige tekniske spesifikasjoner eller forpliktede sprinter.*
