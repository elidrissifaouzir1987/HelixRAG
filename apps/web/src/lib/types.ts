/** Types du contrat REST v1 (specs/001-socle/contracts/api.md). */

export type Role = 'admin' | 'member' | 'viewer';

export interface UserOut {
  id: string;
  email: string;
  display_name: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface CollectionOut {
  id: string;
  name: string;
  description: string | null;
  member_count: number;
  created_at: string;
}

export interface MemberOut {
  user: UserOut;
  collection_role: string | null;
}

export interface SessionOut {
  access_token: string;
  user: UserOut;
}
