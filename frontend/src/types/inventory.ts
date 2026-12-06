export type ContainerType = 'LOCATION' | 'FURNITURE' | 'CONTAINER' | 'BAG' | string;

export interface Container {
  id: string;
  space_id: string;
  parent_id: string | null;
  name: string;
  code: string | null;
  container_type: ContainerType;
  description: string | null;
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
  created_at: string;
  updated_at: string;
}

export interface ContainerTree extends Container {
  children: ContainerTree[];
}

export type ItemDomain = 'ASSET' | 'CONSUMABLE' | 'FOOD';
export type PrecisionLevel = 'CONFIRMED' | 'ESTIMATED' | 'AVAILABLE_ONLY' | 'UNCONFIRMED';
export type WasteReason = 'EXPIRED' | 'SPOILED' | 'LEFTOVERS' | 'OTHER';
export type AllergenState = 'UNKNOWN' | 'DECLARED_UNVERIFIED' | 'VERIFIED_CONTAINS' | 'VERIFIED_NONE';

export interface Item {
  id: string;
  space_id: string;
  container_id: string;
  name: string;
  domain?: ItemDomain;
  template_id?: string | null;
  precision_level?: PrecisionLevel;
  quantity: number | string;
  unit: string;
  status: string;
  tags: string[];
  item_metadata: Record<string, any>;
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
  created_at: string;
  updated_at: string;
}

export interface ContainerDetail extends Container {
  children: Container[];
  items: Item[];
}

export interface ItemSearchResult extends Item {
  path: string;
  container_name: string;
}

export interface CreateContainerPayload {
  name: string;
  code?: string | null;
  container_type: ContainerType;
  description?: string | null;
  parent_id?: string | null;
}

export interface UpdateContainerPayload {
  name?: string;
  code?: string | null;
  container_type?: ContainerType;
  description?: string | null;
  parent_id?: string | null;
}

export interface CreateItemPayload {
  name: string;
  domain?: ItemDomain;
  template_id?: string | null;
  precision_level?: PrecisionLevel;
  quantity?: number;
  unit?: string;
  status?: string;
  tags?: string[];
  item_metadata?: Record<string, any>;
}

export interface BatchCreateItemsResponse {
  dry_run: boolean;
  count: number;
  items: Item[];
}

export interface UpdateItemPayload {
  name?: string;
  domain?: ItemDomain;
  template_id?: string | null;
  precision_level?: PrecisionLevel;
  quantity?: number;
  unit?: string;
  status?: string;
  tags?: string[];
  item_metadata?: Record<string, any>;
  container_id?: string;
}

export type DragEntityType = 'container' | 'item';

export interface DragPayload {
  type: DragEntityType;
  id: string;
  name: string;
  /** For containers: current parent_id (or null). For items: current container_id. */
  sourceParentId: string | null;
}

export type TemplateDomain = 'ASSET' | 'CONSUMABLE' | 'FOOD';

export interface ItemTemplate {
  id: string;
  space_id: string;
  name: string;
  domain: TemplateDomain;
  category?: string | null;
  default_quantity: number | string;
  default_unit: string;
  default_tags: string[];
  default_metadata: Record<string, any>;
  preferred_container_id?: string | null;
  preferred_container_name?: string | null;
  preferred_container_path?: string | null;
  created_by?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateItemTemplatePayload {
  name?: string;
  domain?: TemplateDomain;
  category?: string | null;
  default_quantity?: number;
  default_unit?: string;
  default_tags?: string[];
  default_metadata?: Record<string, any>;
  preferred_container_id?: string | null;
  from_item_id?: string | null;
}

export interface UpdateItemTemplatePayload {
  name?: string;
  domain?: TemplateDomain;
  category?: string | null;
  default_quantity?: number;
  default_unit?: string;
  default_tags?: string[];
  default_metadata?: Record<string, any>;
  preferred_container_id?: string | null;
}

export interface SeedItemTemplatesResponse {
  created_count: number;
  skipped_count: number;
  templates: ItemTemplate[];
}

export type LifecycleAlertType = 'EXPIRY' | 'SERVICE' | 'WARRANTY' | 'OPENED_PERISHABLE';
export type AlertSeverity = 'OVERDUE' | 'CRITICAL' | 'UPCOMING';

export interface LifecycleAlert {
  item_id: string;
  item_name: string;
  domain: ItemDomain;
  alert_type: LifecycleAlertType;
  expiry_kind?: string | null;
  due_date: string;
  days_remaining: number;
  severity: AlertSeverity;
  container_id: string;
  container_name: string;
  container_path: string;
  quantity: number | string;
  unit: string;
  status: string;
  precision_level: PrecisionLevel;
  opened: boolean;
  linked_task_def_id?: string | null;
  linked_task_instance_id?: string | null;
  linked_task_title?: string | null;
}

export interface LifecycleAlertsResponse {
  alerts: LifecycleAlert[];
  summary: {
    overdue_count: number;
    critical_count: number;
    upcoming_count: number;
    total_count: number;
  };
}

export interface CreateLifecycleTaskResponse {
  created_new: boolean;
  task_def_id: string;
  task_instance_id?: string | null;
  title: string;
  status: string;
}
