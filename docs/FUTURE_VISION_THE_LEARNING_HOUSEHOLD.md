# PRP — The Learning Household

**Concept document · Household Progression & Collaboration · Designed for Success · The Learning Household**

| Metadata | Value |
| --- | --- |
| Product | Personal Resource Planner (PRP) |
| Status | Exploratory concept / Draft |
| Date | 2026-12-05 *(ingested 2026-12-06)* |
| Scope | Long-term product vision and experience design |
| Decision status | Not approved for implementation |
| References | [Product Vision & Principles](PRODUCT_VISION_AND_PRINCIPLES.md) · [Extended Vision: Food & Economy](EXTENDED_PRODUCT_VISION_FOOD_AND_ECONOMY.md) · [Backlog](BACKLOG.md) · [Project History](PROJECT_HISTORY.md) · [ADR-0001](adr/ADR-0001-DEFER-GENERAL-INTEGRATION-FRAMEWORK.md) · [ADR-0003](adr/ADR-0003-MODULAR-MONOLITH-SPACE-MODULES-AND-PII-BOUNDARIES.md) · [ADR-0004](adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md) |

> **Manage resources. Develop capabilities. Learn together.**

## 1. Bakgrunn og formål

PRP har sitt utgangspunkt i administrasjon av personlige og felles ressurser: eiendeler, oppgaver, kunnskap, mat, innkjøp og på sikt økonomi. Dette konseptet utforsker hvordan disse kapabilitetene kan danne grunnlaget for en felles plattform som ikke bare hjelper husholdningen med å administrere hverdagen, men også med å lære, samarbeide og utvikle måten den fungerer på.

Konseptet samler tre tidligere utforskede retninger:

- **Household Progression & Collaboration:** gradvis introduksjon av funksjoner, felles mål, progresjon og samarbeid.
- **Designed for Success:** inkluderende design, kognitiv tilgjengelighet, praktisk opplæring, ekspertråd og støtte til mestring.
- **The Learning Household:** kollektiv læring, refleksjon, eksperimentering og double-loop learning.

Dette er en utvidelse av produktvisjonen, ikke en erstatning for eksisterende produktprinsipper eller en beslutning om å endre roadmapen.

## 2. Produktvisjon

PRP skal kunne være husholdningens felles plattform for ressurser, aktiviteter, kunnskap og planlegging. Plattformen skal gjøre det lettere å delta i hverdagen, utvikle praktiske ferdigheter og finne løsninger som fungerer for menneskene som bor der.

PRP skal ikke forutsette at brukerne allerede har gode rutiner, høy digital kompetanse eller overskudd til omfattende administrasjon. Den skal møte brukerne der de er og gradvis introdusere funksjonalitet når den blir relevant.

En husholdning er ikke en statisk samling mennesker, eiendeler og oppgaver. Den er et system som endres over tid. PRP skal støtte denne utviklingen uten å påtvinge én bestemt oppfatning av hva et godt hjem er. Husholdningen definerer selv sine mål og sitt ambisjonsnivå, med respekt for hvert medlems autonomi.

Den langsiktige ambisjonen er å gjøre mennesker mindre avhengige av kontinuerlig oppfølging, påminnelser og administrasjon, ikke mer avhengige av applikasjonen.

## 3. Tre nivåer av brukerverdi

| Nivå | Formål | Eksempler |
| --- | --- | --- |
| **Manage — Household Operations** | Administrere ressurser og løse praktiske behov | Finne eiendeler, handleliste, oppgaver, måltider |
| **Develop — Household Development** | Utvikle ferdigheter, rutiner og samarbeid | Learning Paths, veiledning, ekspertråd, felles prosjekter |
| **Learn — Household Learning** | Undersøke og forbedre måten husholdningen fungerer på | Refleksjon, utfordre antakelser, små eksperimenter, bevare læring |

Nivåene bygger på hverandre, men er ikke obligatoriske trinn. En husholdning skal kunne bruke PRP som en enkel handleliste eller inventaroversikt uten å delta i et progresjons- eller læringsprogram.

## 4. Produktprinsipper

De fire eksisterende PRP-prinsippene beholdes:

