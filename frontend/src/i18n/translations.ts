export type Locale = 'no' | 'en';

export interface Translations {
  common: {
    appName: string;
    appSubtitle: string;
    loading: string;
    save: string;
    cancel: string;
    close: string;
    edit: string;
    move: string;
    add: string;
    details: string;
    refresh: string;
    searchPlaceholder: string;
    filterPlaceholder: string;
    noDescription: string;
    updated: string;
    doubleClickToEdit: string;
    clickToViewActivity: string;
    items: string;
    empty: string;
    language: string;
    norwegian: string;
    english: string;
    openModule: string;
    all: string;
    yes: string;
    no: string;
    you: string;
  };
  nav: {
    today: string;
    todayShort: string;
    inventory: string;
    inventoryShort: string;
    food: string;
    foodShort: string;
    tasks: string;
    tasksShort: string;
    procurement: string;
    procurementShort: string;
    mobileNavLabel: string;
    searchItems: string;
    searchShortcutTitle: string;
    activity: string;
    showActivity: string;
    hideActivity: string;
    showRewards: string;
    hideRewards: string;
    switchToLight: string;
    switchToDark: string;
    more: string;
  };
  moreMenu: {
    title: string;
    newEmptySpace: string;
    newEmptySpaceDesc: string;
    refreshData: string;
    refreshDataDesc: string;
    importHA: string;
    importHADesc: string;
    requiresOwner: string;
    seedCatalog: string;
    seedingCatalog: string;
    seedCatalogDesc: string;
    requiresWrite: string;
    itemTemplates: string;
    itemTemplatesDesc: string;
    languageLabel: string;
  };
  spaces: {
    spaceLabel: string;
    switchSpace: string;
    yourSpaces: string;
    emptyBadge: string;
    containersCount: string;
    itemsCount: string;
    newEmptySpace: string;
    newSpacePlaceholder: string;
    createSpace: string;
    creatingSpace: string;
    advancedSpaceId: string;
    enterSpaceIdPlaceholder: string;
    applyId: string;
    spaceCreatedToast: string;
    spaceSwitchedToast: string;
    createFailed: string;
  };
  onboarding: {
    badge: string;
    title: string;
    subtitle: string;
    step1Title: string;
    step1Desc: string;
    locationPlaceholder: string;
    createLocationBtn: string;
    presetsLabel: string;
    presets: string[];
    step2Title: string;
    step2Desc: string;
    step3Title: string;
    step3Desc: string;
    starterKitchenBtn: string;
    starterRecipesBtn: string;
    starterTasksBtn: string;
    locationCreatedToast: string;
    kitchenSeededToast: string;
    recipesSeededToast: string;
    tasksSeededToast: string;
  };
  today: {
    title: string;
    subtitle: string;
    startFromScratchBtn: string;
    alertsTitle: string;
    noAlerts: string;
    tasksTitle: string;
    noReadyTasks: string;
    mealsTitle: string;
    plannedToday: string;
    suggestedRecipes: string;
    noMealsOrRecipes: string;
    shoppingTitle: string;
    shoppingEmpty: string;
    shoppingSummary: string;
    quickAddShoppingPlaceholder: string;
    quickAddShoppingSuccess: string;
    openAlerts: string;
    openTasks: string;
    openFood: string;
    openShopping: string;
  };
  inventory: {
    containerTree: string;
    newRoot: string;
    filterContainers: string;
    noContainerSelected: string;
    noContainerSelectedDesc: string;
    addSubContainer: string;
    addItem: string;
    subContainers: string;
    storedItems: string;
    quickCapturePlaceholder: string;
    quickCaptureAdded: string;
    hideFood: string;
    showFood: string;
    showInactive: string;
    hideInactive: string;
    filterItemsPlaceholder: string;
    emptyContainer: string;
    addFirstItem: string;
    noItemsMatch: string;
    selectedBadge: string;
    selectedResultBadge: string;
    addToShoppingList: string;
    moveItem: string;
    tasksCount: string;
    editContainerTitle: string;
    moveContainerTitle: string;
    dropToMoveHere: string;
    doesNotFit: string;
    placeHere: string;
    inParent: string;
  };
  food: {
    title: string;
    subtitle: string;
    subTabs: {
      inventory: string;
      recipes: string;
      mealplan: string;
    };
    viewModes: {
      ingredients: string;
      locations: string;
      lots: string;
    };
    lotFilters: {
      ALL: string;
      OPENED: string;
      EXPIRING: string;
      UNCONFIRMED: string;
    };
    quickPlaceholder: string;
    bootstrapKitchen: string;
    templatesBtn: string;
    openBtn: string;
    openedBtn: string;
    usedBtn: string;
    wasteBtn: string;
    unknownAllergens: string;
    verifiedNoneAllergens: string;
    declaredUnverifiedAllergens: string;
    verifiedContainsAllergens: string;
  };
  tasks: {
    title: string;
    subtitle: string;
    quickPlaceholder: string;
    tabs: {
      readyNow: string;
      scheduledWaiting: string;
      definitions: string;
    };
    emptyReady: string;
    emptyReadyHint: string;
    doubleClickHint: string;
    openBounty: string;
    snoozed: string;
    chainedBonus: string;
    lowStock: string;
    completeBtn: string;
    claimBtn: string;
    snoozeBtn: string;
    skipBtn: string;
  };
  procurement: {
    title: string;
    subtitle: string;
    quickPlaceholder: string;
    tabs: {
      active: string;
      purchased: string;
      history: string;
    };
    allCategories: string;
    suggestionsTitle: string;
    emptyList: string;
    emptyListHint: string;
    tapHint: string;
    estimatedTotal: string;
    completeTrip: string;
  };
  activity: {
    title: string;
    scopeSpace: string;
    scopeContainer: string;
    scopeItem: string;
    empty: string;
    justNow: string;
    loadMore: string;
  };
  rewards: {
    title: string;
    members: string;
    noMembers: string;
    redeemTitle: string;
    pointsLabel: string;
    reasonPlaceholder: string;
    redeemBtn: string;
    recentEvents: string;
    noEvents: string;
  };
  alerts: {
    bannerTitle: string;
    createTask: string;
    taskCreated: string;
    taskExists: string;
    serviceDue: string;
    warrantyExpiring: string;
    openedPerishable: string;
    useBy: string;
    expiryDate: string;
    expiredDaysAgo: string;
    dueToday: string;
    inOneDay: string;
    inDays: string;
  };
}

