export interface MediaAttachment {
  id: string;
  space_id: string;
  item_id?: string | null;
  container_id?: string | null;
  recipe_id?: string | null;
  media_kind: string;
  original_filename?: string | null;
  mime_type: string;
  byte_size: number;
  width?: number | null;
  height?: number | null;
  is_primary: boolean;
  content_url: string;
  thumbnail_url?: string | null;
  created_at: string;
}
