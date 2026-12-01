import {
  ProcurementListResponse,
  ProcurementItem,
  CreateProcurementItemPayload,
  UpdateProcurementItemPayload,
  CompleteTripPayload,
  CompleteTripResponse,
  ReceiveProcurementItemPayload,
  ShoppingTrip,
} from '../types/domain';
import { requestJson } from './http';

const API_BASE = '/api/spaces';

export async function fetchProcurementItems(
  spaceId: string,
  options?: {
    status?: string;
    activeOnly?: boolean;
    category?: string;
    source?: string;
  }
): Promise<ProcurementListResponse> {
  const params = new URLSearchParams();
  if (options?.status) params.set('status', options.status);
  if (options?.activeOnly) params.set('active_only', 'true');
  if (options?.category) params.set('category', options.category);
  if (options?.source) params.set('source', options.source);
  const qs = params.toString();
  return requestJson<ProcurementListResponse>(
    `${API_BASE}/${spaceId}/procurement${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to fetch shopping list'
  );
}

export async function createProcurementItem(
  spaceId: string,
  payload: CreateProcurementItemPayload
): Promise<ProcurementItem> {
  return requestJson<ProcurementItem>(
    `${API_BASE}/${spaceId}/procurement`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to add shopping item'
  );
}

export async function updateProcurementItem(
  spaceId: string,
  itemId: string,
  payload: UpdateProcurementItemPayload
): Promise<ProcurementItem> {
  return requestJson<ProcurementItem>(
    `${API_BASE}/${spaceId}/procurement/${itemId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update shopping item'
  );
}

export async function completeShoppingTrip(
  spaceId: string,
  payload: CompleteTripPayload
): Promise<CompleteTripResponse> {
  return requestJson<CompleteTripResponse>(
    `${API_BASE}/${spaceId}/procurement/complete-trip`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to complete shopping trip'
  );
}

export async function receiveProcurementItem(
  spaceId: string,
  itemId: string,
  payload: ReceiveProcurementItemPayload
): Promise<ProcurementItem> {
  return requestJson<ProcurementItem>(
    `${API_BASE}/${spaceId}/procurement/${itemId}/receive`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to receive shopping item'
  );
}

export async function fetchShoppingTrips(
  spaceId: string,
  limit: number = 15
): Promise<ShoppingTrip[]> {
  return requestJson<ShoppingTrip[]>(
    `${API_BASE}/${spaceId}/procurement/trips?limit=${limit}`,
    { method: 'GET' },
    'Failed to fetch shopping trips'
  );
}
