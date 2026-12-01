import {
  ContainerTree,
  ContainerDetail,
  Container,
  Item,
  CreateContainerPayload,
  UpdateContainerPayload,
  CreateItemPayload,
  BatchCreateItemsResponse,
  UpdateItemPayload,
  ItemSearchResult,
  PaginatedEvents,
} from '../types/domain';
import { requestJson } from './http';

/**
 * Fetch all containers for a given space as a flat array.
 * GET /api/spaces/:spaceId/containers
 */
export async function fetchContainers(spaceId: string): Promise<Container[]> {
  return requestJson<Container[]>(
    `/api/spaces/${spaceId}/containers`,
    { method: 'GET' },
    'Failed to fetch containers'
  );
}

/**
 * Fetch the hierarchical tree of all containers for a given space.
 * GET /api/spaces/:spaceId/containers?tree=true
 */
export async function fetchContainerTree(spaceId: string): Promise<ContainerTree[]> {
  return requestJson<ContainerTree[]>(
    `/api/spaces/${spaceId}/containers?tree=true`,
    { method: 'GET' },
    'Failed to fetch container tree'
  );
}

/**
 * Fetch single container details along with direct child containers and stored items.
 * GET /api/spaces/:spaceId/containers/:containerId
 */
export async function fetchContainerDetail(
  spaceId: string,
  containerId: string
): Promise<ContainerDetail> {
  return requestJson<ContainerDetail>(
    `/api/spaces/${spaceId}/containers/${containerId}`,
    { method: 'GET' },
    'Failed to fetch container details'
  );
}

/**
 * Create a new container (root or nested under parent_id).
 * POST /api/spaces/:spaceId/containers
 */
export async function createContainer(
  spaceId: string,
  payload: CreateContainerPayload
): Promise<Container> {
  return requestJson<Container>(
    `/api/spaces/${spaceId}/containers`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create container'
  );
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
  return requestJson<Container>(
    `/api/spaces/${spaceId}/containers/${containerId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update container'
  );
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
  return requestJson<Item>(
    `/api/spaces/${spaceId}/containers/${containerId}/items`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create item'
  );
}

/**
 * Atomically add multiple items into a specific container (PRP-CAP-018).
 * POST /api/spaces/:spaceId/containers/:containerId/items/batch
 */
export async function createItemsBatch(
  spaceId: string,
  containerId: string,
  items: CreateItemPayload[],
  dryRun: boolean = false
): Promise<BatchCreateItemsResponse> {
  return requestJson<BatchCreateItemsResponse>(
    `/api/spaces/${spaceId}/containers/${containerId}/items/batch`,
    {
      method: 'POST',
      body: JSON.stringify({ items, dry_run: dryRun }),
    },
    'Failed to batch-create items'
  );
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
  return requestJson<Item>(
    `/api/spaces/${spaceId}/items/${itemId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update item'
  );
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
  return requestJson<any>(
    `/api/spaces/${spaceId}/integrations/homeassistant/import`,
    {
      method: 'POST',
      body: JSON.stringify({
        ha_url: haUrl || undefined,
        ha_token: haToken || undefined,
        dry_run: dryRun,
        preview: dryRun,
      }),
    },
    'Home Assistant import failed'
  );
}

/**
 * Global item search and tag filtering across space.
 * GET /api/spaces/:spaceId/items/search
 */
export async function searchItems(
  spaceId: string,
  params: {
    q?: string;
    tag?: string;
    status?: string;
    domain?: string;
    exclude_domain?: string;
  }
): Promise<ItemSearchResult[]> {
  const query = new URLSearchParams();
  if (params.q) query.set('q', params.q);
  if (params.tag) query.set('tag', params.tag);
  if (params.status) query.set('status', params.status);
  if (params.domain) query.set('domain', params.domain);
  if (params.exclude_domain) query.set('exclude_domain', params.exclude_domain);

  return requestJson<ItemSearchResult[]>(
    `/api/spaces/${spaceId}/items/search?${query.toString()}`,
    { method: 'GET' },
    'Search failed'
  );
}

/**
 * Fetch paginated activity events for a space, optionally scoped to a container subtree or item.
 * GET /api/spaces/:spaceId/events
 */
export async function fetchEvents(
  spaceId: string,
  params: {
    page?: number;
    pageSize?: number;
    containerId?: string | null;
    itemId?: string | null;
    eventType?: string;
    enrich?: boolean;
  } = {}
): Promise<PaginatedEvents> {
  const query = new URLSearchParams();
  if (params.page) query.set('page', String(params.page));
  if (params.pageSize) query.set('page_size', String(params.pageSize));
  if (params.containerId) query.set('container_id', params.containerId);
  if (params.itemId) query.set('item_id', params.itemId);
  if (params.eventType) query.set('event_type', params.eventType);
  if (params.enrich !== false) query.set('enrich', 'true');

  const qs = query.toString();
  return requestJson<PaginatedEvents>(
    `/api/spaces/${spaceId}/events${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to fetch activity feed'
  );
}
