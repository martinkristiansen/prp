import { MediaAttachment } from '../types/domain';
import { requestJson, requestMultipart } from './http';

export interface UploadMediaOptions {
  file: File;
  itemId?: string;
  containerId?: string;
  recipeId?: string;
  makePrimary?: boolean;
}

export async function uploadMedia(
  spaceId: string,
  options: UploadMediaOptions
): Promise<MediaAttachment> {
  const form = new FormData();
  form.append('file', options.file);
  if (options.itemId) form.append('item_id', options.itemId);
  if (options.containerId) form.append('container_id', options.containerId);
  if (options.recipeId) form.append('recipe_id', options.recipeId);
  if (options.makePrimary) form.append('make_primary', 'true');

  return requestMultipart<MediaAttachment>(
    `/api/spaces/${spaceId}/media`,
    form,
    'Failed to upload photo'
  );
}

export async function fetchEntityMedia(
  spaceId: string,
  target: { itemId?: string; containerId?: string; recipeId?: string }
): Promise<MediaAttachment[]> {
  const params = new URLSearchParams();
  if (target.itemId) params.set('item_id', target.itemId);
  if (target.containerId) params.set('container_id', target.containerId);
  if (target.recipeId) params.set('recipe_id', target.recipeId);
  return requestJson<MediaAttachment[]>(
    `/api/spaces/${spaceId}/media?${params.toString()}`,
    { method: 'GET' },
    'Failed to load photos'
  );
}

export async function setPrimaryMedia(
  spaceId: string,
  mediaId: string
): Promise<MediaAttachment> {
  return requestJson<MediaAttachment>(
    `/api/spaces/${spaceId}/media/${mediaId}/primary`,
    { method: 'PATCH' },
    'Failed to update primary photo'
  );
}

export async function deleteMedia(
  spaceId: string,
  mediaId: string
): Promise<{ deleted: boolean; id: string }> {
  return requestJson<{ deleted: boolean; id: string }>(
    `/api/spaces/${spaceId}/media/${mediaId}`,
    { method: 'DELETE' },
    'Failed to delete photo'
  );
}