export const TRANSLATIONS: Record<Locale, Translations> = {
  no: {
    common: {
      appName: 'Personal Resource Planner',
      appSubtitle: 'Oversikt over ting, oppgaver, mat & innkjøp',
      loading: 'Laster...',
      save: 'Lagre',
      cancel: 'Avbryt',
      close: 'Lukk',
      edit: 'Rediger',
      move: 'Flytt',
      add: 'Legg til',
      details: '+ Detaljer',
      refresh: 'Oppdater',
      searchPlaceholder: 'Søk etter varer eller gjenstander...',
      filterPlaceholder: 'Filtrer...',
      noDescription: 'Ingen beskrivelse lagt til.',
      updated: 'Oppdatert',
      doubleClickToEdit: 'Dobbeltklikk for å redigere',
      clickToViewActivity: 'Klikk for aktivitetslogg',
      items: 'gjenstander',
      empty: 'Tom',
      language: 'Språk',
      norwegian: 'Norsk',
      english: 'English',
      openModule: 'Åpne',
      all: 'Alle',
      yes: 'Ja',
      no: 'Nei',
      you: 'Deg',
    },
    nav: {
      today: 'Hjem & I dag',
      todayShort: 'I dag',
      inventory: 'Lager & Bokser',
      inventoryShort: 'Lager',
      food: 'Mat & Holdbarhet',
      foodShort: 'Mat',
      tasks: 'Oppgaver & KCS',
      tasksShort: 'Oppgaver',
      procurement: 'Handleliste',
      procurementShort: 'Handleliste',
      mobileNavLabel: 'Mobilnavigasjon',
      searchItems: 'Søk i alt...',
      searchShortcutTitle: 'Globalt søk i alle gjenstander (Ctrl+K)',
      activity: 'Aktivitet',
      showActivity: 'Vis aktivitetslogg',
      hideActivity: 'Skjul aktivitetslogg',
      showRewards: 'Vis poengoversikt',
      hideRewards: 'Skjul poengoversikt',
      switchToLight: 'Bytt til lys modus',
      switchToDark: 'Bytt til mørk modus',
      more: 'Mer',
    },
    moreMenu: {
      title: 'Flere handlinger',
      newEmptySpace: 'Nytt tomt Space',
      newEmptySpaceDesc: 'Start fra scratch i et nytt hushold eller rom',
      refreshData: 'Oppdater data',
      refreshDataDesc: 'Lager, oppgaver, poeng og aktivitet',
      importHA: 'Importer fra Home Assistant',
      importHADesc: 'Områder og enheter fra HA',
      requiresOwner: 'Krever OWNER-tilgang (space:import)',
      seedCatalog: 'Legg inn oppgavemaler',
      seedingCatalog: 'Legger inn maler...',
      seedCatalogDesc: 'Standard husarbeid-, KCS- og kjedemaler',
      requiresWrite: 'Krever skrivetilgang (space:write)',
      itemTemplates: 'Gjenstandsmaler',
      itemTemplatesDesc: 'Blueprints for rask registrering',
      languageLabel: 'Språk / Language',
    },
    spaces: {
      spaceLabel: 'Område:',
      switchSpace: 'Bytt eller opprett Space',
      yourSpaces: 'Dine Spaces',
      emptyBadge: 'Tomt',
      containersCount: 'plasseringer',
      itemsCount: 'ting',
      newEmptySpace: 'Nytt tomt Space (start fra scratch)',
      newSpacePlaceholder: 'Navn (f.eks. Nytt hjem, Test)...',
      createSpace: 'Opprett tomt Space',
      creatingSpace: 'Oppretter...',
      advancedSpaceId: 'Avansert: Bytt med Space-ID',
      enterSpaceIdPlaceholder: 'Lim inn Space UUID...',
      applyId: 'Bytt',
      spaceCreatedToast: 'Opprettet nytt tomt Space',
      spaceSwitchedToast: 'Byttet til Space',
      createFailed: 'Kunne ikke opprette Space',
    },
    onboarding: {
      badge: 'Start fra scratch',
      title: 'Velkommen til ditt tomme Space',
      subtitle:
        'Start helt enkelt: registrer ett sted først, legg til noen ting med kun navn, og fyll inn detaljer senere når det trengs.',
      step1Title: '1. Opprett ditt første rom eller sted',
      step1Desc: 'Velg et forslag eller skriv inn et eget navn (trykk Enter).',
      locationPlaceholder: 'F.eks. Bod, Kjøkken, Garasje...',
      createLocationBtn: 'Opprett sted',
      presetsLabel: 'Hurtigvalg:',
      presets: ['Bod', 'Kjøkken', 'Garasje', 'Kontor'],
      step2Title: '2. Hurtigregistrer ting rett i listen',
      step2Desc:
        'Når stedet er opprettet kan du skrive inn én og én gjenstand med Enter — antall og detaljer kan du alltid ta senere.',
      step3Title: '3. Valgfrie startpakker (kun hvis du vil)',
      step3Desc:
        'Foretrekker du ferdige maler å teste med? Legg dem inn med ett klikk her:',
      starterKitchenBtn: 'Klargjør kjøkkenplasseringer',
      starterRecipesBtn: 'Legg inn 7 startoppskrifter',
      starterTasksBtn: 'Legg inn husarbeidsmaler',
      locationCreatedToast: 'Opprettet første plassering',
      kitchenSeededToast: 'Kjøkkenplasseringer klargjort.',
      recipesSeededToast: 'Startoppskrifter lagt inn.',
      tasksSeededToast: 'Standard oppgavemaler lagt inn.',
    },
    today: {
      title: 'I dag',
      subtitle: 'Rolig oversikt på tvers av hjem, oppgaver, mat og handleliste',
      startFromScratchBtn: 'Nytt tomt Space',
      alertsTitle: 'Trenger oppmerksomhet',
      noAlerts: 'Ingen utløps-, garanti- eller servicevarsler akkurat nå.',
      tasksTitle: 'Oppgaver klare nå',
      noReadyTasks: 'Ingen åpne oppgaver akkurat nå.',
      mealsTitle: 'Mat & middag',
      plannedToday: 'Planlagt i dag',
      suggestedRecipes: 'Forslag fra beholdningen',
      noMealsOrRecipes: 'Ingen planlagte måltider eller oppskrifter ennå.',
      shoppingTitle: 'Handleliste',
      shoppingEmpty: 'Handlelisten er tom.',
      shoppingSummary: 'på listen',
      quickAddShoppingPlaceholder: 'Legg til på handlelisten (Enter)...',
      quickAddShoppingSuccess: 'Lagt til på handlelisten',
      openAlerts: 'Se i Mat',
      openTasks: 'Åpne Oppgaver',
      openFood: 'Åpne Mat',
      openShopping: 'Åpne Handleliste',
    },
    inventory: {
      containerTree: 'Plasseringer',
      newRoot: 'Nytt sted',
      filterContainers: 'Filtrer plasseringer...',
      noContainerSelected: 'Ingen plassering valgt',
      noContainerSelectedDesc:
        'Velg en plassering eller boks i treet til venstre for å se innholdet.',
      addSubContainer: 'Ny underboks',
      addItem: 'Ny gjenstand',
      subContainers: 'Underplasseringer',
      storedItems: 'Registrerte gjenstander',
      quickCapturePlaceholder: 'Legg til gjenstand her (trykk Enter)...',
      quickCaptureAdded: 'La til gjenstand',
      hideFood: 'Skjul matvarer',
      showFood: 'Vis matvarer',
      showInactive: 'Vis brukte/arkiverte',
      hideInactive: 'Skjul brukte/arkiverte',
      filterItemsPlaceholder: 'Filtrer gjenstander...',
      emptyContainer: 'Denne plasseringen er foreløpig tom.',
      addFirstItem: 'Legg til første gjenstand',
      noItemsMatch: 'Ingen gjenstander passer med søket',
      selectedBadge: 'Valgt',
      selectedResultBadge: 'Søketreff',
      addToShoppingList: 'Legg på handleliste',
      moveItem: 'Flytt gjenstand',
      tasksCount: 'oppgave(r)',
      editContainerTitle: 'Rediger plassering eller hierarki',
      moveContainerTitle: 'Flytt plassering til annet sted',
      dropToMoveHere: 'Slipp for å flytte hit',
      doesNotFit: 'Passer ikke',
      placeHere: 'Plasser her',
      inParent: 'i',
    },
    food: {
      title: 'Mat & Holdbarhet',
      subtitle: 'Beholdning med holdbarhet, oppskrifter og måltidsplan',
      subTabs: {
        inventory: 'Beholdning',
        recipes: 'Oppskrifter',
        mealplan: 'Måltidsplan',
      },
      viewModes: {
        ingredients: 'Ingredienser',
        locations: 'Plasseringer',
        lots: 'Alle varer',
      },
      lotFilters: {
        ALL: 'Alle',
        OPENED: 'Åpnet',
        EXPIRING: 'Snart utløp',
        UNCONFIRMED: 'Ubekreftet',
      },
      quickPlaceholder: 'Registrer matvare (f.eks. Melk) og trykk Enter...',
      bootstrapKitchen: 'Klargjør kjøkken',
      templatesBtn: 'Matmaler',
      openBtn: 'Åpne',
      openedBtn: 'Åpnet',
      usedBtn: 'Brukt',
      wasteBtn: 'Matsvinn',
      unknownAllergens: 'Allergener ikke oppgitt',
      verifiedNoneAllergens: 'Bekreftet uten kjente allergener',
      declaredUnverifiedAllergens: 'Allergener (uverifisert)',
      verifiedContainsAllergens: 'Allergener',
    },
    tasks: {
      title: 'Oppgaver & KCS',
      subtitle: 'Hurtigregistrering, kjedede rutiner og kunnskapsbase',
      quickPlaceholder: 'Hurtiglogg: Skriv oppgavetittel og trykk Enter...',
      tabs: {
        readyNow: 'Klar nå',
        scheduledWaiting: 'Pågår / Venter',
        definitions: 'Kunnskapsbase & Maler',
      },
      emptyReady: 'Ingen åpne oppgaver akkurat nå!',
      emptyReadyHint:
        'Bruk hurtigloggen over, eller åpne Mer-menyen (⋮) → «Legg inn oppgavemaler» for å starte med ferdige maler.',
      doubleClickHint: 'Dobbeltklikk for å redigere detaljer og sjekkliste',
      openBounty: 'Åpen oppgave',
      snoozed: 'Utsatt',
      chainedBonus: 'Tidskritisk kjede (+20%)',
      lowStock: 'Lav beholdning',
      completeBtn: 'Fullfør',
      claimBtn: 'Ta oppgave',
      snoozeBtn: 'Utsett',
      skipBtn: 'Hopp over',
    },
    procurement: {
      title: 'Handleliste & Restock',
      subtitle: 'Planlegg kjøp, kryss av i butikk og motta rett i lageret',
      quickPlaceholder: 'Legg til på handlelisten (f.eks. Melk) og trykk Enter...',
      tabs: {
        active: 'Aktiv',
        purchased: 'Kjøpt',
        history: 'Historikk',
      },
      allCategories: 'Alle kategorier',
      suggestionsTitle: 'Restock-forslag',
      emptyList: 'Handlelisten er tom',
      emptyListHint:
        'Skriv inn en vare øverst og trykk Enter, eller legg til varer rett fra Lager.',
      tapHint: 'Trykk på varen for å krysse av · Dobbeltklikk for å redigere',
      estimatedTotal: 'Estimert total',
      completeTrip: 'Fullfør handletur',
    },
    activity: {
      title: 'Aktivitetslogg',
      scopeSpace: 'Hele Space',
      scopeContainer: 'Valgt sted',
      scopeItem: 'Valgt ting',
      empty: 'Ingen hendelser registrert ennå.',
      justNow: 'Akkurat nå',
      loadMore: 'Last flere',
    },
    rewards: {
      title: 'Poengoversikt',
      members: 'Husstandsmedlemmer',
      noMembers: 'Ingen medlemmer registrert.',
      redeemTitle: 'Løs inn poeng',
      pointsLabel: 'Poeng',
      reasonPlaceholder: 'Hva løses poengene inn til?',
      redeemBtn: 'Løs inn',
      recentEvents: 'Siste poenghendelser',
      noEvents: 'Ingen poenghendelser ennå.',
    },
    alerts: {
      bannerTitle: 'Holdbarhet, garanti og servicevarsler',
      createTask: 'Lag oppgave',
      taskCreated: 'Opprettet vedlikeholdsoppgave',
      taskExists: 'Oppgave finnes allerede',
      serviceDue: 'Servicefrist',
      warrantyExpiring: 'Garanti utløper',
      openedPerishable: 'Åpnet ferskvare',
      useBy: 'Siste forbruk',
      expiryDate: 'Utløpsdato',
      expiredDaysAgo: 'Utløpt for {n} d siden',
      dueToday: 'Forfaller i dag',
      inOneDay: 'Om 1 dag',
      inDays: 'Om {n} dager',
    },
  },
  en: {
    common: {
      appName: 'Personal Resource Planner',
      appSubtitle: 'Unified overview of belongings, tasks, food & shopping',
      loading: 'Loading...',
      save: 'Save',
      cancel: 'Cancel',
      close: 'Close',
      edit: 'Edit',
      move: 'Move',
      add: 'Add',
      details: '+ Details',
      refresh: 'Refresh',
      searchPlaceholder: 'Search items or belongings...',
      filterPlaceholder: 'Filter...',
      noDescription: 'No description added.',
      updated: 'Updated',
      doubleClickToEdit: 'Double-click to edit',
      clickToViewActivity: 'Click to view activity',
      items: 'items',
      empty: 'Empty',
      language: 'Language',
      norwegian: 'Norsk',
      english: 'English',
      openModule: 'Open',
      all: 'All',
      yes: 'Yes',
      no: 'No',
      you: 'You',
    },
    nav: {
      today: 'Home & Today',
      todayShort: 'Today',
      inventory: 'Inventory & Boxes',
      inventoryShort: 'Inventory',
      food: 'Food & Expiry',
      foodShort: 'Food',
      tasks: 'Tasks & KCS',
      tasksShort: 'Tasks',
      procurement: 'Shopping List',
      procurementShort: 'Shopping',
      mobileNavLabel: 'Mobile navigation',
      searchItems: 'Search everything...',
      searchShortcutTitle: 'Global search across all items (Ctrl+K)',
      activity: 'Activity',
      showActivity: 'Show activity feed',
      hideActivity: 'Hide activity feed',
      showRewards: 'Show rewards ledger',
      hideRewards: 'Hide rewards ledger',
      switchToLight: 'Switch to light mode',
      switchToDark: 'Switch to dark mode',
      more: 'More',
    },
    moreMenu: {
      title: 'More actions',
      newEmptySpace: 'New empty Space',
      newEmptySpaceDesc: 'Start from scratch in a new home or workspace',
      refreshData: 'Refresh data',
      refreshDataDesc: 'Inventory, tasks, rewards and activity',
      importHA: 'Import from Home Assistant',
      importHADesc: 'Areas and devices from HA',
      requiresOwner: 'Requires OWNER access (space:import)',
      seedCatalog: 'Seed task templates',
      seedingCatalog: 'Seeding templates...',
      seedCatalogDesc: 'Starter household, KCS and chain templates',
      requiresWrite: 'Requires write access (space:write)',
      itemTemplates: 'Item templates',
      itemTemplatesDesc: 'Blueprints for fast capture',
      languageLabel: 'Language / Språk',
    },
    spaces: {
      spaceLabel: 'Space:',
      switchSpace: 'Switch or create Space',
      yourSpaces: 'Your Spaces',
      emptyBadge: 'Empty',
      containersCount: 'locations',
      itemsCount: 'items',
      newEmptySpace: 'New empty Space (start from scratch)',
      newSpacePlaceholder: 'Name (e.g. New Home, Sandbox)...',
      createSpace: 'Create empty Space',
      creatingSpace: 'Creating...',
      advancedSpaceId: 'Advanced: Switch by Space ID',
      enterSpaceIdPlaceholder: 'Paste Space UUID...',
      applyId: 'Switch',
      spaceCreatedToast: 'Created new empty Space',
      spaceSwitchedToast: 'Switched to Space',
      createFailed: 'Could not create Space',
    },
    onboarding: {
      badge: 'Start from scratch',
      title: 'Welcome to your empty Space',
      subtitle:
        'Start simple: add one storage location first, capture a few items by name only, and add details later when it matters.',
      step1Title: '1. Create your first room or storage area',
      step1Desc: 'Pick a quick preset or type your own name (press Enter).',
      locationPlaceholder: 'E.g. Storage Room, Kitchen, Garage...',
      createLocationBtn: 'Create location',
      presetsLabel: 'Quick picks:',
      presets: ['Storage', 'Kitchen', 'Garage', 'Office'],
      step2Title: '2. Quick-capture items straight into the list',
      step2Desc:
        'Once your location is created, type items one by one and press Enter — quantities and details can always wait.',
      step3Title: '3. Optional starter packs (only if you want)',
      step3Desc:
        'Prefer pre-built examples to explore? Add them in one click:',
      starterKitchenBtn: 'Prepare kitchen zones',
      starterRecipesBtn: 'Add 7 starter recipes',
      starterTasksBtn: 'Add household task templates',
      locationCreatedToast: 'Created your first location',
      kitchenSeededToast: 'Kitchen locations prepared.',
      recipesSeededToast: 'Starter recipes added.',
      tasksSeededToast: 'Household task templates added.',
    },
    today: {
      title: 'Today',
      subtitle: 'Calm overview across belongings, tasks, food and shopping',
      startFromScratchBtn: 'New empty Space',
      alertsTitle: 'Needs attention',
      noAlerts: 'No expiry, warranty or service alerts right now.',
      tasksTitle: 'Tasks ready now',
      noReadyTasks: 'No open tasks right now.',
      mealsTitle: 'Meals & Food',
      plannedToday: 'Planned today',
      suggestedRecipes: 'Suggested from pantry',
      noMealsOrRecipes: 'No planned meals or recipes yet.',
      shoppingTitle: 'Shopping List',
      shoppingEmpty: 'Your shopping list is empty.',
      shoppingSummary: 'active items',
      quickAddShoppingPlaceholder: 'Add to shopping list (Enter)...',
      quickAddShoppingSuccess: 'Added to shopping list',
      openAlerts: 'View in Food',
      openTasks: 'Open Tasks',
      openFood: 'Open Food',
      openShopping: 'Open Shopping',
    },
    inventory: {
      containerTree: 'Locations',
      newRoot: 'New Root',
      filterContainers: 'Filter locations...',
      noContainerSelected: 'No location selected',
      noContainerSelectedDesc:
        'Select a room, shelf or box from the tree on the left to inspect its items.',
      addSubContainer: 'Add Sub-container',
      addItem: 'Add Item',
      subContainers: 'Sub-containers',
      storedItems: 'Stored Items',
      quickCapturePlaceholder: 'Add an item here (press Enter)...',
      quickCaptureAdded: 'Item added',
      hideFood: 'Hide food items',
      showFood: 'Show food items',
      showInactive: 'Show consumed/archived',
      hideInactive: 'Hide consumed/archived',
      filterItemsPlaceholder: 'Filter items...',
      emptyContainer: 'This location is currently empty.',
      addFirstItem: 'Add First Item',
      noItemsMatch: 'No items match your filter',
      selectedBadge: 'Selected',
      selectedResultBadge: 'Match',
      addToShoppingList: 'Add to shopping list',
      moveItem: 'Move item',
      tasksCount: 'task(s)',
      editContainerTitle: 'Edit container details or hierarchy',
      moveContainerTitle: 'Move container to another parent or root',
      dropToMoveHere: 'Drop to move inside',
      doesNotFit: 'Does not fit',
      placeHere: 'Place here',
      inParent: 'in',
    },
    food: {
      title: 'Food & Expiry',
      subtitle: 'Pantry inventory with expiry tracking, recipes and meal plan',
      subTabs: {
        inventory: 'Pantry',
        recipes: 'Recipes',
        mealplan: 'Meal Plan',
      },
      viewModes: {
        ingredients: 'Ingredients',
        locations: 'Locations',
        lots: 'All Lots',
      },
      lotFilters: {
        ALL: 'All',
        OPENED: 'Opened',
        EXPIRING: 'Expiring soon',
        UNCONFIRMED: 'Unconfirmed',
      },
      quickPlaceholder: 'Quick-add food item (e.g. Milk) and press Enter...',
      bootstrapKitchen: 'Prepare Kitchen',
      templatesBtn: 'Food Templates',
      openBtn: 'Open',
      openedBtn: 'Opened',
      usedBtn: 'Used',
      wasteBtn: 'Waste',
      unknownAllergens: 'Allergens not specified',
      verifiedNoneAllergens: 'Verified allergen-free',
      declaredUnverifiedAllergens: 'Allergens (unverified)',
      verifiedContainsAllergens: 'Allergens',
    },
    tasks: {
      title: 'Tasks & KCS',
      subtitle: 'Quick capture, chained routines and reusable knowledge base',
      quickPlaceholder: 'Quick log: Type task title and press Enter...',
      tabs: {
        readyNow: 'Ready Now',
        scheduledWaiting: 'In Progress / Waiting',
        definitions: 'Knowledge Base & Templates',
      },
      emptyReady: 'No open tasks right now!',
      emptyReadyHint:
        'Use the quick log above, or open the More menu (⋮) → "Seed task templates" to load starter chores.',
      doubleClickHint: 'Double-click any task to edit details and checklist',
      openBounty: 'Open Task',
      snoozed: 'Snoozed',
      chainedBonus: 'Time-critical chain (+20%)',
      lowStock: 'Low stock',
      completeBtn: 'Complete',
      claimBtn: 'Claim',
      snoozeBtn: 'Snooze',
      skipBtn: 'Skip',
    },
    procurement: {
      title: 'Shopping List & Restock',
      subtitle: 'Plan purchases, check off in store and receive straight into stock',
      quickPlaceholder: 'Add to shopping list (e.g. Milk) and press Enter...',
      tabs: {
        active: 'Active',
        purchased: 'Purchased',
        history: 'History',
      },
      allCategories: 'All categories',
      suggestionsTitle: 'Restock Suggestions',
      emptyList: 'Shopping list is empty',
      emptyListHint:
        'Type an item above and press Enter, or add items directly from Inventory.',
      tapHint: 'Tap an item to check off · Double-click to edit',
      estimatedTotal: 'Estimated total',
      completeTrip: 'Complete trip',
    },
    activity: {
      title: 'Activity Feed',
      scopeSpace: 'Entire Space',
      scopeContainer: 'Selected Location',
      scopeItem: 'Selected Item',
      empty: 'No events recorded yet.',
      justNow: 'Just now',
      loadMore: 'Load more',
    },
    rewards: {
      title: 'Rewards Ledger',
      members: 'Household Members',
      noMembers: 'No members registered.',
      redeemTitle: 'Redeem Points',
      pointsLabel: 'Points',
      reasonPlaceholder: 'What are you redeeming points for?',
      redeemBtn: 'Redeem',
      recentEvents: 'Recent Point Events',
      noEvents: 'No reward events yet.',
    },
    alerts: {
      bannerTitle: 'Expiry, warranty and service alerts',
      createTask: 'Create task',
      taskCreated: 'Created maintenance task',
      taskExists: 'Task already exists',
      serviceDue: 'Service due',
      warrantyExpiring: 'Warranty expiring',
      openedPerishable: 'Opened perishable',
      useBy: 'Use by',
      expiryDate: 'Best before',
      expiredDaysAgo: 'Expired {n}d ago',
      dueToday: 'Due today',
      inOneDay: 'In 1 day',
      inDays: 'In {n} days',
    },
  },
};

