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

export type KnowledgeStatus = 'DRAFT' | 'VERIFIED';
export type AssignmentMode = 'DIRECT' | 'ROUND_ROBIN' | 'BOUNTY_POOL';
export type RecurrenceMode = 'FIXED' | 'FLOATING' | 'TRIGGER';
export type FollowUpAssignmentMode = 'INHERIT_PREVIOUS' | 'BOUNTY_POOL' | 'USE_TARGET_DEFAULT';
export type TaskInstanceStatus = 'SCHEDULED' | 'OPEN' | 'IN_PROGRESS' | 'SNOOZED' | 'DONE' | 'SKIPPED';

export interface KnowledgeContent {
  steps: string[];
  pitfalls: string[];
  equipment_notes: string[];
}

export interface TaskResourceRequirement {
  id: string;
  space_id: string;
  task_def_id: string;
  resource_id?: string | null;
  template_id?: string | null;
  template_name?: string | null;
  ingredient_key?: string | null;
  quantity_needed: number | string;
  is_consumable: boolean;
  resource_name?: string | null;
  available_quantity?: number | string | null;
  unit?: string | null;
  status?: string | null;
  is_low_stock?: boolean;
  container_id?: string | null;
  container_name?: string | null;
}

export interface RecurrenceRule {
  id: string;
  space_id: string;
  task_def_id: string;
  mode: RecurrenceMode;
  rrule_string?: string | null;
  interval_days?: number | null;
  trigger_condition?: string | null;
  grace_period_days: number;
  is_active: boolean;
}

export interface TaskFollowUpRule {
  id: string;
  space_id: string;
  source_task_def_id: string;
  target_task_def_id: string;
  target_task_title?: string | null;
  trigger_status: string;
  delay_minutes: number;
  due_window_minutes?: number | null;
  assignment_mode: FollowUpAssignmentMode;
  is_optional: boolean;
  sort_order: number;
  created_at: string;
}

export interface TaskDefinition {
  id: string;
  space_id: string;
  title: string;
  summary?: string | null;
  asset_id?: string | null;
  asset_name?: string | null;
  asset_container_id?: string | null;
  container_id?: string | null;
  container_name?: string | null;
  container_path?: string | null;
  category?: string | null;
  estimated_minutes: number;
  difficulty_weight: number;
  base_points: number;
  knowledge_status: KnowledgeStatus;
  knowledge_content: KnowledgeContent;
  default_assignment_mode: AssignmentMode;
  default_assignee_id?: string | null;
  last_assigned_member_id?: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  recurrence_rule?: RecurrenceRule | null;
  resource_requirements: TaskResourceRequirement[];
  follow_up_rules: TaskFollowUpRule[];
  immediate_instance?: TaskInstance | null;
  has_low_stock_resources?: boolean;
  low_stock_resource_count?: number;
}

export interface TaskInstance {
  id: string;
  space_id: string;
  task_def_id: string;
  assigned_to?: string | null;
  assigned_to_email?: string | null;
  status: TaskInstanceStatus;
  parent_instance_id?: string | null;
  chain_root_id?: string | null;
  available_at: string;
  due_at?: string | null;
  completed_at?: string | null;
  actual_minutes?: number | null;
  completion_notes?: string | null;
  created_at: string;
  task_title?: string | null;
  task_summary?: string | null;
  category?: string | null;
  estimated_minutes?: number | null;
  difficulty_weight?: number | null;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus | null;
  knowledge_content?: KnowledgeContent | null;
  asset_id?: string | null;
  asset_name?: string | null;
  asset_container_id?: string | null;
  container_id?: string | null;
  container_name?: string | null;
  container_path?: string | null;
  parent_task_title?: string | null;
  is_chained_deadline_bonus_eligible: boolean;
  resource_requirements: TaskResourceRequirement[];
  optional_follow_ups: TaskFollowUpRule[];
  has_low_stock_resources?: boolean;
  low_stock_resource_count?: number;
}

