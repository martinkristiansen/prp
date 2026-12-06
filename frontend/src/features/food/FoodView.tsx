import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ChefHat, Layers, RefreshCw, Search, Utensils } from 'lucide-react';
import { updateItem } from '../../api/containers';
import {
  bootstrapKitchenLocations,
  consumeFood,
  fetchFoodOverview,
  markFoodOpened,
  updateFoodPrecision,
} from '../../api/food';
import {
  createMealPlanEntry,
  createRecipe,
  createTaskFromRecipe,
  fetchMealPlanEntries,
  fetchRecipe,
  fetchRecipes,
  seedStarterRecipes,
  shopMissingForMealPlan,
  shopMissingForRecipe,
  updateMealPlanEntry,
} from '../../api/recipes';
import { fetchItemTemplates } from '../../api/templates';
import { CookRecipeModal } from '../../components/CookRecipeModal';
import { EditItemModal } from '../../components/EditItemModal';
import { FoodWasteModal } from '../../components/FoodWasteModal';
import { ImageLightboxModal } from '../../components/ImageLightboxModal';
import { MealPlanEntryModal } from '../../components/MealPlanEntryModal';
import { RecipeModal } from '../../components/RecipeModal';
import { ModuleHeader } from '../../components/ui/ModuleHeader';
import { SegmentedTabs } from '../../components/ui/SegmentedTabs';
import { useI18n } from '../../i18n/I18nContext';
import type {
  Container,
  FoodIngredientGroup,
  FoodLot,
  FoodOverview,
  Item,
  ItemTemplate,
  MealPlanEntry,
  PrecisionLevel,
  Recipe,
  UpdateItemPayload,
} from '../../types/domain';
import { FoodMealPlanTab } from './FoodMealPlanTab';
import { FoodQuickCaptureBar } from './FoodQuickCaptureBar';
import { FoodRecipesTab } from './FoodRecipesTab';
import { FoodStockTab, FoodViewMode, LotFilter } from './FoodStockTab';

interface FoodViewProps {
  spaceId: string;
  allContainers: Container[];
  canWrite: boolean;
  refreshTrigger?: number;
  selectedItemId?: string | null;
  onSelectItem?: (item: Item | null) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onFoodActivity?: () => void | Promise<void>;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
  onOpenTemplatesModal?: () => void;
  onRefreshTree?: () => void | Promise<void>;
}

type FoodSubTab = 'inventory' | 'recipes' | 'mealplan';

