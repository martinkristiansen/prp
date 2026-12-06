import type { PeopleDirectoryResponse } from '../types/people';
import { requestJson } from './http';

export async function fetchSpacePeople(
  spaceId: string,
  options: { includeInactive?: boolean } = {}
): Promise<PeopleDirectoryResponse> {
  const qs = options.includeInactive ? '?include_inactive=true' : '';
  return requestJson<PeopleDirectoryResponse>(
    `/api/spaces/${encodeURIComponent(spaceId)}/people${qs}`,
    { method: 'GET' },
    'Kunne ikke hente husstandsmedlemmer'
  );
}