export interface TaskContextFilter {
  containerId?: string;
  assetId?: string;
  includeSubcontainers?: boolean;
  label: string;
}

export interface TaskCompletePayload {
  member_id?: string;
  actual_minutes?: number;
  completion_notes?: string;
  update_estimate?: boolean;
  append_step?: string;
  append_pitfall?: string;
  append_equipment_note?: string;
  mark_verified?: boolean;
  triggered_optional_rules?: string[];
}

export interface RecurrenceRuleInputPayload {
  mode: RecurrenceMode;
  rrule_string?: string | null;
  interval_days?: number | null;
  trigger_condition?: string | null;
  grace_period_days?: number;
  is_active?: boolean;
}

export interface TaskResourceRequirementInputPayload {
  resource_id?: string | null;
  template_id?: string | null;
  ingredient_key?: string | null;
  unit?: string | null;
  quantity_needed: number;
  is_consumable: boolean;
}

export interface TaskDefinitionCreatePayload {
  title: string;
  summary?: string | null;
  asset_id?: string | null;
  container_id?: string | null;
  category?: string | null;
  estimated_minutes?: number;
  difficulty_weight?: number;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus;
  knowledge_content?: KnowledgeContent;
  default_assignment_mode?: AssignmentMode;
  default_assignee_id?: string | null;
  create_immediate_instance?: boolean;
  recurrence_rule?: RecurrenceRuleInputPayload | null;
  resource_requirements?: TaskResourceRequirementInputPayload[];
}

export interface TaskDefinitionUpdatePayload {
  title?: string;
  summary?: string | null;
  asset_id?: string | null;
  container_id?: string | null;
  category?: string | null;
  estimated_minutes?: number;
  difficulty_weight?: number;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus;
  knowledge_content?: KnowledgeContent;
  default_assignment_mode?: AssignmentMode;
  default_assignee_id?: string | null;
  is_archived?: boolean;
  recurrence_rule?: RecurrenceRuleInputPayload | null;
  resource_requirements?: TaskResourceRequirementInputPayload[];
}

export interface TaskCompleteResponse {
  instance: TaskInstance;
  points_earned: number;
  bonus_applied: boolean;
  next_recurrence_instance?: TaskInstance | null;
  spawned_follow_ups: TaskInstance[];
  deducted_resources: Array<{
    item_id: string;
    item_name: string;
    deducted: string;
    new_quantity: string;
    status: string;
  }>;
}

export interface RewardLedgerEntry {
  id: string;
  space_id: string;
  member_id: string;
  member_email?: string | null;
  instance_id?: string | null;
  points_delta: number;
  reason: string;
  created_at: string;
}

export interface MemberRewardBalance {
  member_id: string;
  email: string;
  subject_id?: string | null;
  role_name?: string | null;
  balance: number;
}

export interface RewardSummary {
  space_id: string;
  members: MemberRewardBalance[];
  recent_ledger: RewardLedgerEntry[];
}

export interface CurrentUser {
  actor_id: string;
  email: string;
  subject_id?: string | null;
  role: string;
  space_id: string;
  capabilities: string[];
}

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

