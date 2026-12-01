import {
  FoodConsumePayload,
  FoodConsumeResponse,
  FoodOpenPayload,
  FoodOverview,
  FoodPrecisionPayload,
  FoodWastePayload,
} from '../types/domain';
import { requestJson } from './http';

export async function fetchFoodOverview(
  spaceId: string,
  params: {
    q?: string;
    locationId?: string;
    category?: string;
    includeInactive?: boolean;
  } = {}
): Promise<FoodOverview> {
  const query = new URLSearchParams();
  if (params.q) query.set('q', params.q);
  if (params.locationId) query.set('location_id', params.locationId);
  if (params.category) query.set('category', params.category);
  if (params.includeInactive) query.set('include_inactive', 'true');
  const qs = query.toString();

  return requestJson<FoodOverview>(
    `/api/spaces/${spaceId}/food/overview${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to load food overview'
  );
}

export async function consumeFood(
  spaceId: string,
  payload: FoodConsumePayload
): Promise<FoodConsumeResponse> {
  return requestJson<FoodConsumeResponse>(
    `/api/spaces/${spaceId}/food/consume`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to consume food'
  );
}

export async function registerFoodWaste(
  spaceId: string,
  itemId: string,
  payload: FoodWastePayload
): Promise<{
  item_id: string;
  name: string;
  wasted_quantity: string;
  remaining_quantity: string;
  unit: string;
  status: string;
  reason: string;
  restock_suggested: boolean;
}> {
  return requestJson(
    `/api/spaces/${spaceId}/food/items/${itemId}/waste`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to register food waste'
  );
}

export async function markFoodOpened(
  spaceId: string,
  itemId: string,
  payload: FoodOpenPayload
): Promise<{
  item_id: string;
  opened: boolean;
  opened_at?: string | null;
  expiry_date?: string | null;
}> {
  return requestJson(
    `/api/spaces/${spaceId}/food/items/${itemId}/open`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to update opened state'
  );
}

export async function updateFoodPrecision(
  spaceId: string,
  itemId: string,
  payload: FoodPrecisionPayload
): Promise<{
  item_id: string;
  precision_level: string;
  quantity: string;
  unit: string;
  estimated_percent?: number | null;
}> {
  return requestJson(
    `/api/spaces/${spaceId}/food/items/${itemId}/precision`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to update food precision'
  );
}

export async function bootstrapKitchenLocations(
  spaceId: string,
  seedFoodTemplates: boolean = true
): Promise<{
  created_containers: Array<{ id: string; name: string; container_type: string }>;
  kitchen_id: string;
  locations: Array<{ id: string; name: string }>;
  templates_seeded: number;
}> {
  return requestJson(
    `/api/spaces/${spaceId}/food/bootstrap-locations`,
    {
      method: 'POST',
      body: JSON.stringify({ seed_food_templates: seedFoodTemplates }),
    },
    'Failed to bootstrap kitchen locations'
  );
}