| Eksisterende prinsipp | Anvendelse i konseptet |
| --- | --- |
| Capture first | Start med det som er relevant og enkelt å registrere. |
| Capture through action | Registrer informasjon og lær gjennom praktiske handlinger. |
| Maintain through use | Oppdater ressurser, kunnskap og rutiner gjennom ordinær bruk. |
| Integrate where users already are | Tilpass støtte og integrasjoner til eksisterende hverdag. |

Følgende designprinsipper foreslås som supplement:

| Prinsipp | Betydning |
| --- | --- |
| Meet people where they are | Ingen krav om gode vaner eller fullstendige data før produktet gir verdi. |
| Teach through action | Opplæring skjer i relevante, praktiske situasjoner. |
| Make expertise accessible | Fagkunnskap gjøres forståelig og anvendelig. |
| Reduce cognitive burden | Færre valg, mindre å huske og tydelige neste handlinger. |
| Adapt to the individual | Tilpass støtte til erfaring, tilgjengelighet og kapasitet. |
| Make partial progress valuable | Små steg og ufullstendig oversikt kan ha selvstendig verdi. |
| Make recovery easy | Gjør det enkelt å begynne igjen etter avbrudd. |
| Enable cooperation over competition | Anerkjenn ulike bidrag og felles fremgang. |
| Question the system | Undersøk rutiner, omgivelser og antakelser før økte krav til individet. |
| Experiment safely | Prøv små, reversible forbedringer og bevar det man lærer. |
| Build independence, not dependency | Utvikle overførbare ferdigheter og selvstendighet. |
| Respect autonomy | Deltakelse, deling og progresjon skal være frivillig. |

## 5. Household Progression & Collaboration

### 5.1 Gradvis introduksjon av kapabiliteter

Dagens modulære produktstruktur gir et konseptuelt utgangspunkt for et **Household Capability Tree**. Brukeren starter med selvvalgte, enkle funksjoner. Nye kapabiliteter introduseres gjennom relevante handlinger, læringsmål eller opparbeidet kontekst.

| Eksempel på aktivitet | Kapabilitet som kan introduseres |
| --- | --- |
| Registrere eiendeler og oppbevaringssteder | Organisering, kategorisering og historikk |
| Gjennomføre en oppgave gjentatte ganger | Tilbakevendende oppgaver |
| Dokumentere en fremgangsmåte | Kunnskapsdeling og gjenbruk |
| Inkludere flere husstandsmedlemmer | Oppgavefordeling og rotasjon |
| Gjennomføre innkjøp og registrere forbruk | Restock og beholdningsstyring |
| Registrere oppskrifter og matbeholdning | Beholdningsbasert måltidsplanlegging |
| Etablere vedlikeholdsrutiner og kostnader | Lifecycle Management og økonomisk ressursplanlegging |

Progresjonen er ikke nødvendigvis lineær. En familie kan prioritere Food og Tasks, mens en annen husholdning starter med Inventory og vedlikehold.

Tre valgfrie opplevelser kan utforskes: **Guided Journey** (gradvis introduksjon), **Sandbox** (direkte tilgang til tilgjengelige kapabiliteter) og **Minimal** (kun selvvalgte funksjoner, uten spillmekanikker).

Autorisasjon, modulkonfigurasjon, kapabilitetsprogresjon og individuell opplæring må være separate mekanismer. XP skal aldri gi tilgang til private data, administratorrettigheter eller omgå sikkerhetsgrenser. Nødvendige funksjoner og avansert funksjonalitet skal kunne nås uten tvungen poengjakt, innenfor gjeldende tillatelser og konfigurasjon.

### 5.2 Progresjon og belønning

| Mekanisme | Formål |
| --- | --- |
| Personal XP | Anerkjenne individuell læring, erfaring og bidrag. |
| Household XP | Synliggjøre kollektiv fremgang og felles milepæler. |
| Reward Points | Valgfri, lokalt avtalt belønningsordning. |

XP representerer fremgang og forbrukes ikke. Reward Points kan eventuelt innløses i avtalte belønninger. Ingen av dem skal fungere som et mål på menneskers verdi eller rett til omsorg, hvile og nødvendige ressurser.

Quests bør introdusere reell verdi: finne en gjenstand, etablere en rutine, lære en ferdighet eller gjennomføre et felles prosjekt. Det som er opparbeidet i form av kunnskap, organisering og rutiner, skal fortsatt ha verdi dersom poengsystemet deaktiveres.

### 5.3 Samarbeid og felles mål

