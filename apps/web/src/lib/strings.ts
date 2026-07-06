/**
 * Chaînes UI centralisées (français d'abord, structure prête pour l'i18n).
 * Toute chaîne visible dans l'interface DOIT venir d'ici.
 */
export const strings = {
  app: {
    name: 'Omniscia',
    tagline: 'La mémoire vive de vos connaissances',
  },

  common: {
    loading: 'Chargement…',
    cancel: 'Annuler',
    close: 'Fermer',
    create: 'Créer',
    save: 'Enregistrer',
    delete: 'Supprimer',
    retry: 'Réessayer',
    add: 'Ajouter',
    comingSoon: 'à venir',
    openMenu: 'Ouvrir le menu',
    optional: 'optionnel',
  },

  errors: {
    invalid_credentials: 'Identifiants invalides',
    rate_limited: 'Trop de tentatives, réessayez dans une minute',
    last_admin: 'Impossible : il doit rester au moins un administrateur actif',
    email_taken: 'Un compte existe déjà avec cet email',
    name_taken: 'Ce nom est déjà utilisé',
    forbidden: 'Vous n’avez pas les droits nécessaires pour cette action',
    not_found: 'Ressource introuvable',
    validation_error: 'Certains champs sont invalides, vérifiez votre saisie',
    file_too_large: 'Fichier trop volumineux : la limite configurée est dépassée',
    unsupported_format: 'Format de fichier non pris en charge',
    sync_in_progress: 'Une synchronisation est déjà en cours pour cette source',
    llm_required:
      'Cette fonction nécessite un modèle d’enrichissement configuré',
    extract_in_progress:
      'Une extraction d’entités est déjà en cours sur ce périmètre',
    network: 'Connexion au serveur impossible, vérifiez votre réseau',
    unknown: 'Une erreur est survenue, veuillez réessayer',
  } as Record<string, string>,

  nav: {
    main: 'Navigation principale',
    sections: 'Sections',
    admin: 'Administration',
    chat: 'Chat',
    library: 'Bibliothèque',
    graph: 'Graphe',
    connectors: 'Connecteurs',
    collections: 'Collections',
    dashboard: 'Tableau de bord',
    users: 'Utilisateurs',
    settings: 'Fournisseurs',
    webSettings: 'Recherche web',
  },

  roles: {
    admin: 'Administrateur',
    member: 'Membre',
    viewer: 'Lecteur',
  },

  theme: {
    toDark: 'Activer le thème sombre',
    toLight: 'Activer le thème clair',
  },

  auth: {
    subtitle: 'Connectez-vous pour accéder à votre espace de connaissances',
    email: 'Adresse email',
    password: 'Mot de passe',
    submit: 'Se connecter',
    logout: 'Se déconnecter',
    userMenu: 'Menu utilisateur',
  },

  collections: {
    title: 'Collections',
    description: 'Les périmètres qui organisent vos connaissances et leurs accès.',
    newCollection: 'Nouvelle collection',
    emptyTitle: 'Aucune collection',
    emptyDescriptionAdmin:
      'Créez votre première collection pour organiser les documents et leurs accès.',
    emptyDescriptionMember:
      'Vous n’appartenez à aucune collection pour le moment. Contactez un administrateur.',
    loadError: 'Impossible de charger les collections',
    nameLabel: 'Nom',
    descriptionLabel: 'Description',
    createTitle: 'Nouvelle collection',
    createDescription: 'Un périmètre de connaissances avec ses propres accès.',
    renameTitle: 'Modifier la collection',
    renameDescription: 'Renommez la collection ou ajustez sa description.',
    rename: 'Renommer',
    manageMembers: 'Gérer les membres',
    deleteTitle: 'Supprimer la collection',
    deleteConfirm: (name: string) =>
      `Supprimer « ${name} » ? Les membres perdront l’accès à son contenu. Cette action est définitive.`,
    membersTitle: (name: string) => `Membres — ${name}`,
    membersDescription: 'Les utilisateurs listés ici voient le contenu de la collection.',
    noMembers: 'Aucun membre pour le moment.',
    selectUser: 'Sélectionner un utilisateur…',
    selectUserLabel: 'Utilisateur à ajouter',
    removeMember: (email: string) => `Retirer ${email}`,
    created: 'Collection créée',
    updated: 'Collection mise à jour',
    deleted: 'Collection supprimée',
    memberAdded: 'Membre ajouté',
    memberRemoved: 'Membre retiré',
    noDescription: 'Aucune description',
    memberCount: (n: number) =>
      n === 0 ? 'Aucun membre' : n === 1 ? '1 membre' : `${n} membres`,
    createdOn: (date: string) => `Créée le ${date}`,
  },

  users: {
    title: 'Utilisateurs',
    description: 'Gérez les comptes et leurs rôles.',
    newUser: 'Nouvel utilisateur',
    emptyTitle: 'Aucun utilisateur',
    loadError: 'Impossible de charger les utilisateurs',
    colEmail: 'Email',
    colName: 'Nom',
    colRole: 'Rôle',
    colStatus: 'Statut',
    colActions: 'Actions',
    active: 'Actif',
    inactive: 'Désactivé',
    deactivate: 'Désactiver',
    reactivate: 'Réactiver',
    roleItem: (label: string) => `Rôle : ${label}`,
    createTitle: 'Nouvel utilisateur',
    createDescription: 'Le compte pourra se connecter immédiatement avec ce mot de passe.',
    emailLabel: 'Adresse email',
    nameLabel: 'Nom affiché',
    passwordLabel: 'Mot de passe initial',
    roleLabel: 'Rôle',
    created: 'Utilisateur créé',
    updated: 'Utilisateur mis à jour',
  },

  docTypes: {
    pdf: 'PDF',
    office: 'Bureautique',
    text: 'Texte',
    image: 'Image',
    audio: 'Audio',
    video: 'Vidéo',
    code: 'Code',
  },

  library: {
    title: 'Bibliothèque',
    description: 'Tous les documents ingérés, consultables par collection.',
    importCta: 'Importer des documents',
    importTitle: 'Importer des documents',
    importDescription:
      'Choisissez une collection puis déposez vos fichiers : chacun sera ingéré individuellement.',
    collectionLabel: 'Collection',
    selectCollection: 'Sélectionner une collection…',
    dropzoneLabel: 'Déposez des fichiers ici ou cliquez pour parcourir',
    dropzoneHint: 'PDF, Word, PowerPoint, Excel, Markdown, texte, image, audio, vidéo',
    fileCount: (n: number) =>
      n === 1 ? '1 fichier sélectionné' : `${n} fichiers sélectionnés`,
    removeFile: (name: string) => `Retirer ${name}`,
    submitImport: 'Importer',
    uploadSuccess: (n: number) =>
      n === 1 ? '1 document en cours d’ingestion' : `${n} documents en cours d’ingestion`,
    filterType: 'Filtrer par type de document',
    filterCollection: 'Filtrer par collection',
    filterStatus: 'Filtrer par état',
    searchLabel: 'Rechercher un document par titre',
    searchPlaceholder: 'Rechercher un titre…',
    allTypes: 'Tous les types',
    allCollections: 'Toutes les collections',
    allStatuses: 'Tous les états',
    statusActive: 'Actif',
    statusRemoved: 'Retiré',
    emptyTitle: 'Aucun document',
    emptyDescription:
      'Importez vos premiers documents pour construire votre base de connaissances.',
    loadError: 'Impossible de charger les documents',
    loadMore: 'Charger plus',
    locationsCount: (n: number) =>
      n === 1 ? '1 localisation' : `${n} localisations`,
    versionLabel: (n: number) => `v${n}`,
    addedOn: (date: string) => `Ajouté le ${date}`,
    ingestingBanner: (n: number) =>
      n === 1
        ? 'Ingestion en cours : 1 document'
        : `Ingestion en cours : ${n} documents`,
    viewQueue: 'Voir la file d’ingestion',
  },

  document: {
    back: 'Retour à la bibliothèque',
    loadError: 'Impossible de charger le document',
    metaTitle: 'Métadonnées',
    typeLabel: 'Type',
    collectionLabel: 'Collection',
    statusLabel: 'État',
    statusActive: 'Actif',
    statusRemoved: 'Retiré',
    createdLabel: 'Créé le',
    updatedLabel: 'Mis à jour le',
    locationsTitle: 'Localisations',
    noLocations: 'Aucune localisation connue.',
    lastSeen: (date: string) => `Vu le ${date}`,
    versionsTitle: 'Versions',
    versionItem: (n: number) => `Version ${n}`,
    currentVersion: 'courante',
    chunksTitle: 'Passages',
    chunksCount: (n: number) => (n === 1 ? '1 passage' : `${n} passages`),
    noChunks: 'Aucun passage pour ce document.',
    chunksLoadError: 'Impossible de charger les passages',
    pageLabel: (n: number) => `Page ${n}`,
    seeMore: 'Voir plus',
    seeLess: 'Voir moins',
    duplicate: 'doublon',
    chunkKinds: {
      text: 'texte',
      table: 'tableau',
      code: 'code',
      image: 'image',
      av: 'audio/vidéo',
    } as Record<string, string>,
  },

  connectors: {
    title: 'Connecteurs',
    description: 'La file d’ingestion et les sources qui alimentent vos collections.',
    queueTitle: 'File d’ingestion',
    queueEmpty: 'Aucun document dans la file d’ingestion.',
    queueLoadError: 'Impossible de charger la file d’ingestion',
    jobStatus: {
      pending: 'En attente',
      running: 'En cours',
      done: 'Terminé',
      failed: 'Échec',
    },
    stages: {
      fetch: 'Récupération',
      extract: 'Extraction',
      chunk: 'Découpage',
      enrich: 'Enrichissement',
      index: 'Indexation',
    } as Record<string, string>,
    progressLabel: (filename: string) => `Progression — ${filename}`,
    showError: 'Voir l’erreur',
    retryJob: 'Relancer',
    retryLabel: (filename: string) => `Relancer ${filename}`,
    retryStarted: 'Relance demandée',
    sourcesTitle: 'Sources',
    sourcesEmptyTitle: 'Aucune source configurée',
    sourcesEmptyDescriptionAdmin:
      'Connectez un dossier surveillé, un dépôt Git ou un Google Drive pour alimenter vos collections en continu.',
    sourcesEmptyDescriptionReader:
      'Aucune source ne vous est encore rattachée. Les uploads manuels apparaissent dans la file ci-dessus.',
    sourcesLoadError: 'Impossible de charger les sources',
    sourceStatus: {
      active: 'Active',
      paused: 'En pause',
      error: 'Erreur',
    },
    connectorNames: {
      upload: 'Upload manuel',
      folder: 'Dossier surveillé',
      git: 'Dépôt Git',
      gdrive: 'Google Drive',
    } as Record<string, string>,
    lastSync: (date: string) => `Dernière synchronisation : ${date}`,
    neverSynced: 'Jamais synchronisée',
    syncing: 'Synchronisation en cours',

    // Ajout d'une source
    addSource: 'Ajouter une source',
    addSourceTitle: 'Ajouter une source',
    pickConnectorDescription: 'Choisissez le type de source à connecter à une collection.',
    configureConnectorTitle: (connector: string) => `Configurer — ${connector}`,
    configureConnectorDescription:
      'Renseignez les paramètres de connexion, la collection cible et une planification optionnelle.',
    connectorDescriptions: {
      folder: 'Un dossier local surveillé : tout fichier ajouté est ingéré automatiquement.',
      git: 'Un dépôt Git : le code est découpé par unité logique, les documents du dépôt sont ingérés.',
      gdrive: 'Un espace Google Drive synchronisé en delta, après autorisation de votre part.',
    } as Record<string, string>,
    back: 'Retour',
    sourceNameLabel: 'Nom de la source',
    sourceNameHint: 'Un libellé clair pour retrouver cette source (ex. « Drive équipe finance »).',
    collectionLabel: 'Collection cible',
    selectCollection: 'Sélectionner une collection…',
    scheduleLabel: 'Planification',
    scheduleHint: 'Expression cron, ex. 0 * * * * — toutes les heures. Laissez vide pour manuel.',
    yesNo: (value: boolean) => (value ? 'Oui' : 'Non'),
    createSource: 'Créer la source',
    sourceCreated: 'Source créée',
    sourceInvalid: 'Configuration invalide, vérifiez les champs signalés.',

    // Édition
    editSource: 'Modifier',
    editSourceTitle: (name: string) => `Modifier — ${name}`,
    editSourceDescription: 'Ajustez le nom, la configuration ou la planification de la source.',
    sourceUpdated: 'Source mise à jour',

    // Actions
    syncNow: 'Synchroniser maintenant',
    syncStarted: 'Synchronisation lancée',
    syncAlreadyRunning: 'Synchronisation déjà en cours',
    pause: 'Mettre en pause',
    resume: 'Reprendre',
    sourcePaused: 'Source mise en pause',
    sourceResumed: 'Source reprise',
    deleteSource: 'Supprimer',
    deleteSourceTitle: 'Supprimer la source',
    deleteSourceConfirm: (name: string) =>
      `Supprimer « ${name} » ? Ses exécutions disparaissent. Les documents restent, sauf ceux ` +
      `qui n’ont plus aucune autre localisation : ceux-là seront retirés du service.`,
    sourceDeleted: 'Source supprimée',
    sourceMenu: (name: string) => `Actions — ${name}`,

    // Statistiques de sync
    statDiscovered: 'découverts',
    statIngested: 'ingérés',
    statRemoved: 'retirés',
    statFailed: 'échecs',
    syncStats: (stats: { discovered?: number; ingested?: number; removed?: number; failed?: number }) => {
      const parts: string[] = [];
      if (stats.discovered != null) parts.push(`${stats.discovered} découverts`);
      if (stats.ingested != null) parts.push(`${stats.ingested} ingérés`);
      if (stats.removed != null) parts.push(`${stats.removed} retirés`);
      if (stats.failed != null) parts.push(`${stats.failed} échecs`);
      return parts.join(' · ');
    },

    // Runs
    runsToggle: 'Historique des synchronisations',
    runsLoadError: 'Impossible de charger les exécutions',
    runsEmpty: 'Aucune synchronisation pour cette source.',
    runStatus: {
      running: 'En cours',
      success: 'Réussie',
      error: 'En erreur',
    } as Record<string, string>,
    runDuration: (seconds: number) => {
      if (seconds < 60) return `${seconds} s`;
      const m = Math.floor(seconds / 60);
      const s = seconds % 60;
      return s === 0 ? `${m} min` : `${m} min ${s} s`;
    },
    runOngoing: 'en cours',
    showRunError: 'Voir l’erreur',
    hideRunError: 'Masquer l’erreur',

    // Google Drive
    gdriveAuthTitle: 'Autorisation requise',
    gdriveAuthDescription:
      'Ouvrez le lien d’autorisation Google, accordez l’accès, puis collez le code obtenu ci-dessous.',
    gdriveOpenAuth: 'Ouvrir l’autorisation Google',
    gdriveCodeLabel: 'Coller le code',
    gdriveCodePlaceholder: 'Code d’autorisation…',
    gdriveAuthorize: 'Autoriser',
    gdriveAuthorized: 'Google Drive autorisé',
  },

  placeholder: {
    title: 'Bientôt disponible',
    description: 'Cette section arrivera dans une prochaine version d’Omniscia.',
  },

  chat: {
    title: 'Chat',
    // Barre latérale des conversations
    conversationsLabel: 'Conversations',
    newConversation: 'Nouvelle conversation',
    untitled: 'Conversation sans titre',
    conversationsLoadError: 'Impossible de charger les conversations',
    noConversations: 'Aucune conversation pour le moment.',
    selectConversation: (title: string) => `Ouvrir « ${title} »`,

    // Gestion des conversations (US3)
    conversationMenu: (title: string) => `Actions — ${title}`,
    rename: 'Renommer',
    renameLabel: 'Nouveau titre de la conversation',
    renameSave: 'Valider le renommage',
    renameCancel: 'Annuler le renommage',
    renamed: 'Conversation renommée',
    deleteConversation: 'Supprimer',
    deleteConversationTitle: 'Supprimer la conversation',
    deleteConversationConfirm: (title: string) =>
      `Supprimer « ${title} » ? Son historique sera définitivement perdu.`,
    conversationDeleted: 'Conversation supprimée',

    // Périmètre (scope) de la conversation (US3)
    scopeButtonAll: 'Périmètre : toutes mes collections',
    scopeButtonSome: (n: number) =>
      n === 1 ? 'Périmètre : 1 collection' : `Périmètre : ${n} collections`,
    scopeLabel: 'Modifier le périmètre de recherche',
    scopeDialogTitle: 'Périmètre de la conversation',
    scopeDialogDescription:
      'Limitez la recherche à certaines de vos collections. Sans sélection, toutes vos collections sont interrogées.',
    scopeAllOption: 'Toutes mes collections',
    scopeNoCollections: 'Vous n’appartenez à aucune collection.',
    scopeStale: 'Périmètre partiellement obsolète : une collection a été supprimée.',
    scopeUpdated: 'Périmètre mis à jour',
    scopeSave: 'Appliquer',

    // Écran d'accueil (première conversation)
    welcomeTitle: 'Interrogez votre corpus',
    welcomeDescription:
      'Posez une question en langage naturel : la réponse cite ses sources, passage par passage.',
    examplesLabel: 'Exemples de questions',
    examples: [
      'Quels sont les résultats financiers du dernier trimestre ?',
      'Résume les décisions de la dernière réunion produit.',
      'Où est mentionné le code produit OMN-1005 ?',
    ],

    // Fil de discussion
    threadLabel: 'Fil de discussion',
    assistantLabel: 'Assistant',
    youLabel: 'Vous',
    thinking: 'Recherche dans le corpus…',
    interruptedBadge: 'Réponse interrompue',
    errorBadge: 'Réponse en erreur',
    regenerate: 'Relancer',
    suggestionsLabel: 'Questions de suivi',
    modelOnMessage: (label: string) => `Modèle : ${label}`,
    usageOnMessage: (tokens: number, cost: string) =>
      `${tokens} jetons · ${cost}`,
    copyCode: 'Copier le code',
    codeCopied: 'Code copié',

    // Zone de saisie
    inputLabel: 'Votre question',
    inputPlaceholder: 'Posez une question sur votre corpus…',
    send: 'Envoyer',
    stop: 'Arrêter',
    sendHint: 'Entrée pour envoyer, Maj+Entrée pour un saut de ligne',
    generationInProgress: 'Une réponse est déjà en cours de génération.',

    // Recherche approfondie (US3, FR-009)
    deepSearch: 'Recherche approfondie',
    deepSearchOn: 'Recherche approfondie activée',
    deepSearchOff: 'Recherche approfondie désactivée',
    deepSearchHint:
      'Enchaîne plusieurs recherches et corrélations, puis livre une synthèse citée.',
    planTitle: 'Plan de recherche',
    planTools: {
      search: 'Recherche',
      timeline: 'Chronologie',
      entity_map: 'Carte d’entité',
      related: 'Documents liés',
      finish: 'Synthèse',
    } as Record<string, string>,
    planStatus: {
      running: 'En cours',
      done: 'Terminée',
      empty: 'Aucun résultat',
      error: 'Erreur',
    } as Record<string, string>,
    planFound: (n: number) =>
      n === 0 ? 'aucun passage' : n === 1 ? '1 passage' : `${n} passages`,

    // Panneau sources
    sourcesLabel: 'Sources',
    sourcesToggle: 'Afficher ou masquer les sources',
    sourcesEmpty: 'Les sources de la réponse apparaîtront ici.',
    noSourcesUsed: 'Aucune source utilisée pour cette réponse.',
    providedNotCited: 'Fournie, non citée',
    openDocument: 'Ouvrir le document',
    citationBadgeLabel: (rank: number) => `Source ${rank}`,
    webCitationBadgeLabel: (rank: number) => `Source web ${rank}`,
    rankLabel: (rank: number) => `[${rank}]`,
    pageAnchor: (page: number) => `Page ${page}`,
    sectionAnchor: (path: string) => path,

    // Sections du panneau sources (005-web-agentique)
    sourcesSectionCorpus: 'Corpus',
    sourcesSectionWeb: 'Web',
    openWebPage: 'Ouvrir la page',
    // Lien externe web : annoncé « (nouvel onglet) » aux lecteurs d'écran (a11y).
    newTab: '(nouvel onglet)',
    openWebPageLabel: (title: string) => `Ouvrir « ${title} » dans un nouvel onglet`,

    // Interrupteur web dans l'en-tête (005-web-agentique)
    webToggleLabel: 'Recherche web',
    webToggleTooltip: 'Autorise la recherche Internet pour cette conversation',
    webToggleOn: 'Recherche web activée',
    webToggleOff: 'Recherche web désactivée',
    webEnabledBadge: 'Web',
    webEnabledToast: 'Recherche web activée pour cette conversation',
    webDisabledToast: 'Recherche web désactivée',

    // Indicateur de recherche web dans le fil (événement web_search)
    webSearchTitle: 'Recherche web',
    webSearching: 'Recherche web en cours…',
    webSearchQueries: 'Requêtes',
    webSearchDone: (n: number) =>
      n === 0 ? 'Aucun résultat web' : n === 1 ? '1 résultat web' : `${n} résultats web`,
    webSearchUnavailable:
      'Recherche web indisponible : réponse basée sur le corpus seul.',

    // Bouton « Étendre au web » (US1, force_web)
    extendToWeb: 'Étendre au web',
    extendToWebHint:
      'Rejoue votre question en complétant le corpus par une recherche Internet.',
    extendToWebUnavailable:
      'La recherche web n’est pas configurée. Demandez à votre administrateur de l’activer dans les réglages.',
    extendToWebSettingsLink: 'Ouvrir les réglages',

    // Sélecteur de modèle
    modelLabel: 'Modèle',
    modelSelectorLabel: 'Choisir le modèle de la conversation',
    modelUnavailable: 'indisponible',
    modelChanged: 'Modèle mis à jour',
    tierLabels: {
      quality: 'Qualité',
      speed: 'Vitesse',
      price: 'Prix',
    },
    tierValues: {
      low: 'faible',
      medium: 'moyen',
      high: 'élevé',
    } as Record<string, string>,
    localBadge: 'local',
    noModels: 'Aucun modèle disponible.',
    modelsLoadError: 'Impossible de charger les modèles',

    // Mode duel (US4)
    duel: 'Duel',
    duelLabel: 'Comparer deux modèles côte à côte',
    duelPickTitle: 'Choisir le second modèle',
    duelPickDescription:
      'La prochaine question sera envoyée aux deux modèles. Comparez, puis poursuivez avec celui de votre choix.',
    duelActiveBadge: (a: string, b: string) => `Duel : ${a} vs ${b}`,
    duelCancel: 'Quitter le duel',
    duelColumnLabel: (label: string) => `Réponse — ${label}`,
    duelContinue: 'Continuer avec celle-ci',
    duelChosen: 'La conversation reprend avec le modèle retenu.',
    duelSameModel: 'Choisissez un modèle différent du modèle courant.',

    // Erreurs de flux (codes du contrat SSE)
    errors: {
      provider_error: 'Le fournisseur du modèle a renvoyé une erreur. La conversation est intacte.',
      generation_in_progress: 'Une réponse est déjà en cours de génération.',
      content_too_long: 'Votre question dépasse la limite autorisée.',
      local_model_unavailable:
        'Le modèle local est indisponible : démarrez Ollama ou téléchargez le modèle.',
      invalid_key: 'La clé du fournisseur est invalide ou expirée.',
      deep_search_duel_conflict:
        'La recherche approfondie et le duel de modèles ne peuvent pas être combinés.',
      web_unavailable:
        'La recherche web n’est pas configurée ou n’est pas activée pour cette conversation.',
      quota_exceeded: 'Plafond de dépenses mensuel atteint.',
    } as Record<string, string>,

    // Garde de quota (006-admin-packaging) — message dédié dans le fil (402)
    quota: {
      title: 'Plafond de dépenses atteint',
      description:
        'Votre consommation du mois a atteint le plafond fixé pour les modèles payants.',
      limitLabel: 'Plafond mensuel',
      spentLabel: 'Consommé ce mois',
      resetsLabel: 'Réinitialisation',
      resetsValue: (date: string) => `le ${date}`,
      localSuggestion:
        'Passez sur un modèle local (gratuit) pour continuer sans limite, ou demandez à votre administrateur de relever votre plafond.',
    },
  },

  // Viewer ancré (US4) — ouverture d'une source au bon endroit
  viewer: {
    title: 'Aperçu de la source',
    close: 'Fermer l’aperçu',
    loading: 'Chargement du document…',
    loadError: 'Impossible d’afficher ce document.',
    openInLibrary: 'Ouvrir dans la bibliothèque',
    citedPassage: 'Passage cité',
    pageShort: (page: number) => `p. ${page}`,
    versionLabel: (n: number) => `Version ${n}`,
    // PDF
    pdfPageLabel: (page: number) => `Page ${page}`,
    pdfHighlightFallback:
      'Le passage cité se trouve sur cette page (surlignage précis indisponible).',
    // Transcript
    transcriptEmpty: 'Aucun transcript disponible pour ce document.',
    // Texte / code
    textAnchorLabel: 'Section citée',
  },

  providers: {
    title: 'Fournisseurs de modèles',
    description:
      'Enregistrez les clés des fournisseurs cloud. Les clés sont écrites une seule fois, chiffrées, et jamais réaffichées.',
    loadError: 'Impossible de charger les fournisseurs',
    // Libellés des fournisseurs
    names: {
      anthropic: 'Anthropic',
      openai: 'OpenAI',
      google: 'Google Gemini',
      openai_compat: 'Compatible OpenAI',
    } as Record<string, string>,
    descriptions: {
      anthropic: 'Modèles Claude d’Anthropic.',
      openai: 'Modèles GPT d’OpenAI.',
      google: 'Modèles Gemini de Google.',
      openai_compat: 'Un endpoint OpenAI-compatible générique (self-hosted, Ollama /v1…).',
    } as Record<string, string>,
    // Statuts
    status: {
      unset: 'Non configuré',
      unverified: 'Non vérifié',
      valid: 'Valide',
      invalid: 'Invalide',
    } as Record<string, string>,
    verifiedAt: (date: string) => `Vérifié le ${date}`,
    // Champs
    apiKeyLabel: 'Clé API',
    apiKeyPlaceholderSet: 'Clé configurée — saisissez une nouvelle clé pour la remplacer',
    apiKeyPlaceholderEmpty: 'Collez la clé du fournisseur…',
    baseUrlLabel: 'URL de base (endpoint)',
    baseUrlPlaceholder: 'https://mon-endpoint.example/v1',
    baseUrlHint: 'Requis pour un endpoint OpenAI-compatible générique.',
    // Actions
    save: 'Enregistrer la clé',
    saved: 'Clé enregistrée',
    test: 'Tester la connexion',
    testing: 'Test en cours…',
    verifySuccess: 'Connexion valide',
    verifyInvalid: 'Connexion invalide : vérifiez la clé.',
    remove: 'Supprimer la clé',
    removeTitle: 'Supprimer la clé',
    removeConfirm: (name: string) =>
      `Supprimer la clé « ${name} » ? Les modèles de ce fournisseur redeviendront indisponibles.`,
    removed: 'Clé supprimée',
    forbidden: 'Seuls les administrateurs peuvent gérer les fournisseurs.',
  },

  webSettings: {
    title: 'Recherche web',
    description:
      'Complétez le corpus par Internet quand une réponse manque. La fonction est désactivée par défaut, et activable conversation par conversation.',
    loadError: 'Impossible de charger les réglages de recherche web',

    // Fournisseur
    providerLabel: 'Fournisseur',
    providerHint:
      'SearXNG (auto-hébergeable) ou Brave Search (clé). « Aucun » désactive la recherche web pour toute la plateforme.',
    providerNames: {
      none: 'Aucun',
      searxng: 'SearXNG',
      brave: 'Brave Search',
    } as Record<string, string>,

    // Champs spécifiques
    searxngUrlLabel: 'URL de l’instance SearXNG',
    searxngUrlHint: 'URL d’une instance SearXNG de confiance (auto-hébergée ou publique).',
    searxngUrlPlaceholder: 'https://searxng.example',
    braveKeyLabel: 'Clé API Brave',
    braveKeyHint: 'Chiffrée et jamais réaffichée : saisissez une nouvelle clé pour la remplacer.',
    braveKeyPlaceholderSet: 'Clé configurée — saisissez une nouvelle clé pour la remplacer',
    braveKeyPlaceholderEmpty: 'Collez la clé Brave Search…',

    // Seuil de bascule
    thresholdLabel: 'Seuil de bascule',
    thresholdHint:
      'Sous ce score de pertinence du corpus, la recherche web se déclenche (si activée pour la conversation). Plus bas = web plus rare.',
    thresholdValue: (v: number) => v.toFixed(2).replace('.', ','),
    maxResultsLabel: 'Résultats web maximum',
    maxResultsHint: 'Nombre de pages web lues et fusionnées par réponse.',

    // Actions
    save: 'Enregistrer',
    saved: 'Réglages enregistrés',
    test: 'Tester',
    testing: 'Test en cours…',
    testSuccess: (n: number) =>
      n === 0
        ? 'Recherche de test réussie, aucun résultat renvoyé.'
        : n === 1
          ? 'Recherche de test réussie : 1 résultat.'
          : `Recherche de test réussie : ${n} résultats.`,
    testFailure: 'La recherche de test a échoué. Vérifiez le fournisseur et ses paramètres.',
    testNoProvider: 'Sélectionnez et enregistrez un fournisseur avant de tester.',
    forbidden: 'Seuls les administrateurs peuvent gérer la recherche web.',
  },

  graph: {
    title: 'Graphe',
    description:
      'La carte de vos connaissances : entités, documents et leurs liens à travers vos sources.',

    // Types d'entité (couleur + libellé)
    entityKinds: {
      person: 'Personne',
      org: 'Organisation',
      project: 'Projet',
      tech: 'Technologie',
      event: 'Événement',
      other: 'Autre',
    } as Record<string, string>,

    // Relations (légende des arêtes)
    relations: {
      mentionne: 'mentionne',
      co_occurre: 'co-occurrence',
      ecrit_par: 'écrit par',
      versionne: 'versionne',
      contredit: 'contredit',
    } as Record<string, string>,
    legendTitle: 'Légende',
    legendEntities: 'Entités',
    legendRelations: 'Relations',
    legendDocument: 'Document',

    // Filtres
    filterKind: 'Filtrer par type d’entité',
    filterCollection: 'Filtrer par collection',
    allCollections: 'Toutes les collections',
    searchLabel: 'Rechercher une entité par nom',
    searchPlaceholder: 'Rechercher une entité…',
    resetFilters: 'Réinitialiser les filtres',

    // Bascule vue graphe / liste (a11y)
    viewGraph: 'Graphe',
    viewList: 'Liste',
    viewToggleLabel: 'Choisir l’affichage du graphe',

    // Style de rendu du canvas (constellation d’origine / lecture façon Obsidian)
    styleToggleLabel: 'Choisir le style du graphe',
    styleConstellation: 'Constellation',
    styleObsidian: 'Obsidian',

    // Couleur des nœuds : par type d’entité ou par communauté détectée
    colorToggleLabel: 'Choisir la couleur des nœuds',
    colorByKind: 'Type',
    colorByCommunity: 'Communautés',
    legendCommunities:
      'Couleurs par communauté : groupes thématiques détectés automatiquement.',

    // Bandeau de troncature
    truncatedBanner: (shown: number) =>
      `${shown} nœuds les plus connectés affichés — affinez les filtres pour en voir davantage.`,

    // Chargement / erreurs
    loading: 'Construction du graphe…',
    loadError: 'Impossible de charger le graphe',

    // État vide + extraction
    emptyTitle: 'Aucune entité pour le moment',
    emptyDescription:
      'Vos documents n’ont pas encore été enrichis. Lancez l’extraction des entités pour peupler le graphe.',
    emptyDescriptionMember:
      'Vos documents n’ont pas encore été enrichis. Un administrateur peut lancer l’extraction des entités.',
    extractCta: 'Extraire les entités',
    extractTitle: 'Extraire les entités',
    extractDescription:
      'Analyse les documents non enrichis pour en extraire personnes, organisations, projets et technologies. L’opération est idempotente : les documents déjà traités sont ignorés.',
    extractScopeLabel: 'Périmètre',
    extractScopeAll: 'Tout le corpus',
    extractSubmit: 'Lancer l’extraction',
    extractStarted: (n: number) =>
      n === 1
        ? 'Extraction lancée : 1 document en file'
        : `Extraction lancée : ${n} documents en file`,
    extractViewQueue: 'Voir la file d’ingestion',
    extractHeuristicNote:
      'Sans modèle configuré, une extraction heuristique locale (noms propres récurrents) amorce le graphe ; un modèle améliore ensuite la qualité des types.',

    // Panneau nœud (latéral)
    panelLabel: 'Détails du nœud',
    panelClose: 'Fermer le panneau',
    panelLoadError: 'Impossible de charger les détails',
    entityKindLabel: 'Type',
    entityAliasesLabel: 'Alias',
    entityDegreeLabel: 'Liens',
    entityDegreeValue: (n: number) => (n === 1 ? '1 lien' : `${n} liens`),
    mentionsTitle: 'Passages qui le mentionnent',
    noMentions: 'Aucun passage ancré pour cette entité.',
    linkedDocumentsTitle: 'Documents liés',
    noLinkedDocuments: 'Aucun document lié.',
    mentionCount: (n: number) => (n === 1 ? '1 mention' : `${n} mentions`),
    openMention: 'Ouvrir le passage dans la Bibliothèque',

    // Actions du panneau
    actionTimeline: 'Chronologie',
    actionMap: 'Carte',
    actionAsk: 'Poser une question',
    actionOpenLibrary: 'Ouvrir dans la Bibliothèque',
    actionRelated: 'Documents liés',
    actionContradictions: 'Contradictions',
    mapRecentered: (name: string) => `Graphe recentré sur « ${name} »`,
    askDraftPrefill: (name: string) => `À propos de « ${name} » : `,

    // Document dans le panneau
    documentTypeLabel: 'Type',

    // Chronologie
    timelineTitle: 'Chronologie',
    timelineBack: 'Retour aux détails',
    timelineEmpty: 'Aucune entrée datée pour cette entité.',
    timelineLoadError: 'Impossible de charger la chronologie',
    dateSourceSource: 'date source',
    dateSourceIngestion: 'date d’ingestion',
    timelinePassageOpen: 'Ouvrir ce passage',

    // Documents liés (vue)
    relatedTitle: 'Documents liés',
    relatedBack: 'Retour aux détails',
    relatedEmpty: 'Aucun document lié trouvé.',
    relatedLoadError: 'Impossible de charger les documents liés',
    relatedStrength: (n: number) => `Force du lien : ${n}`,
    relatedReasons: {
      shared_entities: 'Entités partagées',
      version: 'Version',
      co_mention: 'Co-mentions',
    } as Record<string, string>,

    // Contradictions (vue)
    contradictionsTitle: 'Contradictions',
    contradictionsBack: 'Retour aux détails',
    contradictionsIntro:
      'Compare les passages de ce document à ceux des autres documents pour détecter des affirmations opposées.',
    contradictionsAnalyze: 'Analyser les contradictions',
    contradictionsEmpty: 'Aucune contradiction détectée sur ce document.',
    contradictionsLoadError: 'Impossible d’analyser les contradictions',
    contradictionsLlmRequired:
      'Configurez un modèle d’enrichissement pour détecter les contradictions.',
    contradictionsJudged: (n: number) =>
      n === 1 ? '1 paire candidate jugée' : `${n} paires candidates jugées`,
    contradictionPassageA: 'Passage A',
    contradictionPassageB: 'Passage B',
    contradictionJustification: 'Pourquoi ces passages se contredisent',
  },

  admin: {
    title: 'Tableau de bord',
    description: 'La santé, les coûts et l’usage de votre plateforme Omniscia en un coup d’œil.',
    loadError: 'Impossible de charger le tableau de bord',

    // Cartes « volumes »
    volumesLabel: 'Volumes',
    volumeDocuments: 'Documents',
    volumeChunks: 'Passages',
    volumeEntities: 'Entités',
    volumeConversations: 'Conversations',
    volumeUsers: 'Utilisateurs',

    // Carte « coûts »
    costsTitle: 'Coûts',
    costsMonthLabel: 'Ce mois-ci',
    costsTotalLabel: (total: string) => `Total cumulé : ${total}`,
    costsByModelLabel: 'Par modèle',
    costsByProviderLabel: 'Par fournisseur',
    costsMessages: (n: number) => (n === 1 ? '1 message' : `${n} messages`),
    costsEmpty: 'Aucune dépense enregistrée ce mois-ci.',
    costBarLabel: (model: string, cost: string) => `${model} : ${cost}`,

    // Carte « qualité »
    qualityTitle: 'Qualité des réponses',
    noSourceRateLabel: 'Réponses sans source (30 j)',
    noSourceRateHint:
      'Part des réponses n’ayant cité aucun passage du corpus sur les 30 derniers jours. Un taux élevé signale un corpus à enrichir.',
    topDocumentsLabel: 'Documents les plus cités',
    topDocumentsEmpty: 'Aucune citation pour le moment.',
    citationsCount: (n: number) => (n === 1 ? '1 citation' : `${n} citations`),
    recentQuestionsLabel: 'Dernières questions',
    recentQuestionsEmpty: 'Aucune question posée pour le moment.',

    // Carte « santé »
    healthTitle: 'Santé de la plateforme',
    healthApi: 'API',
    healthMl: 'Analyse ML',
    healthOllama: 'Modèle local',
    healthUp: 'Opérationnel',
    healthDown: 'Indisponible',
    pendingJobsLabel: 'Jobs en attente',
    pendingJobsValue: (n: number) => (n === 1 ? '1 job en attente' : `${n} jobs en attente`),
    viewQueue: 'Voir la file d’ingestion',
    sourcesInErrorLabel: 'Sources en erreur',
    sourcesInErrorValue: (n: number) =>
      n === 0 ? 'Aucune source en erreur' : n === 1 ? '1 source en erreur' : `${n} sources en erreur`,
    allHealthy: 'Tout est opérationnel.',

    // Table « utilisateurs » + quotas
    usersTitle: 'Consommation par utilisateur',
    usersLoadError: 'Impossible de charger la consommation',
    colUser: 'Utilisateur',
    colMonthCost: 'Ce mois-ci',
    colQuota: 'Quota mensuel',
    quotaInherited: 'Global',
    quotaUnlimited: 'Illimité',
    editQuotaLabel: (email: string) => `Modifier le quota de ${email}`,
    quotaPlaceholder: 'vide = hérite',
    quotaSaved: 'Quota mis à jour',
    quotaError: 'Impossible d’enregistrer le quota',
    quotaFieldHint: 'Montant en dollars. Laissez vide pour hériter du quota global.',
    saveQuota: 'Enregistrer',
    cancelQuota: 'Annuler',

    // Quota global
    globalQuotaTitle: 'Quota mensuel global',
    globalQuotaHint:
      'Plafond de dépenses par défaut, appliqué aux utilisateurs sans quota propre. Laissez vide pour ne pas limiter.',
    globalQuotaLabel: 'Quota par défaut',
    globalQuotaSaved: 'Quota global mis à jour',
    globalQuotaUnlimited: 'Aucune limite',
  },

  onboarding: {
    stepsLabel: 'Premiers pas',
    title: 'Bienvenue dans Omniscia',
    description:
      'Votre base de connaissances est vide. Trois étapes suffisent pour poser votre première question.',
    skip: 'Passer',

    // Étape ① — ajouter des connaissances
    step1Title: 'Ajoutez vos connaissances',
    step1DescriptionAdmin:
      'Chargez le jeu de démonstration pour explorer Omniscia tout de suite, ou importez vos propres documents.',
    step1DescriptionMember:
      'Demandez à votre administrateur d’ajouter des documents, ou importez-en depuis la Bibliothèque si vous y êtes autorisé.',
    seedDemo: 'Charger le jeu de démo',
    seedStarted: 'Jeu de démo en cours d’ingestion',
    seedError: 'Impossible de charger le jeu de démo',
    openLibrary: 'Ouvrir la Bibliothèque',
    askAdmin: 'Demandez à votre administrateur',

    // Étape ② — l'ingestion travaille
    step2Title: 'L’ingestion travaille',
    step2Description:
      'Vos documents sont analysés, découpés et indexés. Cette étape se coche automatiquement.',
    step2Active: (n: number) =>
      n === 1 ? '1 document en cours d’ingestion…' : `${n} documents en cours d’ingestion…`,
    step2Idle: 'En attente de documents à ingérer.',
    step2Done: 'Corpus prêt à être interrogé.',

    // Étape ③ — première question
    step3Title: 'Posez votre première question',
    step3Description:
      'Interrogez votre corpus en langage naturel : la réponse citera ses sources.',
    step3Cta: 'Poser une question de démo',
    step3Waiting: 'Disponible dès qu’un document est ingéré.',
    demoQuestion: 'Que contient ma base de connaissances ?',

    // États des étapes (a11y)
    stateDone: 'Terminée',
    statePending: 'En attente',
    stateCurrent: 'En cours',
  },
} as const;
