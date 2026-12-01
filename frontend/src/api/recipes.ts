import {
  CookRecipePayload,
  CookRecipeResponse,
  CreateMealPlanEntryPayload,
  CreateRecipePayload,
  CreateRecipeTaskResponse,
  MealPlanEntry,
  Recipe,
  ShopMissingResponse,
  UpdateMealPlanEntryPayload,
  UpdateRecipePayload,
} from '../types/domain';
import { requestJson } from './http';

export async function fetchRecipes(
  spaceId: string,
  params: {
    q?: string;
    category?: string;
    servings?: number;
    maxPrepMinutes?: number;
    excludeAllergens?: string[];
    allowUnverifiedAllergens?: boolean;
    includeArchived?: boolean;
    sort?: 'suggested' | 'title';
  } = {}
): Promise<Recipe[]> {
  const query = new URLSearchParams();
  if (params.q) query.set('q', params.q);
  if (params.category) query.set('category', params.category);
  if (params.servings) query.set('servings', String(params.servings));
  if (params.maxPrepMinutes) query.set('max_prep_minutes', String(params.maxPrepMinutes));
  if (params.excludeAllergens && params.excludeAllergens.length > 0) {
    query.set('exclude_allergens', params.excludeAllergens.join(','));
  }
  if (params.allowUnverifiedAllergens) query.set('allow_unverified_allergens', 'true');
  if (params.includeArchived) query.set('include_archived', 'true');
  if (params.sort) query.set('sort', params.sort);
  const qs = query.toString();

  return requestJson<Recipe[]>(
    `/api/spaces/${spaceId}/recipes${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to load recipes'
  );
}

export async function fetchRecipe(
  spaceId: string,
  recipeId: string,
  servings?: number
): Promise<Recipe> {
  const qs = servings ? `?servings=${servings}` : '';
  return requestJson<Recipe>(
    `/api/spaces/${spaceId}/recipes/${recipeId}${qs}`,
    { method: 'GET' },
    'Failed to load recipe'
  );
}

export async function createRecipe(
  spaceId: string,
  payload: CreateRecipePayload
): Promise<Recipe> {
  return requestJson<Recipe>(
    `/api/spaces/${spaceId}/recipes`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create recipe'
  );
}

export async function updateRecipe(
  spaceId: string,
  recipeId: string,
  payload: UpdateRecipePayload
): Promise<Recipe> {
  return requestJson<Recipe>(
    `/api/spaces/${spaceId}/recipes/${recipeId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update recipe'
  );
}

export async function deleteRecipe(spaceId: string, recipeId: string): Promise<void> {
  await requestJson<{ status: string }>(
    `/api/spaces/${spaceId}/recipes/${recipeId}`,
    { method: 'DELETE' },
    'Failed to delete recipe'
  );
}

export async function seedStarterRecipes(
  spaceId: string
): Promise<{ created_count: number; skipped_count: number; created_titles: string[] }> {
  return requestJson(
    `/api/spaces/${spaceId}/recipes/seed`,
    { method: 'POST', body: JSON.stringify({}) },
    'Failed to seed starter recipes'
  );
}

export async function shopMissingForRecipe(
  spaceId: string,
  recipeId: string,
  payload: { servings?: number; include_uncertain?: boolean; include_optional?: boolean } = {}
): Promise<ShopMissingResponse> {
  return requestJson<ShopMissingResponse>(
    `/api/spaces/${spaceId}/recipes/${recipeId}/shop-missing`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to add missing ingredients to shopping list'
  );
}

export async function cookRecipe(
  spaceId: string,
  recipeId: string,
  payload: CookRecipePayload = {}
): Promise<CookRecipeResponse> {
  return requestJson<CookRecipeResponse>(
    `/api/spaces/${spaceId}/recipes/${recipeId}/cook`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to cook recipe'
  );
}

export async function createTaskFromRecipe(
  spaceId: string,
  recipeId: string,
  payload: { servings?: number; due_at?: string | null } = {}
): Promise<CreateRecipeTaskResponse> {
  return requestJson<CreateRecipeTaskResponse>(
    `/api/spaces/${spaceId}/recipes/${recipeId}/create-task`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create task from recipe'
  );
}

export async function fetchMealPlanEntries(
  spaceId: string,
  params: { dateFrom?: string; dateTo?: string } = {}
): Promise<MealPlanEntry[]> {
  const query = new URLSearchParams();
  if (params.dateFrom) query.set('date_from', params.dateFrom);
  if (params.dateTo) query.set('date_to', params.dateTo);
  const qs = query.toString();
  return requestJson<MealPlanEntry[]>(
    `/api/spaces/${spaceId}/meal-plan${qs ? `?${qs}` : ''}`,
    { method: 'GET' },
    'Failed to load meal plan'
  );
}

export async function createMealPlanEntry(
  spaceId: string,
  payload: CreateMealPlanEntryPayload
): Promise<MealPlanEntry> {
  return requestJson<MealPlanEntry>(
    `/api/spaces/${spaceId}/meal-plan`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to create meal plan entry'
  );
}

export async function updateMealPlanEntry(
  spaceId: string,
  entryId: string,
  payload: UpdateMealPlanEntryPayload
): Promise<MealPlanEntry> {
  return requestJson<MealPlanEntry>(
    `/api/spaces/${spaceId}/meal-plan/${entryId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    'Failed to update meal plan entry'
  );
}

export async function deleteMealPlanEntry(spaceId: string, entryId: string): Promise<void> {
  await requestJson<{ status: string }>(
    `/api/spaces/${spaceId}/meal-plan/${entryId}`,
    { method: 'DELETE' },
    'Failed to delete meal plan entry'
  );
}

export async function shopMissingForMealPlan(
  spaceId: string,
  payload: { date_from?: string; date_to?: string; include_uncertain?: boolean } = {}
): Promise<ShopMissingResponse> {
  return requestJson<ShopMissingResponse>(
    `/api/spaces/${spaceId}/meal-plan/shop-missing`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
    'Failed to add meal plan missing ingredients'
  );
}