PRP kan støtte Household Projects, hjelpforespørsler, assisterte oppgaver, overlevering av ansvar, anerkjennelse og felles ritualer. Planlegging, koordinering, forberedelser, opplæring og forebyggende arbeid bør også kunne anerkjennes, uten at alt arbeid må registreres.

Et prosjekt som «Klargjøre hytta for vinteren» kan kombinere kontroll av utstyr, innkjøp, vedlikeholdsoppgaver, måltidsplanlegging og dokumentasjon av rutiner. Resultatet er både et gjennomført prosjekt og kunnskap som kan gjenbrukes neste år.

Household Campaigns kan tilby valgfrie, sammenhengende mål, eksempelvis Organized Home, My First Home, Better Together, Keep It Running og redusert matsvinn.

## 6. Designed for Success

### 6.1 Praktisk opplæring og ekspertråd

PRP kan støtte to former for læring: **Product Literacy**, å forstå hvordan verktøyet fungerer, og **Household Literacy**, å utvikle praktiske ferdigheter i hverdagen.

Learning Paths kan kombinere forklaring, veiledet gjennomføring, lokal tilpasning, etablering av rutine, selvstendig utførelse og kunnskapsdeling. Eksempler er matlaging, klesvask, organisering, boligvedlikehold, selvstendig bosituasjon og økonomisk forståelse.

**Household Playbooks** kan gjøre kunnskap operasjonell gjennom artikler, oppgaver, sjekklister, maler, refleksjonsspørsmål og alternative fremgangsmåter. Potensielle bidragsytere inkluderer ergoterapeuter, kokker, ernæringsfysiologer, økonomiske rådgivere, håndverkere, organiseringseksperter og erfaringskonsulenter.

Faglig kvalitetssikret innhold, erfaringsbasert kunnskap og lokale husholdningsrutiner skal skilles tydelig. Faglig innhold bør ha identifiserbar forfatter, kompetanse, kilder, versjon, bruksområde og dato for gjennomgang. Råd skal tilpasses kontekst, og sikkerhetskritiske anbefalinger må ikke forenkles uforsvarlig.

### 6.2 Kognitiv tilgjengelighet og ADHD-vennlig design

Kognitiv tilgjengelighet bør være et grunnleggende designhensyn, ikke en funksjon som krever at brukeren oppgir diagnose. PRP kan redusere krav til arbeidsminne, igangsetting, planlegging og konsentrasjon gjennom følgende mønstre:

| Kapabilitet | Formål |
| --- | --- |
| Guided Action / Help me get started | Presentere første konkrete handling og relevante ressurser. |
| Focus Mode | Vise ett steg om gangen med få distraksjoner. |
| Task Variants | Tilby minimums-, normal- og grundig gjennomføring der det er forsvarlig. |
| Adaptive Today View | Tilpasse oversikt og ambisjonsnivå til brukerens valgte kapasitet. |
| Resume | Bevare fremgang og kontekst ved avbrudd. |
| Recovery Mode | Gjøre det enkelt å fortsette etter en periode uten bruk. |
| Data Confidence | Representere usikker, estimert og utdatert informasjon. |
| Accessibility Preferences | Støtte individuelle visnings-, språk- og tilgjengelighetsbehov. |

En minimumsoppgave skal kunne være et legitimt, avgrenset mål, ikke et nederlag. Kritiske sikkerhetskrav og reelle forpliktelser skal imidlertid ikke skjules eller anses oppfylt dersom nødvendige steg mangler.

Universell utforming, skjermleserstøtte, tastaturnavigasjon, tydelig språk, kontrast og valgfrie visuelle veiledninger må inngå i videre design og verifikasjon.

### 6.3 Recovery by Design

PRP skal forvente at rutiner brytes, livet endrer seg og informasjon blir utdatert. Etter et avbrudd bør brukeren kunne starte med dagens behov, gjennomgå viktig informasjon, omplanlegge oppgaver eller be om hjelp — uten krav om å oppdatere hele systemet først.

Ingen straff for inaktivitet, tap av XP eller påtvunget gjenoppretting av streaks. Data kan representeres som bekreftet, estimert, ubekreftet, utdatert eller ukjent. En ufullstendig oversikt skal fortsatt være nyttig, samtidig som usikkerhet synliggjøres ved beslutninger.

