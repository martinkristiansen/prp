export type SpaceRoleName = 'OWNER' | 'MEMBER' | 'VIEWER';
export type RevokeProfileOutcome = 'ARCHIVED' | 'KEEP_PASSIVE';

export interface SpaceMembershipSummary {
  id: string;
  space_id: string;
  user_account_id: string | null;
  role_name: SpaceRoleName;
  status: 'ACTIVE' | 'REVOKED';
  subject_id: string | null;
  email: string | null;
  account_status: 'ACTIVE' | 'SUSPENDED' | 'ERASED' | null;
  linked_profile_id: string | null;
  linked_profile_display_name: string | null;
  linked_profile_status: string | null;
  original_profile_id: string | null;
  created_at: string | null;
  revoked_at: string | null;
}

export interface SpaceMembershipsResponse {
  space_id: string;
  memberships: SpaceMembershipSummary[];
}
