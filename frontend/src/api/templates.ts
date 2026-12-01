import {
  CreateItemTemplatePayload,
  ItemTemplate,
  SeedItemTemplatesResponse,
  UpdateItemTemplatePayload,
} from '../types/domain';
import { requestJson } from './http';

const API_BASE = '/api/spaces';

export async function fetchItemTemplates(
  spaceId: string,
  options?: { q?: string; domain?: string; category?: string }
): Promise<ItemTemplate[]> {
  const params = new URLSearchParams();
  if (options?.q) params.set('q', options.q);
  if (options?.domain) params.set('domain', options.domain);
  if (options?.category) params.set('category', options.category);
  const qs = params.toString();
  return requestJson<ItemTemplate[]>(
    `${API_BASE}/${spaceId}/item-templates${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to load item templates'
  );
}

export async function createItemTemplate(
  spaceId: string,
  payload: CreateItemTemplatePayload
): Promise<ItemTemplate> {
  return requestJson<ItemTemplate>(
    `${API_BASE}/${spaceId}/item-templates`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create item template'
  );
}

export async function updateItemTemplate(
  spaceId: string,
  templateId: string,
  payload: UpdateItemTemplatePayload
): Promise<ItemTemplate> {
  return requestJson<ItemTemplate>(
    `${API_BASE}/${spaceId}/item-templates/${templateId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update item template'
  );
}

export async function deleteItemTemplate(
  spaceId: string,
  templateId: string
): Promise<{ status: string; template_id: string }> {
  return requestJson<{ status: string; template_id: string }>(
    `${API_BASE}/${spaceId}/item-templates/${templateId}`,
    { method: 'DELETE' },
    'Failed to delete item template'
  );
}

export async function seedItemTemplates(
  spaceId: string
): Promise<SeedItemTemplatesResponse> {
  return requestJson<SeedItemTemplatesResponse>(
    `${API_BASE}/${spaceId}/item-templates/seed`,
    { method: 'POST', body: JSON.stringify({}) },
    'Failed to seed starter templates'
  );
}