## 7. The Learning Household

### 7.1 Double-loop learning

Med utgangspunkt i Argyris og Schöns begrep om double-loop learning kan PRP støtte både daglig problemløsning og refleksjon over premissene for husholdningens praksis.

| Situasjon | Single-loop: justere handlingen | Double-loop: undersøke premissene |
| --- | --- | --- |
| Kjøkkenet blir stadig rotete | Rydde oftere | Er organiseringen og forventningene hensiktsmessige? |
| Middagsplanen følges ikke | Legge til påminnelser | Må vi planlegge alle middager på forhånd? |
| Oppgaver blir ikke gjennomført | Endre frist eller fordeling | Er ansvar, omgivelser og oppgavens omfang tilpasset behovene? |
| Matbudsjettet overskrides | Redusere neste innkjøp | Er budsjettet og målene realistiske? |
| PRP brukes mindre | Introdusere flere varsler | Skaper systemet mer arbeid enn det fjerner? |

Double-loop learning innebærer ikke bare å finne rotårsaken til et problem. Det innebærer også å kunne utfordre målene, normene, antakelsene og forventningene som styrer handlingene.

### 7.2 Household Learning Cycle

**Observe → Reflect → Question → Experiment → Evaluate → Learn**

Observer hva som skjer, reflekter sammen, utfordre eksisterende antakelser, prøv en liten endring, vurder resultatet og bevar læringen. Kunnskapen kan deretter brukes til å justere både praksis og premisser for neste syklus.

Gjentatte utsettelser, svinn, vanskelig gjenfinning eller behov for hjelp kan gi signaler om forbedringsmuligheter. Slike signaler skal behandles som observasjoner, ikke som bevis på skyld eller automatiske diagnoser av husholdningen.

### 7.3 Household Memory og KCS

PRPs kunnskapskapabilitet kan videreutvikles til husholdningens kollektive hukommelse. Bevar ikke bare hvordan en oppgave utføres, men også hvorfor en rutine ble valgt, hvilke alternativer som er prøvd, relevant faglig grunnlag og hva husholdningen lærte.

Et eksperiment som avkrefter en hypotese har også læringsverdi. Quests og eventuell XP kan anerkjenne innsikt og samarbeid fremfor bare gjennomføring. Refleksjon skal være frivillig, og alle berørte skal kunne utfordre forventninger uten å måtte dele private erfaringer eller bli rangert.

## 8. Sammenhengende brukerreise: En enklere middagsuke

| Steg | PRP-opplevelse | Verdi |
| --- | --- | --- |
| 1. Start enkelt | Husholdningen aktiverer handleliste og enkle måltidsplaner. | Umiddelbar nytte, lav terskel. |
| 2. Lær gjennom bruk | En valgfri Quest introduserer planlegging og matbeholdning. | Opplæring med praktisk resultat. |
| 3. Samarbeid | Medlemmer foreslår middager, deler oppgaver og hjelper hverandre. | Felles ansvar og deltakelse. |
| 4. Tilpass | På krevende dager tilbys enklere måltider og færre steg. | Mindre beslutningsbelastning. |
| 5. Observer | Flere planlagte middager blir ikke gjennomført. | Grunnlag for refleksjon, ikke skyld. |
| 6. Utfordre | Husholdningen spør om syv planlagte middager er et hensiktsmessig mål. | Double-loop learning. |
| 7. Eksperimenter | Prøv tre planlagte middager og to fleksible reservemåltider i 14 dager. | Liten, reversibel endring. |
| 8. Evaluer og lær | Vurder stress, tidsbruk, svinn og uplanlagte innkjøp. Behold, juster eller forkast praksisen. | Lokal kunnskap som kan gjenbrukes. |

Ved å kombinere progresjon, støtte til gjennomføring og refleksjon skaper PRP en brukerreise som har verdi selv om den opprinnelige planen ikke lykkes.

## 9. Husholdningens hovedplattform

PRP kan på sikt fungere som en felles inngangsflate til husholdningens aktiviteter og ressurser, uten å måtte erstatte alle andre applikasjoner.

- Mobil: hurtigregistrering, oppgaver, handleliste og veiledet handling.
- PC: organisering, planlegging, kunnskapsarbeid og administrasjon.
- Felles nettbrett eller veggskjerm: delte planer, relevante oppgaver og felles mål.
- Personlig dashboard: egne aktiviteter, opplæringspreferanser og mål.
- Integrasjoner: kontekst fra eksisterende verktøy, eksempelvis Home Assistant, der det gir dokumentert nytte.

