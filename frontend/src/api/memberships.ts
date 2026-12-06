import type {
  RevokeProfileOutcome,
  SpaceMembershipSummary,
  SpaceMembershipsResponse,
  SpaceRoleName,
} from '../types/memberships';
import { requestJson } from './http';

export async function fetchSpaceMemberships(
  spaceId: string,
  options: { includeRevoked?: boolean } = {}
): Promise<SpaceMembershipsResponse> {
  const qs = options.includeRevoked ? '?include_revoked=true' : '';
  return requestJson<SpaceMembershipsResponse>(
    `/api/spaces/${encodeURIComponent(spaceId)}/memberships${qs}`,
    { method: 'GET' },
    'Kunne ikke hente tilganger'
  );
}

export async function grantSpaceMembership(
  spaceId: string,
  payload: {
    subject_id: string;
    email?: string | null;
    role_name?: SpaceRoleName;
    link_profile_id?: string | null;
    display_name?: string | null;
  }
): Promise<SpaceMembershipSummary> {
  return requestJson<SpaceMembershipSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/memberships`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Kunne ikke gi tilgang'
  );
}

export async function updateSpaceMembershipRole(
  spaceId: string,
  membershipId: string,
  roleName: SpaceRoleName
): Promise<SpaceMembershipSummary> {
  return requestJson<SpaceMembershipSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/memberships/${encodeURIComponent(membershipId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role_name: roleName }),
    },
    'Kunne ikke endre rolle'
  );
}

export async function revokeSpaceMembership(
  spaceId: string,
  membershipId: string,
  profileOutcome: RevokeProfileOutcome = 'ARCHIVED'
): Promise<SpaceMembershipSummary> {
  return requestJson<SpaceMembershipSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/memberships/${encodeURIComponent(membershipId)}/revoke`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile_outcome: profileOutcome }),
    },
    'Kunne ikke trekke tilbake tilgang'
  );
}