export const FoodView: React.FC<FoodViewProps> = ({
  spaceId,
  allContainers,
  canWrite,
  refreshTrigger = 0,
  selectedItemId,
  onSelectItem,
  onShowToast,
  onFoodActivity,
  onAddToProcurement,
  onOpenTemplatesModal,
  onRefreshTree,
}) => {
  const { t } = useI18n();
  const [overview, setOverview] = useState<FoodOverview | null>(null);
  const [foodTemplates, setFoodTemplates] = useState<ItemTemplate[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [mealPlanEntries, setMealPlanEntries] = useState<MealPlanEntry[]>([]);
  const [subTab, setSubTab] = useState<FoodSubTab>('inventory');
  const [isLoading, setIsLoading] = useState(false);
  const [isBootstrapping, setIsBootstrapping] = useState(false);
  const [isSeedingRecipes, setIsSeedingRecipes] = useState(false);
  const [viewMode, setViewMode] = useState<FoodViewMode>('ingredients');
  const [lotFilter, setLotFilter] = useState<LotFilter>('ALL');
  const [searchQuery, setSearchQuery] = useState('');

  // Recipes & Meal Plan state
  const [recipeSearch, setRecipeSearch] = useState('');
  const [recipeMaxPrep, setRecipeMaxPrep] = useState('');
  const [excludedAllergens, setExcludedAllergens] = useState<string[]>([]);
  const [recipeServingsById, setRecipeServingsById] = useState<Record<string, number>>({});
  const [quickRecipeTitle, setQuickRecipeTitle] = useState('');
  const [isQuickRecipeSubmitting, setIsQuickRecipeSubmitting] = useState(false);
  const [busyRecipeId, setBusyRecipeId] = useState<string | null>(null);
  const [editingRecipe, setEditingRecipe] = useState<Recipe | null>(null);
  const [isRecipeModalOpen, setIsRecipeModalOpen] = useState(false);
  const [recipeModalInitialTitle, setRecipeModalInitialTitle] = useState('');
  const [cookingRecipe, setCookingRecipe] = useState<Recipe | null>(null);
  const [cookingMealPlanEntryId, setCookingMealPlanEntryId] = useState<string | null>(null);
  const [editingMealEntry, setEditingMealEntry] = useState<MealPlanEntry | null>(null);
  const [mealPlanDate, setMealPlanDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [mealPlanRecipeId, setMealPlanRecipeId] = useState('');
  const [mealPlanCustomTitle, setMealPlanCustomTitle] = useState('');
  const [mealPlanServings, setMealPlanServings] = useState('4');
  const [isMealPlanSubmitting, setIsMealPlanSubmitting] = useState(false);

  // Stock lot & FEFO state
  const [fefoDraftQty, setFefoDraftQty] = useState<Record<string, string>>({});
  const [fefoDraftUnit, setFefoDraftUnit] = useState<Record<string, string>>({});
  const [busyGroupKey, setBusyGroupKey] = useState<string | null>(null);
  const [busyLotId, setBusyLotId] = useState<string | null>(null);
  const [editingLot, setEditingLot] = useState<FoodLot | null>(null);
  const [wasteLot, setWasteLot] = useState<FoodLot | null>(null);
  const [lightboxMedia, setLightboxMedia] = useState<{ src: string; alt: string } | null>(null);

  const loadFoodData = useCallback(async () => {
    if (!spaceId.trim()) return;
    setIsLoading(true);
    try {
      const [ov, tpls, recList, mealList] = await Promise.all([
        fetchFoodOverview(spaceId),
        fetchItemTemplates(spaceId, { domain: 'FOOD' }).catch(() => []),
        fetchRecipes(spaceId, {
          q: recipeSearch.trim() || undefined,
          maxPrepMinutes: recipeMaxPrep ? Number(recipeMaxPrep) : undefined,
          excludeAllergens: excludedAllergens.length > 0 ? excludedAllergens : undefined,
          sort: 'suggested',
        }).catch(() => []),
        fetchMealPlanEntries(spaceId).catch(() => []),
      ]);
      setOverview(ov);
      setFoodTemplates(tpls);
      setRecipes(recList);
      setMealPlanEntries(mealList);
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke hente matbeholdning', 'error');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, onShowToast, recipeSearch, recipeMaxPrep, excludedAllergens]);

  useEffect(() => {
    void loadFoodData();
  }, [loadFoodData, refreshTrigger]);

  const kitchenContainers = useMemo(() => {
    const foodLocNames = new Set([
      'kjøleskap',
      'fryser',
      'tørrvareskap',
      'matbod',
      'spiskammers',
      'kjøkken',
      'fridge',
      'freezer',
      'pantry',
      'kitchen',
    ]);
    const preferred = allContainers.filter((c) => foodLocNames.has(c.name.trim().toLowerCase()));
    return preferred.length > 0 ? preferred : allContainers;
  }, [allContainers]);

  const hasKitchenContainers = allContainers.some((c) =>
    ['kjøleskap', 'fryser', 'tørrvareskap', 'kjøkken'].includes(c.name.trim().toLowerCase())
  );

  const handleBootstrapKitchen = async () => {
    if (!canWrite || isBootstrapping) return;
    setIsBootstrapping(true);
    try {
      const res = await bootstrapKitchenLocations(spaceId, true);
      onShowToast(
        `Kjøkken klargjort (${res.locations.length} plasseringer, ${res.templates_seeded} nye matmaler).`,
        'success'
      );
      await onRefreshTree?.();
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke klargjøre kjøkken', 'error');
    } finally {
      setIsBootstrapping(false);
    }
  };

  const handleQuickCreateRecipe = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = quickRecipeTitle.trim();
    if (!canWrite || !cleaned || isQuickRecipeSubmitting) return;
    setIsQuickRecipeSubmitting(true);
    try {
      await createRecipe(spaceId, { title: cleaned });
      setQuickRecipeTitle('');
      onShowToast(`Opprettet oppskrift "${cleaned}".`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke opprette oppskrift', 'error');
    } finally {
      setIsQuickRecipeSubmitting(false);
    }
  };

  const handleSeedRecipes = async () => {
    if (!canWrite || isSeedingRecipes) return;
    setIsSeedingRecipes(true);
    try {
      const res = await seedStarterRecipes(spaceId);
      onShowToast(
        res.created_count > 0
          ? `La inn ${res.created_count} norske startoppskrifter.`
          : 'Alle norske startoppskrifter finnes allerede.',
        'success'
      );
      await onRefreshTree?.();
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke legge inn startoppskrifter', 'error');
    } finally {
      setIsSeedingRecipes(false);
    }
  };

  const handleRecipeServingsStep = async (recipe: Recipe, delta: number) => {
    const curr = recipeServingsById[recipe.id] || recipe.target_servings || recipe.base_servings;
    const next = Math.max(1, Math.min(50, curr + delta));
    if (next === curr) return;
    setRecipeServingsById((prev) => ({ ...prev, [recipe.id]: next }));
    try {
      const updated = await fetchRecipe(spaceId, recipe.id, next);
      setRecipes((prev) => prev.map((r) => (r.id === recipe.id ? updated : r)));
    } catch {
      // ignore transient error
    }
  };

  const handleShopMissingRecipe = async (recipe: Recipe) => {
    if (!canWrite || busyRecipeId) return;
    setBusyRecipeId(recipe.id);
    try {
      const servings = recipeServingsById[recipe.id] || recipe.target_servings;
      const res = await shopMissingForRecipe(spaceId, recipe.id, { servings });
      const total = res.created_count + res.updated_count;
      onShowToast(
        total > 0
          ? `La ${res.created_count} ny(e) og oppdaterte ${res.updated_count} vare(r) på handlelisten.`
          : 'Ingen manglende varer å legge på handlelisten (allerede på lager eller handleliste).',
        'success'
      );
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke legge til på handleliste', 'error');
    } finally {
      setBusyRecipeId(null);
    }
  };

  const handleCreateTaskFromRecipe = async (recipe: Recipe) => {
    if (!canWrite || busyRecipeId) return;
    setBusyRecipeId(recipe.id);
    try {
      const servings = recipeServingsById[recipe.id] || recipe.target_servings;
      const res = await createTaskFromRecipe(spaceId, recipe.id, { servings });
      onShowToast(`Klar i Oppgaver & KCS: "${res.task_title}".`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke opprette oppgave', 'error');
    } finally {
      setBusyRecipeId(null);
    }
  };

  const handleQuickPlanRecipe = async (recipe: Recipe) => {
    if (!canWrite || busyRecipeId) return;
    setBusyRecipeId(recipe.id);
    try {
      const servings = recipeServingsById[recipe.id] || recipe.target_servings;
      await createMealPlanEntry(spaceId, {
        planned_date: mealPlanDate || new Date().toISOString().slice(0, 10),
        meal_slot: 'DINNER',
        recipe_id: recipe.id,
        servings,
      });
      onShowToast(`La til "${recipe.title}" i måltidsplanen.`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke planlegge måltid', 'error');
    } finally {
      setBusyRecipeId(null);
    }
  };

  const handleQuickCreateMealPlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || isMealPlanSubmitting) return;
    if (!mealPlanRecipeId && !mealPlanCustomTitle.trim()) {
      onShowToast('Velg en oppskrift eller skriv inn et måltid.', 'error');
      return;
    }
    setIsMealPlanSubmitting(true);
    try {
      await createMealPlanEntry(spaceId, {
        planned_date: mealPlanDate || new Date().toISOString().slice(0, 10),
        meal_slot: 'DINNER',
        recipe_id: mealPlanRecipeId || null,
        custom_title: mealPlanRecipeId ? null : mealPlanCustomTitle.trim(),
        servings: Math.max(1, Math.min(50, Number(mealPlanServings) || 4)),
      });
      setMealPlanCustomTitle('');
      onShowToast('La til måltid i planen.', 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke legge til i måltidsplan', 'error');
    } finally {
      setIsMealPlanSubmitting(false);
    }
  };

  const handleShopMissingMealPlan = async () => {
    if (!canWrite || isLoading) return;
    try {
      const res = await shopMissingForMealPlan(spaceId, {});
      const total = res.created_count + res.updated_count;
      onShowToast(
        total > 0
          ? `Måltidsplan → Handleliste: ${res.created_count} nye, ${res.updated_count} oppdatert.`
          : 'Alt for planlagte måltider finnes allerede på lager eller handleliste.',
        'success'
      );
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere handlelisten', 'error');
    }
  };

  const handleOpenCookForMealEntry = async (entry: MealPlanEntry) => {
    if (!entry.recipe_id) {
      try {
        await updateMealPlanEntry(spaceId, entry.id, { status: 'COOKED' });
        onShowToast('Markerte måltidet som laget.', 'success');
        await loadFoodData();
        await onFoodActivity?.();
      } catch (err: any) {
        onShowToast(err.message || 'Kunne ikke oppdatere måltid', 'error');
      }
      return;
    }
    try {
      const found =
        recipes.find((r) => r.id === entry.recipe_id) ||
        (await fetchRecipe(spaceId, entry.recipe_id, entry.servings));
      setCookingMealPlanEntryId(entry.id);
      setCookingRecipe(found);
    } catch (err: any) {
      onShowToast(err?.message || 'Kunne ikke laste oppskrift for måltidet', 'error');
    }
  };

  const handleFefoConsume = async (group: FoodIngredientGroup) => {
    if (!canWrite || busyGroupKey === group.ingredient_key) return;
    const rawQty = fefoDraftQty[group.ingredient_key] ?? '1';
    const qtyNum = Number(rawQty);
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      onShowToast('Oppgi mengde > 0 for forbruk.', 'error');
      return;
    }
    const unitVal =
      fefoDraftUnit[group.ingredient_key]?.trim() ||
      group.canonical_unit ||
      group.lots[0]?.unit ||
      'stk';

    setBusyGroupKey(group.ingredient_key);
    try {
      const res = await consumeFood(spaceId, {
        template_id: group.template_id || undefined,
        ingredient_key: group.ingredient_key,
        quantity: qtyNum,
        unit: unitVal,
      });
      onShowToast(
        `Forbrukte ${qtyNum} ${unitVal} ${group.display_name} (${res.lots_updated.length} lot oppdatert).`,
        'success'
      );
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke registrere forbruk', 'error');
    } finally {
      setBusyGroupKey(null);
    }
  };

  const handleConsumeEntireLot = async (lot: FoodLot) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await consumeFood(spaceId, { item_id: lot.id, consume_all: true });
      onShowToast(`Markerte "${lot.name}" som brukt opp.`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere matvare', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handleToggleOpened = async (lot: FoodLot) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await markFoodOpened(spaceId, lot.id, { opened: !lot.opened });
      onShowToast(
        !lot.opened ? `Markerte "${lot.name}" som åpnet.` : `Markerte "${lot.name}" som uåpnet.`,
        'success'
      );
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere åpnet-status', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handlePrecisionChange = async (lot: FoodLot, nextPrecision: PrecisionLevel) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await updateFoodPrecision(spaceId, lot.id, {
        precision_level: nextPrecision,
        estimated_percent: nextPrecision === 'ESTIMATED' ? lot.estimated_percent ?? 50 : undefined,
      });
      onShowToast(`Oppdaterte beholdningspresisjon for "${lot.name}".`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere presisjonsnivå', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handleSaveEditedLot = async (payload: UpdateItemPayload) => {
    if (!editingLot) return;
    await updateItem(spaceId, editingLot.id, payload);
    onShowToast(`Oppdaterte "${payload.name || editingLot.name}".`, 'success');
    await loadFoodData();
    await onFoodActivity?.();
  };

  const filteredLots = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return (overview?.items ?? []).filter((lot) => {
      if (lotFilter === 'OPENED' && !lot.opened) return false;
      if (
        lotFilter === 'EXPIRING' &&
        !['OVERDUE', 'CRITICAL', 'UPCOMING'].includes(lot.expiry_severity || '')
      )
        return false;
      if (lotFilter === 'UNCONFIRMED' && lot.precision_level !== 'UNCONFIRMED') return false;
      if (!q) return true;
      return (
        lot.name.toLowerCase().includes(q) ||
        lot.ingredient_key.toLowerCase().includes(q) ||
        lot.container_name.toLowerCase().includes(q) ||
        lot.tags.some((tg) => tg.toLowerCase().includes(q))
      );
    });
  }, [overview?.items, lotFilter, searchQuery]);

  const filteredGroups = useMemo(() => {
    const groups = overview?.ingredient_groups ?? [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return groups;
    return groups.filter(
      (g) =>
        g.display_name.toLowerCase().includes(q) ||
        g.ingredient_key.toLowerCase().includes(q) ||
        g.lots.some((l) => l.container_name.toLowerCase().includes(q))
    );
  }, [overview?.ingredient_groups, searchQuery]);

  return (
    <div data-testid="food-view" className="h-full flex flex-col overflow-hidden">
      <ModuleHeader
        icon={<Utensils className="w-4 h-4" />}
        title={t.food.title}
        subtitle={t.food.subtitle}
        rightSlot={
          <>
            {canWrite && !hasKitchenContainers && (
              <button
                type="button"
                disabled={isBootstrapping}
                onClick={handleBootstrapKitchen}
                data-testid="bootstrap-kitchen-btn"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white transition-colors"
              >
                <ChefHat className="w-3.5 h-3.5" />
                <span>{isBootstrapping ? t.common.loading : t.food.bootstrapKitchen}</span>
              </button>
            )}
            {onOpenTemplatesModal && (
              <button
                type="button"
                onClick={onOpenTemplatesModal}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
              >
                <Layers className="w-3.5 h-3.5 text-slate-500" />
                <span>{t.food.templatesBtn}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => void loadFoodData()}
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              title={t.common.refresh}
            >
              <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </>
        }
      >
        <SegmentedTabs
          activeId={subTab}
          onChange={setSubTab}
          items={[
            {
              id: 'inventory',
              label: t.food.subTabs.inventory,
              count: overview?.summary.total_lots ?? 0,
              testId: 'food-subtab-inventory',
            },
            {
              id: 'recipes',
              label: t.food.subTabs.recipes,
              count: recipes.length,
              testId: 'food-subtab-recipes',
            },
            {
              id: 'mealplan',
              label: t.food.subTabs.mealplan,
              count: mealPlanEntries.filter((e) => e.status === 'PLANNED').length,
              testId: 'food-subtab-mealplan',
            },
          ]}
        />

        {subTab === 'inventory' && (
          <>
            {overview && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">Aktive lotter</div>
                  <div className="font-bold text-slate-900 dark:text-slate-100">
                    {overview.summary.total_lots} ({overview.summary.ingredient_count} varer)
                  </div>
                </div>
                <div className="px-3 py-2 rounded-lg bg-rose-50/70 dark:bg-rose-950/30 border border-rose-200/80 dark:border-rose-900/60">
                  <div className="text-[11px] text-rose-600 dark:text-rose-400">Bruk snart / Utløpt</div>
                  <div className="font-bold text-rose-800 dark:text-rose-200">
                    {overview.summary.overdue_count + overview.summary.critical_count}
                  </div>
                </div>
                <div className="px-3 py-2 rounded-lg bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200/80 dark:border-amber-900/60">
                  <div className="text-[11px] text-amber-700 dark:text-amber-400">Åpnet</div>
                  <div className="font-bold text-amber-900 dark:text-amber-200">
                    {overview.summary.opened_count}
                  </div>
                </div>
                <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">Ubekreftet</div>
                  <div className="font-bold text-slate-900 dark:text-slate-100">
                    {overview.summary.unconfirmed_count}
                  </div>
                </div>
                <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">Forbruk / Svinn (30d)</div>
                  <div className="font-bold text-slate-900 dark:text-slate-100">
                    {overview.summary.consumed_events_30d} / {overview.summary.waste_events_30d}
                  </div>
                </div>
              </div>
            )}

            {canWrite && (
              <FoodQuickCaptureBar
                spaceId={spaceId}
                kitchenContainers={kitchenContainers}
                foodTemplates={foodTemplates}
                onShowToast={onShowToast}
                onCaptured={async () => {
                  await loadFoodData();
                  await onFoodActivity?.();
                }}
              />
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-100 dark:border-slate-800">
              <SegmentedTabs
                activeId={viewMode}
                onChange={setViewMode}
                items={[
                  {
                    id: 'ingredients',
                    label: t.food.viewModes.ingredients,
                    testId: 'food-view-mode-ingredients',
                  },
                  {
                    id: 'locations',
                    label: t.food.viewModes.locations,
                    testId: 'food-view-mode-locations',
                  },
                  {
                    id: 'lots',
                    label: t.food.viewModes.lots,
                    testId: 'food-view-mode-lots',
                  },
                ]}
              />

              <div className="relative w-full sm:w-64">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder={t.common.searchPlaceholder}
                  className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                />
              </div>
            </div>
          </>
        )}
      </ModuleHeader>

      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
        {subTab === 'recipes' && (
          <FoodRecipesTab
            recipes={recipes}
            canWrite={canWrite}
            quickRecipeTitle={quickRecipeTitle}
            isQuickRecipeSubmitting={isQuickRecipeSubmitting}
            isSeedingRecipes={isSeedingRecipes}
            recipeSearch={recipeSearch}
            recipeMaxPrep={recipeMaxPrep}
            excludedAllergens={excludedAllergens}
            recipeServingsById={recipeServingsById}
            busyRecipeId={busyRecipeId}
            onChangeQuickRecipeTitle={setQuickRecipeTitle}
            onQuickCreateRecipe={handleQuickCreateRecipe}
            onOpenCreateModal={() => {
              setEditingRecipe(null);
              setRecipeModalInitialTitle(quickRecipeTitle.trim());
              setIsRecipeModalOpen(true);
            }}
            onSeedRecipes={() => void handleSeedRecipes()}
            onChangeRecipeSearch={setRecipeSearch}
            onChangeRecipeMaxPrep={setRecipeMaxPrep}
            onToggleAllergenFilter={(alg) =>
              setExcludedAllergens((prev) =>
                prev.includes(alg) ? prev.filter((a) => a !== alg) : [...prev, alg]
              )
            }
            onEditRecipe={(recipe) => {
              setEditingRecipe(recipe);
              setIsRecipeModalOpen(true);
            }}
            onOpenLightbox={(src, alt) => setLightboxMedia({ src, alt })}
            onServingsStep={(recipe, delta) => void handleRecipeServingsStep(recipe, delta)}
            onCookRecipe={(recipe) => {
              setCookingMealPlanEntryId(null);
              setCookingRecipe(recipe);
            }}
            onShopMissingRecipe={(recipe) => void handleShopMissingRecipe(recipe)}
            onQuickPlanRecipe={(recipe) => void handleQuickPlanRecipe(recipe)}
            onCreateTaskFromRecipe={(recipe) => void handleCreateTaskFromRecipe(recipe)}
          />
        )}

        {subTab === 'mealplan' && (
          <FoodMealPlanTab
            entries={mealPlanEntries}
            recipes={recipes}
            canWrite={canWrite}
            mealPlanDate={mealPlanDate}
            mealPlanRecipeId={mealPlanRecipeId}
            mealPlanCustomTitle={mealPlanCustomTitle}
            mealPlanServings={mealPlanServings}
            isMealPlanSubmitting={isMealPlanSubmitting}
            onChangeDate={setMealPlanDate}
            onChangeRecipeId={setMealPlanRecipeId}
            onChangeCustomTitle={setMealPlanCustomTitle}
            onChangeServings={setMealPlanServings}
            onSubmitQuickMealPlan={handleQuickCreateMealPlan}
            onShopMissingMealPlan={() => void handleShopMissingMealPlan()}
            onCookMealEntry={(entry) => void handleOpenCookForMealEntry(entry)}
            onEditMealEntry={setEditingMealEntry}
          />
        )}

        {subTab === 'inventory' && (
          <FoodStockTab
            overview={overview}
            isLoading={isLoading}
            canWrite={canWrite}
            hasKitchenContainers={hasKitchenContainers}
            viewMode={viewMode}
            lotFilter={lotFilter}
            filteredGroups={filteredGroups}
            filteredLots={filteredLots}
            selectedItemId={selectedItemId}
            busyGroupKey={busyGroupKey}
            busyLotId={busyLotId}
            fefoDraftQty={fefoDraftQty}
            fefoDraftUnit={fefoDraftUnit}
            onChangeLotFilter={setLotFilter}
            onChangeFefoQty={(key, val) => setFefoDraftQty((prev) => ({ ...prev, [key]: val }))}
            onChangeFefoUnit={(key, val) => setFefoDraftUnit((prev) => ({ ...prev, [key]: val }))}
            onFefoConsume={(group) => void handleFefoConsume(group)}
            onBootstrapKitchen={() => void handleBootstrapKitchen()}
            onSelectItem={onSelectItem}
            onEditLot={setEditingLot}
            onWasteLot={setWasteLot}
            onOpenLightbox={(src, alt) => setLightboxMedia({ src, alt })}
            onPrecisionChange={(lot, next) => void handlePrecisionChange(lot, next)}
            onToggleOpened={(lot) => void handleToggleOpened(lot)}
            onConsumeEntireLot={(lot) => void handleConsumeEntireLot(lot)}
            onAddToProcurement={onAddToProcurement}
          />
        )}
      </div>

      <EditItemModal
        isOpen={Boolean(editingLot)}
        onClose={() => setEditingLot(null)}
        onSubmit={handleSaveEditedLot}
        item={editingLot as unknown as Item | null}
        spaceId={spaceId}
        onShowToast={onShowToast}
        onTemplateCreated={onFoodActivity}
        onMediaChanged={loadFoodData}
      />

      <FoodWasteModal
        isOpen={Boolean(wasteLot)}
        lot={wasteLot}
        spaceId={spaceId}
        onClose={() => setWasteLot(null)}
        onSuccess={async () => {
          await loadFoodData();
          await onFoodActivity?.();
        }}
        onShowToast={onShowToast}
      />

      <RecipeModal
        isOpen={isRecipeModalOpen}
        spaceId={spaceId}
        recipe={editingRecipe}
        initialTitle={recipeModalInitialTitle}
        foodTemplates={foodTemplates}
        onClose={() => {
          setIsRecipeModalOpen(false);
          setEditingRecipe(null);
          setRecipeModalInitialTitle('');
        }}
        onSuccess={async () => {
          await loadFoodData();
          await onFoodActivity?.();
        }}
        onShowToast={onShowToast}
      />

      <CookRecipeModal
        isOpen={Boolean(cookingRecipe)}
        spaceId={spaceId}
        recipe={cookingRecipe}
        initialServings={cookingRecipe ? recipeServingsById[cookingRecipe.id] : undefined}
        mealPlanEntryId={cookingMealPlanEntryId}
        containers={kitchenContainers}
        onClose={() => {
          setCookingRecipe(null);
          setCookingMealPlanEntryId(null);
        }}
        onSuccess={async () => {
          await loadFoodData();
          await onFoodActivity?.();
        }}
        onShowToast={onShowToast}
      />

      <MealPlanEntryModal
        isOpen={Boolean(editingMealEntry)}
        spaceId={spaceId}
        entry={editingMealEntry}
        recipes={recipes}
        onClose={() => setEditingMealEntry(null)}
        onSuccess={async () => {
          await loadFoodData();
          await onFoodActivity?.();
        }}
        onShowToast={onShowToast}
      />

      <ImageLightboxModal
        src={lightboxMedia?.src || null}
        alt={lightboxMedia?.alt}
        onClose={() => setLightboxMedia(null)}
      />
    </div>
  );
};