Konseptuell produktmodell (ikke fysisk arkitektur):

```text
Household Learning       — refleksjon, eksperimenter, forbedring
Household Development    — opplæring, ekspertråd, mestring, progresjon
Household Collaboration  — deltakelse, hjelp, felles ansvar og mål
Household Operations     — inventory, tasks, food, procurement, economy
PRP Core                 — spaces, identity, people, events, knowledge
```

`MemberProfile` gir et fundament for deltakelse uavhengig av innlogging: individuell fremgang kan knyttes til personen (`MemberProfile`), felles progresjon til `Space`, og autentiserte handlinger til verifisert aktør (`SpaceMembership` / `UserAccount`). Denne tre-entitetsmodellen er implementert i grunnmuren gjennom [ADR-0004](adr/ADR-0004-PROPOSED-IDENTITY-MEMBERSHIP-AND-PEOPLE.md) (*People Foundations* Inc 1–3 + `STAB-01`). Private refleksjoner og personlige preferanser i delte `Space` forblir avhengige av `PRP-CAP-035` (*Private Event Visibility* i [Backlog](BACKLOG.md)). Det etableres ingen nye identitets- eller autorisasjonsbeslutninger her.

## 10. Personvern, autonomi og risikohåndtering

| Risiko | Designmessig mottiltak |
| --- | --- |
| Poengjakt og unødvendig registrering | Anerkjenn reelle resultater; gjør spillmekanikker valgfrie. |
| Konkurranse, kontroll og skam | Ingen obligatoriske rangeringer, aktivitetskrav eller straff for inaktivitet. |
| Usynlig arbeid undervurderes | Anerkjenn ulike bidrag uten å kreve fullstendig måling. |
| Overvåking og private data på felles skjermer | Dataminimering, formålsbegrenset synlighet og backend-håndhevet tilgang. |
| Faglige råd brukes ukritisk | Kilder, kvalitetssikring, kontekst og tydelige avgrensninger. |
| For mye opplæring og refleksjon | Valgfrie, korte og kontekstuelle interaksjoner. |
| Husholdningen blir et produktivitetsprosjekt | Husholdningen velger egne mål; hvile og ustrukturert tid har egenverdi. |
| Tilrettelegging blir personprofilering | Bruk selvvalgte preferanser uten krav om diagnoser. |

PRP skal ikke brukes som en autoritativ måling av barns eller voksnes verdi, kompetanse eller helse. Private refleksjoner og personlige preferanser skal ikke automatisk deles. Plattformen skal ikke behandle ADHD eller erstatte faglig helsehjelp.

## 11. Hvordan vurdere suksess

| Ønsket resultat | Mulig valideringssignal |
| --- | --- |
| Redusert administrativ belastning | Mindre tid og færre manuelle vedlikeholdssteg. |
| Bedre kognitiv tilgjengelighet | Enklere igangsetting, gjenopptakelse og færre unødvendige valg. |
| Praktisk selvstendighet | Oppgaver kan gjennomføres med mindre ønsket veiledning. |
| Bedre samarbeid | Medlemmer opplever bedre koordinering og gjensidig støtte. |
| Fungerende rutiner | Rutiner fungerer i faktisk hverdag, også med varierende kapasitet. |
| Kollektiv læring | Husholdningen kan forklare og justere praksis basert på erfaring. |
| Motstandsdyktighet | Nyttig bruk kan gjenopptas uten omfattende opprydding. |

Innlogginger, XP, antall oppgaver og antall registrerte eiendeler kan gi kontekst, men skal ikke brukes som selvstendige mål på menneskelig mestring eller produktets suksess.

## 12. Fremtidig Capability Backlog

Alle punkter er utforskningsområder, ikke implementasjonsforpliktelser.

