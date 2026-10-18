export type ContainerType = 'LOCATION' | 'FURNITURE' | 'CONTAINER' | 'BAG' | string;

export interface Container {
  id: string;
  space_id: string;
  parent_id: string | null;
  name: string;
  code: string | null;
  container_type: ContainerType;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface ContainerTree extends Container {
  children: ContainerTree[];
}

export interface Item {
  id: string;
  space_id: string;
  container_id: string;
  name: string;
  quantity: number | string;
  unit: string;
  status: string;
  tags: string[];
  item_metadata: Record<string, any>;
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
  quantity?: number;
  unit?: string;
  status?: string;
  tags?: string[];
  item_metadata?: Record<string, any>;
}

export interface UpdateItemPayload {
  name?: string;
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

export interface ActivityEvent {
  id: string;
  space_id: string;
  actor_id: string;
  event_type: string;
  timestamp: string;
  payload: Record<string, any>;
}

export interface PaginatedEvents {
  events: ActivityEvent[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}


