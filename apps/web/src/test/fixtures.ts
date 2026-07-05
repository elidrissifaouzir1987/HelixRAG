import type { CollectionOut, UserOut } from '../lib/types';

export const adminUser: UserOut = {
  id: 'u-admin',
  email: 'admin@omniscia.test',
  display_name: 'Admin Test',
  role: 'admin',
  is_active: true,
  created_at: '2026-01-01T09:00:00Z',
};

export const memberUser: UserOut = {
  id: 'u-member',
  email: 'membre@omniscia.test',
  display_name: 'Membre Test',
  role: 'member',
  is_active: true,
  created_at: '2026-01-02T09:00:00Z',
};

export const collectionA: CollectionOut = {
  id: 'c-1',
  name: 'Projets internes',
  description: 'Documentation des projets en cours',
  member_count: 3,
  created_at: '2026-02-01T10:00:00Z',
};

export const collectionB: CollectionOut = {
  id: 'c-2',
  name: 'Veille technologique',
  description: null,
  member_count: 1,
  created_at: '2026-03-15T10:00:00Z',
};
