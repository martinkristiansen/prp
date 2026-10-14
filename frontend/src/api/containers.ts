import {
  ContainerTree,
  ContainerDetail,
  Container,
  Item,
  CreateContainerPayload,
  UpdateContainerPayload,
  CreateItemPayload,
  UpdateItemPayload,
  ItemSearchResult,
} from '../types/domain';

/**
 * Common request headers for browser API calls.
 * Note: Identity headers (such as Remote-User) are strictly managed by the
 * authenticating reverse proxy / server and must never be injected by the client.
 */
function getHeaders(): HeadersInit {
  return {
    'Content-Type': 'application/json',
    'X-Requested-With': 'XMLHttpRequest',
  };
}

/**
 * Extracts a human-readable error message from an API response.
 */
async function parseErrorMessage(response: Response, defaultMessage: string): Promise<string> {
  try {
    const data = await response.json();
    if (data && typeof data === 'object') {
      if (typeof data.error === 'string') return data.error;
      if (Array.isArray(data.details)) {
        return data.details.map((d: any) => d.msg || JSON.stringify(d)).join(', ');
      }
      if (typeof data.message === 'string') return data.message;
    }
  } catch {
    // If not JSON, try text
    try {
      const text = await response.text();
      if (text) return text;
    } catch {
      // Fallback
    }
  }
  return `${defaultMessage} (${response.status})`;
}

/**
 * Fetch all containers for a given space as a flat array.
 * GET /api/spaces/:spaceId/containers
 */
export async function fetchContainers(spaceId: string): Promise<Container[]> {
  const response = await fetch(`/api/spaces/${spaceId}/containers`, {
    method: 'GET',
    headers: getHeaders(),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to fetch containers');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Fetch the hierarchical tree of all containers for a given space.
 * GET /api/spaces/:spaceId/containers?tree=true
 */
export async function fetchContainerTree(spaceId: string): Promise<ContainerTree[]> {
  const response = await fetch(`/api/spaces/${spaceId}/containers?tree=true`, {
    method: 'GET',
    headers: getHeaders(),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to fetch container tree');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Fetch single container details along with direct child containers and stored items.
 * GET /api/spaces/:spaceId/containers/:containerId
 */
export async function fetchContainerDetail(
  spaceId: string,
  containerId: string
): Promise<ContainerDetail> {
  const response = await fetch(`/api/spaces/${spaceId}/containers/${containerId}`, {
    method: 'GET',
    headers: getHeaders(),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to fetch container details');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Create a new container (root or nested under parent_id).
 * POST /api/spaces/:spaceId/containers
 */
export async function createContainer(
  spaceId: string,
  payload: CreateContainerPayload
): Promise<Container> {
  const response = await fetch(`/api/spaces/${spaceId}/containers`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to create container');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Update container details or move parent.
 * PATCH /api/spaces/:spaceId/containers/:containerId
 */
export async function updateContainer(
  spaceId: string,
  containerId: string,
  payload: UpdateContainerPayload
): Promise<Container> {
  const response = await fetch(`/api/spaces/${spaceId}/containers/${containerId}`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to update container');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Add a new item into a specific container.
 * POST /api/spaces/:spaceId/containers/:containerId/items
 */
export async function createItem(
  spaceId: string,
  containerId: string,
  payload: CreateItemPayload
): Promise<Item> {
  const response = await fetch(`/api/spaces/${spaceId}/containers/${containerId}/items`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to create item');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Update item details (name, quantity, status, tags, metadata, etc.).
 * PATCH /api/spaces/:spaceId/items/:itemId
 */
export async function updateItem(
  spaceId: string,
  itemId: string,
  payload: UpdateItemPayload
): Promise<Item> {
  const response = await fetch(`/api/spaces/${spaceId}/items/${itemId}`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Failed to update item');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Move item to another container.
 * PATCH /api/spaces/:spaceId/items/:itemId
 */
export async function moveItem(
  spaceId: string,
  itemId: string,
  targetContainerId: string
): Promise<Item> {
  return updateItem(spaceId, itemId, { container_id: targetContainerId });
}

/**
 * Trigger Home Assistant import for a space.
 * POST /api/spaces/:spaceId/integrations/homeassistant/import
 */
export async function importHomeAssistant(
  spaceId: string,
  haUrl?: string,
  haToken?: string,
  dryRun: boolean = false
): Promise<any> {
  const response = await fetch(`/api/spaces/${spaceId}/integrations/homeassistant/import`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({
      ha_url: haUrl || undefined,
      ha_token: haToken || undefined,
      dry_run: dryRun,
      preview: dryRun,
    }),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Home Assistant import failed');
    throw new Error(errorMsg);
  }

  return response.json();
}

/**
 * Global item search and tag filtering across space.
 * GET /api/spaces/:spaceId/items/search
 */
export async function searchItems(
  spaceId: string,
  params: { q?: string; tag?: string; status?: string }
): Promise<ItemSearchResult[]> {
  const query = new URLSearchParams();
  if (params.q) query.set('q', params.q);
  if (params.tag) query.set('tag', params.tag);
  if (params.status) query.set('status', params.status);

  const response = await fetch(`/api/spaces/${spaceId}/items/search?${query.toString()}`, {
    method: 'GET',
    headers: getHeaders(),
  });

  if (!response.ok) {
    const errorMsg = await parseErrorMessage(response, 'Search failed');
    throw new Error(errorMsg);
  }

  return response.json();
}
