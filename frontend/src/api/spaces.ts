import { SpaceModuleKey, SpaceModulesListOut, SpaceModuleState, SpaceSummary } from '../types/domain';
import { requestJson } from './http';

const API_BASE = '/api';

export async function fetchUserSpaces(
  currentSpaceId?: string,
  signal?: AbortSignal
): Promise<SpaceSummary[]> {
  const query = currentSpaceId?.trim()
    ? `?space_id=${encodeURIComponent(currentSpaceId.trim())}`
    : '';
  const data = await requestJson<{ spaces: SpaceSummary[] }>(
    `${API_BASE}/spaces${query}`,
    { method: 'GET', signal },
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

export async function fetchSpaceModules(spaceId: string): Promise<SpaceModulesListOut> {
  return requestJson<SpaceModulesListOut>(
    `${API_BASE}/spaces/${encodeURIComponent(spaceId)}/modules`,
    { method: 'GET' },
    'Failed to fetch space modules'
  );
}

export async function updateSpaceModule(
  spaceId: string,
  moduleKey: SpaceModuleKey,
  enabled: boolean
): Promise<SpaceModuleState> {
  return requestJson<SpaceModuleState>(
    `${API_BASE}/spaces/${encodeURIComponent(spaceId)}/modules/${encodeURIComponent(moduleKey)}`,
    {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    },
    'Failed to update space module'
  );
}
