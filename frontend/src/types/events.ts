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
