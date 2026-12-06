import { CurrentUser } from '../types/domain';
import { requestJson } from './http';

/**
 * Fetch the currently authenticated user, role, and capabilities for a given space.
 * GET /api/auth/me?space_id=:spaceId
 */
export async function fetchCurrentUser(
  spaceId: string,
  signal?: AbortSignal
): Promise<CurrentUser> {
  const query = new URLSearchParams({ space_id: spaceId });
  return requestJson<CurrentUser>(
    `/api/auth/me?${query.toString()}`,
    { method: 'GET', signal },
    'Kunne ikke hente innlogget bruker'
  );
}

/**
 * Permanently deletes the current user account across all Spaces.
 * DELETE /api/auth/account
 */
export async function deleteCurrentAccount(
  eraseLinkedProfiles = false
): Promise<{ status: string; erased_profiles?: number; revoked_memberships?: number }> {
  return requestJson<{ status: string; erased_profiles?: number; revoked_memberships?: number }>(
    '/api/auth/account',
    {
      method: 'DELETE',
      body: JSON.stringify({ erase_linked_profiles: Boolean(eraseLinkedProfiles) }),
    },
    'Kunne ikke slette brukerkontoen'
  );
}
