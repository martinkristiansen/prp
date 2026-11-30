import { CurrentUser } from '../types/domain';
import { requestJson } from './http';

/**
 * Fetch the currently authenticated user, role, and capabilities for a given space.
 * GET /api/auth/me?space_id=:spaceId
 */
export async function fetchCurrentUser(spaceId: string): Promise<CurrentUser> {
  const query = new URLSearchParams({ space_id: spaceId });
  return requestJson<CurrentUser>(
    `/api/auth/me?${query.toString()}`,
    { method: 'GET' },
    'Kunne ikke hente innlogget bruker'
  );
}