export interface FoodLot {
  id: string;
  space_id: string;
  container_id: string;
  container_name: string;
  container_path: string;
  name: string;
  domain: ItemDomain;
  template_id?: string | null;
  ingredient_key: string;
  precision_level: PrecisionLevel;
  quantity: number | string;
  unit: string;
  status: string;
  tags: string[];
  item_metadata: Record<string, any>;
  expiry_date?: string | null;
  expiry_kind?: string | null;
  days_remaining?: number | null;
  expiry_severity?: 'OVERDUE' | 'CRITICAL' | 'UPCOMING' | 'OK' | null;
  opened: boolean;
  opened_at?: string | null;
  perishable: boolean;
  estimated_percent?: number | null;
  food_category?: string | null;
  allergen_state: AllergenState;
  allergens: string[];
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FoodIngredientGroup {
  ingredient_key: string;
  display_name: string;
  template_id?: string | null;
  lot_count: number;
  opened_count: number;
  total_quantity?: number | string | null;
  canonical_unit?: string | null;
  has_mixed_units: boolean;
  earliest_expiry?: string | null;
  days_remaining?: number | null;
  worst_severity?: 'OVERDUE' | 'CRITICAL' | 'UPCOMING' | 'OK' | null;
  allergen_state: AllergenState;
  allergens: string[];
  precision_levels: PrecisionLevel[];
  lots: FoodLot[];
}

export interface FoodLocationGroup {
  container_id: string;
  container_name: string;
  container_path: string;
  container_type: string;
  item_count: number;
  attention_count: number;
  lots: FoodLot[];
}

export interface FoodOverview {
  items: FoodLot[];
  ingredient_groups: FoodIngredientGroup[];
  locations: FoodLocationGroup[];
  attention_items: FoodLot[];
  summary: {
    total_lots: number;
    ingredient_count: number;
    overdue_count: number;
    critical_count: number;
    upcoming_count: number;
    unconfirmed_count: number;
    opened_count: number;
    consumed_events_30d: number;
    waste_events_30d: number;
  };
}

export interface FoodConsumePayload {
  item_id?: string;
  template_id?: string | null;
  ingredient_key?: string;
  quantity?: number;
  unit?: string;
  consume_all?: boolean;
  notes?: string;
}

export interface FoodConsumeResponse {
  lots_updated: Array<{
    item_id: string;
    item_name: string;
    deducted_quantity: number | string;
    unit: string;
    remaining_quantity: number | string;
    status: string;
  }>;
  remaining_requested: number | string;
  restock_suggested: boolean;
}

export interface FoodWastePayload {
  quantity?: number;
  waste_all?: boolean;
  reason: WasteReason;
  notes?: string;
}

export interface FoodPrecisionPayload {
  precision_level: PrecisionLevel;
  quantity?: number;
  unit?: string;
  estimated_percent?: number | null;
}

export interface FoodOpenPayload {
  opened: boolean;
  opened_at?: string;
  expiry_date?: string;
}

export type IngredientStockStatus = 'AVAILABLE' | 'UNCERTAIN' | 'PARTIAL' | 'MISSING';
export type RecipeAllergenVerification = 'VERIFIED' | 'INCOMPLETE';
export type MealSlot = 'BREAKFAST' | 'LUNCH' | 'DINNER' | 'OTHER';
export type MealPlanStatus = 'PLANNED' | 'COOKED' | 'SKIPPED';

export interface RecipeIngredient {
  id: string;
  recipe_id: string;
  name: string;
  ingredient_key: string;
  template_id?: string | null;
  quantity: number | string;
  unit: string;
  is_optional: boolean;
  substitute_note?: string | null;
  sort_order: number;
  scaled_quantity: number | string;
  available_quantity: number | string;
  missing_quantity: number | string;
  stock_status: IngredientStockStatus;
  has_expiring_lot: boolean;
  allergen_state: AllergenState;
  allergens: string[];
}

export interface Recipe {
  id: string;
  space_id: string;
  title: string;
  summary?: string | null;
  category?: string | null;
  base_servings: number;
  target_servings: number;
  prep_minutes: number;
  steps: string[];
  tags: string[];
  equipment_notes: string[];
  experience_notes: string[];
  knowledge_status: 'DRAFT' | 'VERIFIED';
  linked_task_def_id?: string | null;
  linked_task_title?: string | null;
  times_cooked: number;
  last_cooked_at?: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  ingredients: RecipeIngredient[];
  can_cook_now: boolean;
  missing_required_count: number;
  uncertain_required_count: number;
  available_required_count: number;
  coverage_ratio: number;
  expiring_lots_used_count: number;
  expiring_lot_names: string[];
  allergen_verification_state: RecipeAllergenVerification;
  known_allergens: string[];
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
}

export interface RecipeIngredientInput {
  name: string;
  ingredient_key?: string | null;
  template_id?: string | null;
  quantity: number;
  unit: string;
  is_optional?: boolean;
  substitute_note?: string | null;
  sort_order?: number;
}

export interface CreateRecipePayload {
  title: string;
  summary?: string | null;
  category?: string | null;
  base_servings?: number;
  prep_minutes?: number;
  steps?: string[];
  tags?: string[];
  equipment_notes?: string[];
  experience_notes?: string[];
  knowledge_status?: 'DRAFT' | 'VERIFIED';
  linked_task_def_id?: string | null;
  ingredients?: RecipeIngredientInput[];
}

export interface UpdateRecipePayload {
  title?: string;
  summary?: string | null;
  category?: string | null;
  base_servings?: number;
  prep_minutes?: number;
  steps?: string[];
  tags?: string[];
  equipment_notes?: string[];
  experience_notes?: string[];
  knowledge_status?: 'DRAFT' | 'VERIFIED';
  linked_task_def_id?: string | null;
  is_archived?: boolean;
  ingredients?: RecipeIngredientInput[];
}

export interface ShopMissingResponse {
  created_count: number;
  updated_count: number;
  skipped_count: number;
  items: ProcurementItem[];
}

export interface RecipeCookOverride {
  ingredient_id?: string;
  ingredient_key?: string;
  quantity: number;
  unit?: string;
  skip?: boolean;
}

export interface CookRecipePayload {
  servings?: number;
  overrides?: RecipeCookOverride[];
  meal_plan_entry_id?: string;
  new_experience_note?: string;
  mark_verified?: boolean;
  create_leftover?: boolean;
  leftover_name?: string;
  leftover_quantity?: number;
  leftover_unit?: string;
  leftover_container_id?: string;
  leftover_expiry_days?: number;
}

export interface CookRecipeResponse {
  recipe: Recipe;
  lot_changes: FoodConsumeResponse['lots_updated'];
  leftover_item?: Item | null;
  meal_plan_entry_id?: string | null;
}

export interface CreateRecipeTaskResponse {
  created_definition: boolean;
  created_instance: boolean;
  task_definition_id: string;
  task_instance_id: string;
  task_title: string;
}

export interface MealPlanEntry {
  id: string;
  space_id: string;
  planned_date: string;
  meal_slot: MealSlot;
  recipe_id?: string | null;
  custom_title?: string | null;
  servings: number;
  status: MealPlanStatus;
  notes?: string | null;
  cooked_at?: string | null;
  created_at: string;
  updated_at: string;
  recipe_title?: string | null;
  prep_minutes?: number | null;
  can_cook_now: boolean;
  missing_required_count: number;
}

export interface CreateMealPlanEntryPayload {
  planned_date: string;
  meal_slot?: MealSlot;
  recipe_id?: string | null;
  custom_title?: string | null;
  servings?: number;
  notes?: string | null;
}

export interface UpdateMealPlanEntryPayload {
  planned_date?: string;
  meal_slot?: MealSlot;
  recipe_id?: string | null;
  custom_title?: string | null;
  servings?: number;
  status?: MealPlanStatus;
  notes?: string | null;
}

export interface SpaceSummary {
  id: string;
  name: string;
  role: string;
  container_count: number;
  item_count: number;
  is_empty: boolean;
  created_at?: string | null;
}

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

export type QuestStatus = 'IN_PROGRESS' | 'CLAIMABLE' | 'CLAIMED';

export interface DataQualityQuest {
  quest_key: string;
  track: string;
  milestone_target: number;
  current_count: number;
  progress_percent: number;
  points_reward: number;
  status: QuestStatus;
  target_module: 'inventory' | 'food' | 'tasks';
}

export interface QuestsOverview {
  quests: DataQualityQuest[];
  claimable_count: number;
  claimed_count: number;
}

export interface QuestClaimResponse {
  quest_key: string;
  points_awarded: number;
  new_balance: number;
  overview: QuestsOverview;
}

