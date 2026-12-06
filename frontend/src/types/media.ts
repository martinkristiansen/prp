export type ImageOrigin = 'ACTUAL_PHOTO' | 'REPRESENTATIVE';

export interface MediaAttachment {
  id: string;
  space_id: string;
  item_id?: string | null;
  container_id?: string | null;
  recipe_id?: string | null;
  task_definition_id?: string | null;
  media_kind: string;
  image_origin: ImageOrigin;
  original_filename?: string | null;
  mime_type: string;
  byte_size: number;
  width?: number | null;
  height?: number | null;
  is_primary: boolean;
  content_url: string;
  thumbnail_url?: string | null;
  source_provider?: string | null;
  source_url?: string | null;
  source_author?: string | null;
  source_license?: string | null;
  source_license_url?: string | null;
  source_attribution?: string | null;
  points_awarded?: number;
  created_at: string;
}

export interface ImageSearchConfig {
  enabled: boolean;
  provider: string | null;
  missing_credentials?: boolean;
}

export interface ImageSearchCandidate {
  selection_token: string;
  provider: string;
  title?: string | null;
  preview_url: string;
  width?: number | null;
  height?: number | null;
  source_url?: string | null;
  author?: string | null;
  license?: string | null;
  license_url?: string | null;
  attribution?: string | null;
}

export interface ImageSearchResponse {
  provider: string;
  query: string;
  page: number;
  results: ImageSearchCandidate[];
}

export type PendingImageSelection =
  | { kind: 'file'; file: File }
  | { kind: 'remote'; candidate: ImageSearchCandidate };