const ITEM_STATUS_LABELS: Record<Locale, Record<string, string>> = {
  no: {
    AVAILABLE: 'Tilgjengelig',
    IN_USE: 'I bruk',
    CONSUMED: 'Brukt opp',
    LOST: 'Mistet',
    DAMAGED: 'Skadet',
    DISPOSED: 'Avhendet',
    ARCHIVED: 'Arkivert',
    MAINTENANCE: 'Vedlikehold',
    RESERVED: 'Reservert',
    BORROWED: 'Utlånt',
    STORED: 'Lagret',
  },
  en: {
    AVAILABLE: 'Available',
    IN_USE: 'In use',
    CONSUMED: 'Consumed',
    LOST: 'Lost',
    DAMAGED: 'Damaged',
    DISPOSED: 'Disposed',
    ARCHIVED: 'Archived',
    MAINTENANCE: 'Maintenance',
    RESERVED: 'Reserved',
    BORROWED: 'Borrowed',
    STORED: 'Stored',
  },
};

const CONTAINER_TYPE_LABELS: Record<Locale, Record<string, string>> = {
  no: {
    LOCATION: 'Område',
    FURNITURE: 'Møbel',
    CONTAINER: 'Boks',
    BOX: 'Boks',
    BAG: 'Veske / Bag',
  },
  en: {
    LOCATION: 'Location',
    FURNITURE: 'Furniture',
    CONTAINER: 'Container',
    BOX: 'Box',
    BAG: 'Bag',
  },
};

