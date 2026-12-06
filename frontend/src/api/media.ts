import {
  ImageOrigin,
  ImageSearchConfig,
  ImageSearchResponse,
  MediaAttachment,
  PendingImageSelection,
} from '../types/domain';
import { requestJson, requestMultipart } from './http';

export interface MediaTarget {
  itemId?: string;
  containerId?: string;
  recipeId?: string;
  taskDefinitionId?: string;
}

export interface UploadMediaOptions extends MediaTarget {
  file: File;
  makePrimary?: boolean;
  imageOrigin?: ImageOrigin;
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
  if (options.taskDefinitionId) form.append('task_definition_id', options.taskDefinitionId);
  if (options.makePrimary) form.append('make_primary', 'true');
  if (options.imageOrigin) form.append('image_origin', options.imageOrigin);

  return requestMultipart<MediaAttachment>(
    `/api/spaces/${spaceId}/media`,
    form,
    'Failed to upload photo'
  );
}

export async function fetchEntityMedia(
  spaceId: string,
  target: MediaTarget
): Promise<MediaAttachment[]> {
  const params = new URLSearchParams();
  if (target.itemId) params.set('item_id', target.itemId);
  if (target.containerId) params.set('container_id', target.containerId);
  if (target.recipeId) params.set('recipe_id', target.recipeId);
  if (target.taskDefinitionId) params.set('task_definition_id', target.taskDefinitionId);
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

export async function fetchImageSearchConfig(spaceId: string): Promise<ImageSearchConfig> {
  return requestJson<ImageSearchConfig>(
    `/api/spaces/${spaceId}/media/image-search/config`,
    { method: 'GET' },
    'Failed to load image search configuration'
  );
}

export async function searchRepresentativeImages(
  spaceId: string,
  query: string,
  options?: { limit?: number; page?: number }
): Promise<ImageSearchResponse> {
  const params = new URLSearchParams();
  params.set('q', query);
  if (options?.limit) params.set('limit', String(options.limit));
  if (options?.page) params.set('page', String(options.page));
  return requestJson<ImageSearchResponse>(
    `/api/spaces/${spaceId}/media/image-search?${params.toString()}`,
    { method: 'GET' },
    'Failed to search images'
  );
}

export interface ImportRemoteImageOptions extends MediaTarget {
  selectionToken: string;
  makePrimary?: boolean;
}

export async function importRepresentativeImage(
  spaceId: string,
  options: ImportRemoteImageOptions
): Promise<MediaAttachment> {
  return requestJson<MediaAttachment>(
    `/api/spaces/${spaceId}/media/import`,
    {
      method: 'POST',
      body: JSON.stringify({
        selection_token: options.selectionToken,
        item_id: options.itemId ?? null,
        container_id: options.containerId ?? null,
        recipe_id: options.recipeId ?? null,
        task_definition_id: options.taskDefinitionId ?? null,
        make_primary: options.makePrimary ?? null,
      }),
    },
    'Failed to import representative image'
  );
}

export async function attachPendingImageSelection(
  spaceId: string,
  target: MediaTarget,
  selection: PendingImageSelection
): Promise<MediaAttachment> {
  if (selection.kind === 'file') {
    return uploadMedia(spaceId, {
      ...target,
      file: selection.file,
      makePrimary: true,
    });
  }
  return importRepresentativeImage(spaceId, {
    ...target,
    selectionToken: selection.candidate.selection_token,
    makePrimary: true,
  });
}
