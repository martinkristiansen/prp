import type { AllergenState, Item, ItemDomain, PrecisionLevel, WasteReason } from './inventory';
import type { ProcurementItem } from './procurement';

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
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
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
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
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