const EVENT_TYPE_LABELS: Record<Locale, Record<string, string>> = {
  no: {
    CONTAINER_CREATED: 'Plassering opprettet',
    CONTAINER_UPDATED: 'Plassering oppdatert',
    CONTAINER_MOVED: 'Plassering flyttet',
    ITEM_CREATED: 'Gjenstand lagt til',
    ITEM_UPDATED: 'Gjenstand oppdatert',
    ITEM_MOVED: 'Gjenstand flyttet',
    HA_IMPORT_COMPLETED: 'HA-import fullført',
    SPACE_OWNERSHIP_INITIALIZED: 'Space opprettet',
    SPACE_OWNERSHIP_TRANSFERRED: 'Space-eierskap overført',
    TASK_DEFINITION_CREATED: 'Oppgavemal opprettet',
    TASK_DEFINITION_UPDATED: 'Oppgavemal oppdatert',
    TASK_FOLLOWUP_RULE_CREATED: 'Oppfølgingskjede koblet',
    TASK_INSTANCE_CREATED: 'Oppgave klar',
    TASK_INSTANCE_PROMOTED: 'Oppgave promotert',
    TASK_INSTANCE_CLAIMED: 'Oppgave tatt',
    TASK_INSTANCE_COMPLETED: 'Oppgave fullført',
    TASK_INSTANCE_SNOOZED: 'Oppgave utsatt',
    TASK_INSTANCE_SKIPPED: 'Oppgave hoppet over',
    REWARD_REDEEMED: 'Poeng innløst',
    TASK_CATALOG_SEEDED: 'Oppgavekatalog lagt inn',
    PROCUREMENT_SUGGESTED: 'Restock foreslått',
    PROCUREMENT_CREATED: 'Lagt til på handleliste',
    PROCUREMENT_UPDATED: 'Handlelistevare oppdatert',
    PROCUREMENT_RECEIVED: 'Vare mottatt på lager',
    PROCUREMENT_ITEM_CREATED: 'Lagt til på handleliste',
    PROCUREMENT_ITEM_UPDATED: 'Handlelistevare oppdatert',
    PROCUREMENT_ITEM_RECEIVED: 'Vare mottatt på lager',
    SHOPPING_TRIP_COMPLETED: 'Handletur fullført',
    ITEM_TEMPLATE_CREATED: 'Mal opprettet',
    ITEM_TEMPLATE_UPDATED: 'Mal oppdatert',
    ITEM_TEMPLATE_DELETED: 'Mal slettet',
    ITEM_TEMPLATE_SEEDED: 'Maler lagt inn',
    ITEM_TEMPLATES_SEEDED: 'Maler lagt inn',
    FOOD_CONSUMED: 'Mat forbrukt',
    FOOD_WASTED: 'Matsvinn registrert',
    FOOD_OPENED: 'Matvare åpnet',
    FOOD_PRECISION_UPDATED: 'Mengdepresisjon oppdatert',
    LIFECYCLE_ALERT_TASK_CREATED: 'Vedlikeholdsoppgave opprettet',
    RECIPE_CREATED: 'Oppskrift opprettet',
    RECIPE_UPDATED: 'Oppskrift oppdatert',
    RECIPE_DELETED: 'Oppskrift slettet',
    RECIPES_SEEDED: 'Oppskrifter lagt inn',
    RECIPE_COOKED: 'Matrett tilberedt',
    RECIPE_TASK_LINKED: 'Oppskrift koblet til oppgave',
    MEAL_PLAN_CREATED: 'Måltid planlagt',
    MEAL_PLAN_UPDATED: 'Måltidsplan oppdatert',
    MEAL_PLAN_ENTRY_CREATED: 'Måltid planlagt',
    MEAL_PLAN_ENTRY_UPDATED: 'Måltid oppdatert',
    MEAL_PLAN_ENTRY_DELETED: 'Måltid fjernet',
  },
  en: {
    CONTAINER_CREATED: 'Location Created',
    CONTAINER_UPDATED: 'Location Updated',
    CONTAINER_MOVED: 'Location Moved',
    ITEM_CREATED: 'Item Added',
    ITEM_UPDATED: 'Item Updated',
    ITEM_MOVED: 'Item Moved',
    HA_IMPORT_COMPLETED: 'HA Import Completed',
    SPACE_OWNERSHIP_INITIALIZED: 'Space Created',
    SPACE_OWNERSHIP_TRANSFERRED: 'Space Ownership Transferred',
    TASK_DEFINITION_CREATED: 'Task Template Created',
    TASK_DEFINITION_UPDATED: 'Task Template Updated',
    TASK_FOLLOWUP_RULE_CREATED: 'Follow-up Chain Linked',
    TASK_INSTANCE_CREATED: 'Task Ready',
    TASK_INSTANCE_PROMOTED: 'Task Promoted',
    TASK_INSTANCE_CLAIMED: 'Task Claimed',
    TASK_INSTANCE_COMPLETED: 'Task Completed',
    TASK_INSTANCE_SNOOZED: 'Task Snoozed',
    TASK_INSTANCE_SKIPPED: 'Task Skipped',
    REWARD_REDEEMED: 'Reward Redeemed',
    TASK_CATALOG_SEEDED: 'Task Catalog Seeded',
    PROCUREMENT_SUGGESTED: 'Restock Suggested',
    PROCUREMENT_CREATED: 'Added to Shopping List',
    PROCUREMENT_UPDATED: 'Shopping Item Updated',
    PROCUREMENT_RECEIVED: 'Item Received',
    PROCUREMENT_ITEM_CREATED: 'Added to Shopping List',
    PROCUREMENT_ITEM_UPDATED: 'Shopping Item Updated',
    PROCUREMENT_ITEM_RECEIVED: 'Item Received',
    SHOPPING_TRIP_COMPLETED: 'Shopping Trip Completed',
    ITEM_TEMPLATE_CREATED: 'Template Created',
    ITEM_TEMPLATE_UPDATED: 'Template Updated',
    ITEM_TEMPLATE_DELETED: 'Template Deleted',
    ITEM_TEMPLATE_SEEDED: 'Templates Seeded',
    ITEM_TEMPLATES_SEEDED: 'Templates Seeded',
    FOOD_CONSUMED: 'Food Consumed',
    FOOD_WASTED: 'Food Waste Logged',
    FOOD_OPENED: 'Food Opened',
    FOOD_PRECISION_UPDATED: 'Precision Updated',
    LIFECYCLE_ALERT_TASK_CREATED: 'Alert Task Created',
    RECIPE_CREATED: 'Recipe Created',
    RECIPE_UPDATED: 'Recipe Updated',
    RECIPE_DELETED: 'Recipe Deleted',
    RECIPES_SEEDED: 'Recipes Seeded',
    RECIPE_COOKED: 'Recipe Cooked',
    RECIPE_TASK_LINKED: 'Recipe Linked to Task',
    MEAL_PLAN_CREATED: 'Meal Planned',
    MEAL_PLAN_UPDATED: 'Meal Plan Updated',
    MEAL_PLAN_ENTRY_CREATED: 'Meal Planned',
    MEAL_PLAN_ENTRY_UPDATED: 'Meal Updated',
    MEAL_PLAN_ENTRY_DELETED: 'Meal Removed',
  },
};

export function translateItemStatus(locale: Locale, status: string): string {
  const key = (status || '').toUpperCase();
  return ITEM_STATUS_LABELS[locale][key] || status;
}

export function translateContainerType(locale: Locale, type: string): string {
  const key = (type || '').toUpperCase();
  return CONTAINER_TYPE_LABELS[locale][key] || type;
}

export function translateEventType(locale: Locale, eventType: string): string | null {
  return EVENT_TYPE_LABELS[locale][eventType] || null;
}
