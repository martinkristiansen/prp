import type { MemberProfileSummary, PeopleDirectoryResponse } from '../types/people';
import { requestJson } from './http';

export async function fetchSpacePeople(
  spaceId: string,
  options: { includeInactive?: boolean; signal?: AbortSignal } = {}
): Promise<PeopleDirectoryResponse> {
  const qs = options.includeInactive ? '?include_inactive=true' : '';
  return requestJson<PeopleDirectoryResponse>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people${qs}`,
    { method: 'GET', signal: options.signal },
    'Kunne ikke hente husstandsmedlemmer'
  );
}

export async function createSpacePerson(
  spaceId: string,
  payload: {
    display_name: string;
    profile_kind?: 'RESIDENT' | 'GUEST';
    household_role?: string | null;
    eligible_for_rotation?: boolean;
    expires_at?: string | null;
  }
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Kunne ikke opprette husstandsprofil'
  );
}

export async function updateSpacePerson(
  spaceId: string,
  profileId: string,
  payload: {
    display_name?: string;
    household_role?: string | null;
    eligible_for_rotation?: boolean;
    expires_at?: string | null;
  }
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Kunne ikke oppdatere husstandsprofil'
  );
}

export async function archiveSpacePerson(
  spaceId: string,
  profileId: string
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/archive`,
    { method: 'POST' },
    'Kunne ikke arkivere profil'
  );
}

export async function restoreSpacePerson(
  spaceId: string,
  profileId: string
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/restore`,
    { method: 'POST' },
    'Kunne ikke gjenopprette profil'
  );
}

export async function eraseSpacePerson(
  spaceId: string,
  profileId: string
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/erase`,
    { method: 'POST' },
    'Kunne ikke slette profildata'
  );
}

export async function exportSpacePerson(
  spaceId: string,
  profileId: string
): Promise<Record<string, any>> {
  return requestJson<Record<string, any>>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/export`,
    { method: 'GET' },
    'Kunne ikke eksportere profildata'
  );
}

export async function linkSpacePerson(
  spaceId: string,
  profileId: string,
  membershipId: string
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/link`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ membership_id: membershipId }),
    },
    'Kunne ikke koble profil til tilgang'
  );
}

export async function unlinkSpacePerson(
  spaceId: string,
  profileId: string
): Promise<MemberProfileSummary> {
  return requestJson<MemberProfileSummary>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people/${encodeURIComponent(profileId)}/unlink`,
    { method: 'POST' },
    'Kunne ikke koble fra profil'
  );
}