| Kapabilitetsområde | Kandidater |
| --- | --- |
| Progression | Guided Onboarding, Capability Tree, Quests, Cooperative Progression, valgfrie XP- og belønningsmekanikker |
| Collaboration | Household Projects, Request Help, Assist, Handover, Appreciation, Shared Goals |
| Development | Learning Paths, Expert Playbooks, Household Campaigns, delbare maler |
| Cognitive Accessibility | Guided Action, Focus Mode, Task Variants, Adaptive Today, Resume, Recovery Mode, Data Confidence |
| Household Learning | Household Reflection, Assumption Review, Household Experiments, Evaluation, Decision Knowledge, Household Memory |
| Platform Experience | Household Dashboard, personlig visning, delt skjerm, tilgjengelighetspreferanser, relevante integrasjoner |

Enkelte kapabiliteter kan realiseres som tverrgående egenskaper i eksisterende moduler, andre kan kreve egne domenekontrakter. Dette skal avklares gjennom senere Discovery, ikke ved å innføre en generell progresjons- eller læringsmotor på forhånd.

## 13. Hypoteser og videre utforskning

| Hypotese | Alternativ forklaring / risiko | Mulig test |
| --- | --- | --- |
| Gradvis introduksjon reduserer kompleksitet. | Skjulte funksjoner frustrerer brukeren. | Sammenlign Guided Journey med fri tilgang. |
| Felles progresjon fremmer samarbeid. | Poeng skaper sosialt press og ekstra arbeid. | Sammenlign felles mål med og uten XP. |
| Veiledning gjør det enklere å komme i gang. | Veiledningen er enda et steg i en kjent prosess. | Observer igangsetting og gjennomføring med ulik grad av støtte. |
| Ekspert-Playbooks gir praktisk verdi. | Generiske råd passer ikke den lokale konteksten. | Test én avgrenset rutine med tilpassbart Playbook. |
| Recovery Mode reduserer terskelen for å komme tilbake. | Brukeren ønsker bare en enklere app. | Observer gjenopptakelse etter et naturlig avbrudd. |
| Double-loop learning forbedrer husholdningens praksis. | Refleksjonen oppleves som mer administrasjon eller skaper konflikt. | Test ett frivillig, lite forbedringseksperiment. |

En enkel, fremtidig konsepttest kan være å bruke eksisterende Tasks, KCS og Food til én veiledet rutine og ett husholdningseksperiment, uten å utvikle en ny motor for XP, opplæring eller læring. Sammenlign opplevd nytte og arbeidsbelastning med husholdningens ordinære praksis.

## 14. Avgrensning og forhold til roadmap

Konseptet er et strategisk utforskningsdokument. Det endrer ikke den planlagte rekkefølgen for aktive operasjonelle og produktmessige prioriteringer (`OPS-GATE-01`, Discovery Gates 1 & 2, `PRP-CAP-035` Private Events og `EPIC 6` Economy Foundations i [Backlog](BACKLOG.md)); `ADR-0004` People Foundations og `STAB-01` er allerede levert i nåværende baseline ([Project History](PROJECT_HISTORY.md)). Nye kapabiliteter krever separat produkteierprioritering, sikkerhets- og personvernvurdering og validering av brukerbehov.

Flere leverte grunnmurskomponenter i kodebasen peker allerede naturlig mot dette konseptet uten å innføre en egen motor i dag: `TodayView`, presisjonsnivåer (`precision_level`), per-Space modulbrytere (`space_modules`), uforanderlig `RewardLedger`, KCS-sjekklister/fallgruver, valgfrie/skjulbare Data Quality Quests (`PRP-CAP-022`) og `MemberProfile`.

Konseptet konsoliderer og språklig harmoniserer tre utforskende visjonsretninger (*Household Progression & Collaboration*, *Designed for Success* og *The Learning Household*); navn på kapabiliteter, produktlag og forslag til tester er ikke vedtatte arkitekturbeslutninger. Ingen empirisk validering av gamification, pedagogiske metoder eller organisatorisk læring i husholdninger er gjennomført som del av dette arbeidet.

## 15. Concept statement

PRP is a shared household platform designed to help people organize their resources, develop practical capabilities and learn together.

It introduces new functionality and knowledge through meaningful everyday activities, adapts to different needs and capacities, and makes it easier to cooperate, recover from interruptions and make progress without unnecessary administrative effort.

Through shared knowledge, expert guidance and reflection, households can challenge existing assumptions, experiment with better ways of doing things and preserve what they learn.

PRP does not define the successful household. It helps each household discover and develop ways of living together that work for the people within it.

**Organize what you have. Learn what you need. Make everyday life easier. Grow together.**
