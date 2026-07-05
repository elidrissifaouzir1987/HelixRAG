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
    users: 'Utilisateurs',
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

  placeholder: {
    title: 'Bientôt disponible',
    description: 'Cette section arrivera dans une prochaine version d’Omniscia.',
  },
} as const;
