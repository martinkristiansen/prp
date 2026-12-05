export type ProcurementStatus =
  | 'SUGGESTED'
  | 'PLANNED'
  | 'IN_CART'
  | 'PURCHASED'
  | 'RECEIVED'
  | 'CANCELLED';

export type ProcurementSource = 'MANUAL' | 'TASK_RESTOCK' | 'LOW_STOCK' | 'MEAL_PLAN';

export interface ProcurementItem {
  id: string;
  space_id: string;
  title: string;
  status: ProcurementStatus;
  source: ProcurementSource;
  quantity: number | string;
  unit: string;
  category?: string | null;
  linked_item_id?: string | null;
  linked_item_name?: string | null;
  linked_item_quantity?: number | string | null;
  linked_item_unit?: string | null;
  linked_item_status?: string | null;
  preferred_container_id?: string | null;
  preferred_container_name?: string | null;
  preferred_container_path?: string | null;
  source_task_instance_id?: string | null;
  trip_id?: string | null;
  estimated_price?: number | string | null;
  actual_price?: number | string | null;
  currency: string;
  notes?: string | null;
  purchased_at?: string | null;
  received_at?: string | null;
  created_by?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProcurementSummary {
  suggested_count: number;
  planned_count: number;
  in_cart_count: number;
  purchased_count: number;
  received_count: number;
  estimated_total: number | string;
  currency: string;
}

export interface ProcurementListResponse {
  items: ProcurementItem[];
  summary: ProcurementSummary;
}

export interface ShoppingTrip {
  id: string;
  space_id: string;
  store_name?: string | null;
  total_actual_price?: number | string | null;
  currency: string;
  notes?: string | null;
  completed_by?: string | null;
  completed_at: string;
  created_at: string;
  item_count: number;
}

export interface CreateProcurementItemPayload {
  title: string;
  status?: ProcurementStatus;
  source?: ProcurementSource;
  quantity?: number;
  unit?: string;
  category?: string | null;
  linked_item_id?: string | null;
  preferred_container_id?: string | null;
  estimated_price?: number | null;
  currency?: string;
  notes?: string | null;
}

export interface UpdateProcurementItemPayload {
  title?: string;
  status?: ProcurementStatus;
  quantity?: number;
  unit?: string;
  category?: string | null;
  linked_item_id?: string | null;
  preferred_container_id?: string | null;
  estimated_price?: number | null;
  actual_price?: number | null;
  currency?: string;
  notes?: string | null;
}

export interface CompleteTripItemOverride {
  procurement_item_id: string;
  quantity?: number;
  actual_price?: number | null;
  target_container_id?: string | null;
}

export interface CompleteTripPayload {
  item_ids?: string[];
  store_name?: string | null;
  total_actual_price?: number | null;
  currency?: string;
  notes?: string | null;
  auto_receive?: boolean;
  default_container_id?: string | null;
  item_overrides?: CompleteTripItemOverride[];
}

export interface CompleteTripResponse {
  trip: ShoppingTrip;
  items: ProcurementItem[];
  purchased_count: number;
  received_count: number;
  pending_receive_count: number;
}

export interface ReceiveProcurementItemPayload {
  container_id?: string | null;
  quantity?: number;
  actual_price?: number | null;
  currency?: string;
}
