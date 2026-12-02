import { SpaceSummary } from '../types/domain';
import { requestJson } from './http';

const API_BASE = '/api';

export async function fetchUserSpaces(currentSpaceId?: string): Promise<SpaceSummary[]> {
  const query = currentSpaceId?.trim()
    ? `?space_id=${encodeURIComponent(currentSpaceId.trim())}`
    : '';
  const data = await requestJson<{ spaces: SpaceSummary[] }>(
    `${API_BASE}/spaces${query}`,
    { method: 'GET' },
    'Failed to fetch spaces'
  );
  return data.spaces || [];
}

export async function createSpace(name: string, currentSpaceId?: string): Promise<SpaceSummary> {
  const query = currentSpaceId?.trim()
    ? `?space_id=${encodeURIComponent(currentSpaceId.trim())}`
    : '';
  return requestJson<SpaceSummary>(
    `${API_BASE}/spaces${query}`,
    {
      method: 'POST',
      body: JSON.stringify({ name }),
    },
    'Failed to create space'
  );
}
