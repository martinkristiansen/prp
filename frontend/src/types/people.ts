export type MemberProfileKind = 'RESIDENT' | 'GUEST';
export type MemberProfileStatus = 'ACTIVE' | 'ARCHIVED' | 'EXPIRED' | 'ERASED';

export interface MemberProfileSummary {
  id: string;
  space_id: string;
  membership_id?: string | null;
  display_name?: string | null;
  profile_kind: MemberProfileKind;
  household_role?: string | null;
  eligible_for_rotation: boolean;
  status: MemberProfileStatus;
  is_linked: boolean;
  expires_at?: string | null;
  role_name?: string | null;
}

export interface PeopleDirectoryResponse {
  space_id: string;
  people: MemberProfileSummary[];
  actor_display_names: Record<string, string | null>;
}
