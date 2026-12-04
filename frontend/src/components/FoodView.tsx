import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  Check,
  ChefHat,
  Clock,
  Edit3,
  Layers,
  ListChecks,
  MapPin,
  Minus,
  PackageCheck,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Utensils,
} from 'lucide-react';
import {
  AllergenState,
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
} from '../types/domain';
import { createItem, updateItem } from '../api/containers';
import {
  bootstrapKitchenLocations,
  consumeFood,
  fetchFoodOverview,
  markFoodOpened,
  updateFoodPrecision,
} from '../api/food';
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
} from '../api/recipes';
import { fetchItemTemplates } from '../api/templates';
import { EditItemModal } from './EditItemModal';
import { FoodWasteModal } from './FoodWasteModal';
import { RecipeModal } from './RecipeModal';
import { CookRecipeModal } from './CookRecipeModal';
import { MealPlanEntryModal } from './MealPlanEntryModal';
import { ImageLightboxModal } from './ImageLightboxModal';
import { ModuleHeader } from './ui/ModuleHeader';
import { SegmentedTabs } from './ui/SegmentedTabs';
import { useI18n } from '../i18n/I18nContext';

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
type FoodViewMode = 'ingredients' | 'locations' | 'lots';
type LotFilter = 'ALL' | 'OPENED' | 'EXPIRING' | 'UNCONFIRMED';

const COMMON_ALLERGEN_FILTERS = ['melk', 'egg', 'gluten', 'nøtter'] as const;

function getPrecisionBadge(lot: Pick<FoodLot, 'precision_level' | 'quantity' | 'unit' | 'estimated_percent'>) {
  switch (lot.precision_level) {
    case 'ESTIMATED':
      return {
        label:
          lot.estimated_percent != null
            ? `~${lot.estimated_percent} % igjen (Estimert)`
            : `${lot.quantity} ${lot.unit} (Estimert)`,
        cls: 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800',
      };
    case 'AVAILABLE_ONLY':
      return {
        label: 'Har på lager',
        cls: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800',
      };
    case 'UNCONFIRMED':
      return {
        label: 'Bør kontrolleres',
        cls: 'bg-amber-50 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800',
      };
    case 'CONFIRMED':
    default:
      return {
        label: `${lot.quantity} ${lot.unit}`,
        cls: 'bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-100 border-slate-200 dark:border-slate-700',
      };
  }
}

function getExpiryBadge(lot: Pick<FoodLot, 'expiry_date' | 'days_remaining' | 'expiry_severity' | 'expiry_kind'>) {
  if (!lot.expiry_date) return null;
  const days = lot.days_remaining;
  const prefix = lot.expiry_kind === 'USE_BY' ? 'Siste forbruk' : 'Best før';
  if (days !== null && days !== undefined && days < 0) {
    return {
      text: `Utløpt (${lot.expiry_date})`,
      cls: 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800',
    };
  }
  if (lot.expiry_severity === 'CRITICAL') {
    return {
      text: days === 0 ? `${prefix}: I dag` : `${prefix}: om ${days} d (${lot.expiry_date})`,
      cls: 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800',
    };
  }
  if (lot.expiry_severity === 'UPCOMING') {
    return {
      text: `${prefix}: om ${days} d (${lot.expiry_date})`,
      cls: 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-200 dark:border-amber-800',
    };
  }
  return {
    text: `${prefix}: ${lot.expiry_date}`,
    cls: 'bg-slate-50 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700',
  };
}

function renderAllergenBadge(
  state: AllergenState,
  allergens: string[],
  labels: {
    unknownAllergens: string;
    verifiedNoneAllergens: string;
    declaredUnverifiedAllergens: string;
    verifiedContainsAllergens: string;
  }
) {
  if (state === 'VERIFIED_CONTAINS') {
    return (
      <span
        data-testid="allergen-badge-verified-contains"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-orange-50 dark:bg-orange-950/60 text-orange-800 dark:text-orange-300 border border-orange-200 dark:border-orange-800"
      >
        <AlertTriangle className="w-3 h-3" />
        {labels.verifiedContainsAllergens}: {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'DECLARED_UNVERIFIED') {
    return (
      <span
        data-testid="allergen-badge-unverified"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800"
      >
        <ShieldAlert className="w-3 h-3" />
        {labels.declaredUnverifiedAllergens}: {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'VERIFIED_NONE') {
    return (
      <span
        data-testid="allergen-badge-verified-none"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800"
      >
        <ShieldCheck className="w-3 h-3" />
        {labels.verifiedNoneAllergens}
      </span>
    );
  }
  return (
    <span
      data-testid="allergen-badge-unknown"
      className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-50 dark:bg-slate-800/60 text-slate-500 dark:text-slate-400 border border-slate-200/80 dark:border-slate-700"
    >
      <ShieldAlert className="w-3 h-3 text-slate-400" />
      {labels.unknownAllergens}
    </span>
  );
}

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
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(false);
  const [isSeedingRecipes, setIsSeedingRecipes] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<FoodViewMode>('ingredients');
  const [lotFilter, setLotFilter] = useState<LotFilter>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');

  // Recipes & Meal Plan filters / state (EPIC 5)
  const [recipeSearch, setRecipeSearch] = useState<string>('');
  const [recipeMaxPrep, setRecipeMaxPrep] = useState<string>('');
  const [excludedAllergens, setExcludedAllergens] = useState<string[]>([]);
  const [recipeServingsById, setRecipeServingsById] = useState<Record<string, number>>({});
  const [quickRecipeTitle, setQuickRecipeTitle] = useState<string>('');
  const [isQuickRecipeSubmitting, setIsQuickRecipeSubmitting] = useState<boolean>(false);
  const [busyRecipeId, setBusyRecipeId] = useState<string | null>(null);
  const [editingRecipe, setEditingRecipe] = useState<Recipe | null>(null);
  const [isRecipeModalOpen, setIsRecipeModalOpen] = useState<boolean>(false);
  const [recipeModalInitialTitle, setRecipeModalInitialTitle] = useState<string>('');
  const [cookingRecipe, setCookingRecipe] = useState<Recipe | null>(null);
  const [cookingMealPlanEntryId, setCookingMealPlanEntryId] = useState<string | null>(null);
  const [editingMealEntry, setEditingMealEntry] = useState<MealPlanEntry | null>(null);
  const [mealPlanDate, setMealPlanDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [mealPlanRecipeId, setMealPlanRecipeId] = useState<string>('');
  const [mealPlanCustomTitle, setMealPlanCustomTitle] = useState<string>('');
  const [mealPlanServings, setMealPlanServings] = useState<string>('4');
  const [isMealPlanSubmitting, setIsMealPlanSubmitting] = useState<boolean>(false);

  // Quick Capture State (UX-1)
  const [quickName, setQuickName] = useState<string>('');
  const [quickContainerId, setQuickContainerId] = useState<string>('');
  const [quickTemplateId, setQuickTemplateId] = useState<string>('');
  const [showQuickDetails, setShowQuickDetails] = useState<boolean>(false);
  const [quickQty, setQuickQty] = useState<string>('1');
  const [quickUnit, setQuickUnit] = useState<string>('stk');
  const [quickExpiryDate, setQuickExpiryDate] = useState<string>('');
  const [quickExpiryKind, setQuickExpiryKind] = useState<'BEST_BEFORE' | 'USE_BY'>('BEST_BEFORE');
  const [quickPrecision, setQuickPrecision] = useState<PrecisionLevel>('CONFIRMED');
  const [quickEstimatedPct, setQuickEstimatedPct] = useState<string>('100');
  const [quickOpened, setQuickOpened] = useState<boolean>(false);
  const [quickAllergens, setQuickAllergens] = useState<string>('');
  const [isQuickSubmitting, setIsQuickSubmitting] = useState<boolean>(false);

  // Per-ingredient FEFO consumption drafts
  const [fefoDraftQty, setFefoDraftQty] = useState<Record<string, string>>({});
  const [fefoDraftUnit, setFefoDraftUnit] = useState<Record<string, string>>({});
  const [busyGroupKey, setBusyGroupKey] = useState<string | null>(null);
  const [busyLotId, setBusyLotId] = useState<string | null>(null);

  // Modals (UX-2)
  const [editingLot, setEditingLot] = useState<FoodLot | null>(null);
  const [wasteLot, setWasteLot] = useState<FoodLot | null>(null);
  const [lightboxMedia, setLightboxMedia] = useState<{ src: string; alt: string } | null>(null);

  const quickInputRef = useRef<HTMLInputElement | null>(null);
  const quickSubmitRef = useRef<boolean>(false);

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

  const handleToggleAllergenFilter = (alg: string) => {
    setExcludedAllergens((prev) =>
      prev.includes(alg) ? prev.filter((a) => a !== alg) : [...prev, alg]
    );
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
    const found =
      recipes.find((r) => r.id === entry.recipe_id) ||
      (await fetchRecipe(spaceId, entry.recipe_id, entry.servings));
    setCookingMealPlanEntryId(entry.id);
    setCookingRecipe(found);
  };

  // Preferred kitchen containers ordered nicely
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

  // Pick smart default container (prefer Kjøleskap)
  useEffect(() => {
    if (kitchenContainers.length === 0) return;
    const stillValid = kitchenContainers.some((c) => c.id === quickContainerId);
    if (!stillValid) {
      const fridge = kitchenContainers.find((c) => c.name.trim().toLowerCase() === 'kjøleskap');
      setQuickContainerId((fridge || kitchenContainers[0]).id);
    }
  }, [kitchenContainers, quickContainerId]);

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

  const applyFoodTemplate = (tplId: string) => {
    setQuickTemplateId(tplId);
    if (!tplId) return;
    const tpl = foodTemplates.find((t) => t.id === tplId);
    if (!tpl) return;
    if (!quickName.trim()) {
      setQuickName(tpl.name);
    }
    setQuickQty(String(tpl.default_quantity ?? 1));
    setQuickUnit(tpl.default_unit || 'stk');
    const meta = tpl.default_metadata || {};
    if (Array.isArray(meta.allergens)) {
      setQuickAllergens(meta.allergens.join(', '));
    }
    if (tpl.preferred_container_id && kitchenContainers.some((c) => c.id === tpl.preferred_container_id)) {
      setQuickContainerId(tpl.preferred_container_id);
    }
  };

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || quickSubmitRef.current) return;
    const trimmedName = quickName.trim();
    if (!trimmedName) {
      quickInputRef.current?.focus();
      return;
    }
    if (!quickContainerId) {
      onShowToast('Velg eller klargjør en kjøkkenplassering først.', 'error');
      return;
    }

    const tpl = quickTemplateId ? foodTemplates.find((t) => t.id === quickTemplateId) : undefined;
    const parsedAllergens = quickAllergens
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);

    const metadata: Record<string, any> = {
      ...(tpl?.default_metadata || {}),
      ingredient_key: (tpl?.default_metadata?.ingredient_key || trimmedName).toLowerCase(),
      perishable: tpl?.default_metadata?.perishable ?? true,
    };
    if (quickExpiryDate.trim()) {
      metadata.expiry_date = quickExpiryDate.trim();
      metadata.expiry_kind = quickExpiryKind;
    }
    if (quickOpened) {
      metadata.opened = true;
      metadata.opened_at = new Date().toISOString().slice(0, 10);
    }
    if (quickPrecision === 'ESTIMATED') {
      const pct = Number(quickEstimatedPct);
      if (Number.isFinite(pct) && pct >= 0 && pct <= 100) {
        metadata.estimated_percent = Math.round(pct);
      }
    }
    if (parsedAllergens.length > 0) {
      metadata.allergens = parsedAllergens;
    }

    const qtyNum = Number(quickQty);
    quickSubmitRef.current = true;
    setIsQuickSubmitting(true);
    try {
      await createItem(spaceId, quickContainerId, {
        name: trimmedName,
        domain: 'FOOD',
        template_id: quickTemplateId || undefined,
        precision_level: quickPrecision,
        quantity: Number.isFinite(qtyNum) && qtyNum >= 0 ? qtyNum : 1,
        unit: quickUnit.trim() || 'stk',
        status: 'AVAILABLE',
        tags: tpl?.default_tags?.length ? tpl.default_tags : ['mat'],
        item_metadata: metadata,
      });
      onShowToast(`La til "${trimmedName}" i matbeholdningen.`, 'success');
      setQuickName('');
      setQuickTemplateId('');
      setQuickExpiryDate('');
      setQuickOpened(false);
      setQuickAllergens('');
      setQuickPrecision('CONFIRMED');
      setQuickQty('1');
      await loadFoodData();
      await onFoodActivity?.();
      requestAnimationFrame(() => quickInputRef.current?.focus());
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke registrere matvare', 'error');
    } finally {
      quickSubmitRef.current = false;
      setIsQuickSubmitting(false);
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

  const lots = overview?.items ?? [];
  const filteredLots = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return lots.filter((lot) => {
      if (lotFilter === 'OPENED' && !lot.opened) return false;
      if (lotFilter === 'EXPIRING' && !['OVERDUE', 'CRITICAL', 'UPCOMING'].includes(lot.expiry_severity || ''))
        return false;
      if (lotFilter === 'UNCONFIRMED' && lot.precision_level !== 'UNCONFIRMED') return false;
      if (!q) return true;
      return (
        lot.name.toLowerCase().includes(q) ||
        lot.ingredient_key.toLowerCase().includes(q) ||
        lot.container_name.toLowerCase().includes(q) ||
        lot.tags.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [lots, lotFilter, searchQuery]);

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

  const renderLotRow = (lot: FoodLot) => {
    const isSelected = selectedItemId === lot.id;
    const isBusy = busyLotId === lot.id;
    const precBadge = getPrecisionBadge(lot);
    const expBadge = getExpiryBadge(lot);

    return (
      <div
        key={lot.id}
        data-testid={`food-lot-row-${lot.id}`}
        onClick={() => onSelectItem?.(isSelected ? null : (lot as unknown as Item))}
        onDoubleClick={() => {
          if (canWrite) setEditingLot(lot);
        }}
        title="Enkeltklikk for aktivitetslogg • Dobbeltklikk for å redigere"
        className={`p-3.5 rounded-xl border transition-all cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
          isSelected
            ? 'bg-lime-50/70 dark:bg-lime-950/30 border-lime-400 dark:border-lime-700 ring-1 ring-lime-400/50'
            : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-lime-300 dark:hover:border-lime-700'
        }`}
      >
        <div className="flex items-start gap-3 min-w-0">
          {lot.thumbnail_url && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setLightboxMedia({
                  src: lot.image_url || lot.thumbnail_url!,
                  alt: lot.name,
                });
              }}
              onDoubleClick={(e) => e.stopPropagation()}
              title={t.media.lightboxTitle}
              className="shrink-0 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
            >
              <img
                src={lot.thumbnail_url}
                alt={lot.name}
                data-testid={`food-lot-thumbnail-${lot.id}`}
                className="w-10 h-10 object-cover"
              />
            </button>
          )}
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                {lot.name}
              </span>
              <span
                data-testid={`food-lot-qty-${lot.id}`}
                className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${precBadge.cls}`}
              >
                {precBadge.label}
              </span>
              {lot.opened && (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                  Åpnet{lot.opened_at ? ` (${lot.opened_at})` : ''}
                </span>
              )}
              {expBadge && (
                <span
                  className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full border ${expBadge.cls}`}
                >
                  <Calendar className="w-3 h-3" />
                  {expBadge.text}
                </span>
              )}
              {renderAllergenBadge(lot.allergen_state, lot.allergens, t.food)}
            </div>

            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3 h-3 text-slate-400" />
                {lot.container_path}
              </span>
              <span className="text-slate-400 dark:text-slate-500 hidden md:inline">
                {t.common.doubleClickToEdit}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
          {canWrite && (
            <>
              {lot.precision_level !== 'CONFIRMED' && (
                <button
                  type="button"
                  disabled={isBusy}
                  onClick={() => void handlePrecisionChange(lot, 'CONFIRMED')}
                  data-testid={`food-confirm-stock-btn-${lot.id}`}
                  className="inline-flex items-center gap-1 px-2.5 py-1 min-h-[36px] sm:min-h-0 text-xs font-semibold rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/60 transition-colors disabled:opacity-50"
                >
                  <Check className="w-3.5 h-3.5" />
                  <span>{t.mobile.confirmStock}</span>
                </button>
              )}
              <select
                aria-label={`Presisjon for ${lot.name}`}
                data-testid={`food-precision-select-${lot.id}`}
                value={lot.precision_level}
                disabled={isBusy}
                onChange={(e) => void handlePrecisionChange(lot, e.target.value as PrecisionLevel)}
                onDoubleClick={(e) => e.stopPropagation()}
                className="px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
              >
                <option value="CONFIRMED">Bekreftet</option>
                <option value="ESTIMATED">Estimert (%)</option>
                <option value="AVAILABLE_ONLY">Har på lager</option>
                <option value="UNCONFIRMED">Ubekreftet</option>
              </select>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleToggleOpened(lot)}
                data-testid={`food-open-btn-${lot.id}`}
                className={`px-2.5 py-1 text-xs font-medium rounded-lg border transition-colors ${
                  lot.opened
                    ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800'
                    : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                }`}
              >
                {lot.opened ? t.food.openedBtn : t.food.openBtn}
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleConsumeEntireLot(lot)}
                data-testid={`food-consume-lot-btn-${lot.id}`}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors"
                title={t.food.usedBtn}
              >
                <Check className="w-3.5 h-3.5" />
                {t.food.usedBtn}
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => setWasteLot(lot)}
                data-testid={`food-waste-btn-${lot.id}`}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-rose-50 dark:hover:bg-rose-950/50 hover:text-rose-700 dark:hover:text-rose-300 transition-colors"
                title={t.food.wasteBtn}
              >
                <Trash2 className="w-3.5 h-3.5" />
                {t.food.wasteBtn}
              </button>
            </>
          )}

          {onAddToProcurement && (
            <button
              type="button"
              onClick={() => void onAddToProcurement(lot as unknown as Item)}
              data-testid={`food-add-procurement-${lot.id}`}
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 transition-colors"
              title={t.inventory.addToShoppingList}
            >
              <ShoppingCart className="w-3.5 h-3.5" />
            </button>
          )}

          {canWrite && (
            <button
              type="button"
              onClick={() => setEditingLot(lot)}
              onDoubleClick={(e) => e.stopPropagation()}
              data-testid={`food-edit-btn-${lot.id}`}
              aria-label={`Edit ${lot.name}`}
              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5 text-slate-500" />
              <span>{t.common.edit}</span>
            </button>
          )}
        </div>
      </div>
    );
  };

  const hasKitchenContainers = allContainers.some((c) =>
    ['kjøleskap', 'fryser', 'tørrvareskap', 'kjøkken'].includes(c.name.trim().toLowerCase())
  );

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
        {/* Unified Sub-view Switcher */}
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

        {/* Summary Counters (Inventory) */}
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

        {/* Quick Capture Bar (P1 / UX-1) */}
        {canWrite && (
          <form onSubmit={handleQuickCapture} className="space-y-2.5">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Utensils className="w-4 h-4 text-lime-600 dark:text-lime-400 absolute left-3 top-2.5" />
                <input
                  ref={quickInputRef}
                  type="text"
                  value={quickName}
                  onChange={(e) => setQuickName(e.target.value)}
                  data-testid="food-quick-capture-input"
                  placeholder={t.food.quickPlaceholder}
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
                />
              </div>

              <select
                aria-label="Kjøkkenplassering"
                data-testid="food-quick-container-select"
                value={quickContainerId}
                onChange={(e) => setQuickContainerId(e.target.value)}
                className="px-2.5 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
              >
                {kitchenContainers.length === 0 ? (
                  <option value="">{t.inventory.noContainerSelected}</option>
                ) : (
                  kitchenContainers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))
                )}
              </select>

              {foodTemplates.length > 0 && (
                <select
                  aria-label={t.food.templatesBtn}
                  data-testid="food-quick-template-select"
                  value={quickTemplateId}
                  onChange={(e) => applyFoodTemplate(e.target.value)}
                  className="px-2.5 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                >
                  <option value="">{t.food.templatesBtn}...</option>
                  {foodTemplates.map((tpl) => (
                    <option key={tpl.id} value={tpl.id}>
                      {tpl.name} ({tpl.default_quantity} {tpl.default_unit})
                    </option>
                  ))}
                </select>
              )}

              <button
                type="button"
                onClick={() => setShowQuickDetails((p) => !p)}
                data-testid="food-quick-details-toggle"
                className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
              >
                <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
                <span>{t.common.details}</span>
              </button>

              <button
                type="submit"
                disabled={!quickName.trim() || isQuickSubmitting}
                data-testid="food-quick-submit-btn"
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white shadow-sm"
              >
                <Plus className="w-4 h-4" />
                <span>{t.common.add}</span>
              </button>
            </div>

            {showQuickDetails && (
              <div
                data-testid="food-quick-details-panel"
                className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/40 grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs"
              >
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Mengde
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="0"
                    data-testid="food-quick-qty-input"
                    value={quickQty}
                    onChange={(e) => setQuickQty(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Enhet
                  </label>
                  <input
                    type="text"
                    data-testid="food-quick-unit-input"
                    value={quickUnit}
                    onChange={(e) => setQuickUnit(e.target.value)}
                    placeholder="l, ml, kg, g, stk"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Holdbarhetsdato
                  </label>
                  <input
                    type="date"
                    data-testid="food-quick-expiry-input"
                    value={quickExpiryDate}
                    onChange={(e) => setQuickExpiryDate(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Type dato
                  </label>
                  <select
                    value={quickExpiryKind}
                    onChange={(e) => setQuickExpiryKind(e.target.value as 'BEST_BEFORE' | 'USE_BY')}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  >
                    <option value="BEST_BEFORE">Best før</option>
                    <option value="USE_BY">Siste forbruksdag</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Presisjonsnivå
                  </label>
                  <select
                    data-testid="food-quick-precision-select"
                    value={quickPrecision}
                    onChange={(e) => setQuickPrecision(e.target.value as PrecisionLevel)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  >
                    <option value="CONFIRMED">Bekreftet mengde</option>
                    <option value="ESTIMATED">Estimert (%)</option>
                    <option value="AVAILABLE_ONLY">Har på lager</option>
                    <option value="UNCONFIRMED">Ubekreftet</option>
                  </select>
                </div>
                {quickPrecision === 'ESTIMATED' && (
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                      Estimert % igjen
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      data-testid="food-quick-est-pct-input"
                      value={quickEstimatedPct}
                      onChange={(e) => setQuickEstimatedPct(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    />
                  </div>
                )}
                <div>
                  <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                    Allergener (komma)
                  </label>
                  <input
                    type="text"
                    value={quickAllergens}
                    onChange={(e) => setQuickAllergens(e.target.value)}
                    placeholder="melk, egg, gluten"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                  />
                </div>
                <div className="flex items-end pb-1">
                  <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-200">
                    <input
                      type="checkbox"
                      checked={quickOpened}
                      onChange={(e) => setQuickOpened(e.target.checked)}
                      className="rounded border-slate-300 text-amber-600"
                    />
                    <span>Allerede åpnet</span>
                  </label>
                </div>
              </div>
            )}
          </form>
        )}

        {/* View Mode Switcher + Search */}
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

      {/* Main Scroll Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
        {subTab === 'recipes' && (
          <div data-testid="food-recipes-panel" className="space-y-4">
            {/* P1 Quick Capture & Seed */}
            {canWrite && (
              <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-2.5">
                <form onSubmit={handleQuickCreateRecipe} className="flex flex-wrap gap-2">
                  <div className="relative flex-1 min-w-[200px]">
                    <ChefHat className="w-4 h-4 text-lime-600 dark:text-lime-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      value={quickRecipeTitle}
                      onChange={(e) => setQuickRecipeTitle(e.target.value)}
                      data-testid="recipe-quick-capture-input"
                      placeholder="Hurtigoppskrift: Skriv rett (f.eks. Tomatsuppe) og trykk Enter..."
                      className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-lime-500/30 focus:border-lime-500"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingRecipe(null);
                      setRecipeModalInitialTitle(quickRecipeTitle.trim());
                      setIsRecipeModalOpen(true);
                    }}
                    data-testid="recipe-open-create-modal-btn"
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                  >
                    <SlidersHorizontal className="w-3.5 h-3.5 text-indigo-500" />
                    <span>+ Detaljer</span>
                  </button>
                  <button
                    type="submit"
                    disabled={!quickRecipeTitle.trim() || isQuickRecipeSubmitting}
                    data-testid="recipe-quick-submit-btn"
                    className="inline-flex items-center gap-1 px-3.5 py-2 text-xs font-semibold rounded-xl bg-lime-600 hover:bg-lime-700 disabled:opacity-50 text-white"
                  >
                    <Plus className="w-4 h-4" />
                    <span>Legg til</span>
                  </button>
                  <button
                    type="button"
                    disabled={isSeedingRecipes}
                    onClick={() => void handleSeedRecipes()}
                    data-testid="seed-recipes-btn"
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-lime-300 dark:border-lime-800 bg-lime-50 dark:bg-lime-950/40 text-lime-800 dark:text-lime-300 hover:bg-lime-100 dark:hover:bg-lime-900/50"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>{isSeedingRecipes ? 'Legger inn...' : 'Legg inn norske startoppskrifter'}</span>
                  </button>
                </form>
              </div>
            )}

            {/* Suggestion Filter Bar + Hard Allergen Safety Filters */}
            <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative flex-1 min-w-[180px]">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                  <input
                    type="text"
                    value={recipeSearch}
                    onChange={(e) => setRecipeSearch(e.target.value)}
                    data-testid="recipe-search-input"
                    placeholder="Søk i oppskrifter eller ingredienser..."
                    className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <select
                  aria-label="Maks tilberedningstid"
                  value={recipeMaxPrep}
                  onChange={(e) => setRecipeMaxPrep(e.target.value)}
                  data-testid="recipe-max-prep-select"
                  className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                >
                  <option value="">Alle tider</option>
                  <option value="20">Rask (≤ 20 min)</option>
                  <option value="30">Hverdag (≤ 30 min)</option>
                  <option value="45">≤ 45 min</option>
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mr-1">
                  Ekskluder allergener:
                </span>
                {COMMON_ALLERGEN_FILTERS.map((alg) => {
                  const active = excludedAllergens.includes(alg);
                  return (
                    <button
                      key={alg}
                      type="button"
                      onClick={() => handleToggleAllergenFilter(alg)}
                      data-testid={`recipe-allergen-filter-${alg}`}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors ${
                        active
                          ? 'bg-orange-600 text-white border-orange-600'
                          : 'bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100'
                      }`}
                    >
                      Uten {alg}
                    </button>
                  );
                })}
                {excludedAllergens.length > 0 && (
                  <span
                    data-testid="recipe-allergen-safety-notice"
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-orange-700 dark:text-orange-300 ml-1"
                  >
                    <ShieldCheck className="w-3.5 h-3.5" />
                    Viser kun oppskrifter med verifisert allergeninnhold
                  </span>
                )}
              </div>
            </div>

            {/* Recipe Cards */}
            {recipes.length === 0 ? (
              <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center space-y-2.5 text-xs">
                <ChefHat className="w-10 h-10 mx-auto text-lime-500 stroke-1" />
                <div className="font-bold text-sm text-slate-800 dark:text-slate-100">
                  {excludedAllergens.length > 0
                    ? 'Ingen oppskrifter med verifisert allergeninnhold passer filteret'
                    : 'Ingen oppskrifter funnet'}
                </div>
                <p className="text-slate-500 dark:text-slate-400 max-w-md mx-auto">
                  Registrer en ny oppskrift med navn + Enter, eller legg inn norske startoppskrifter for å matche direkte mot matbeholdningen din.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {recipes.map((recipe) => {
                  const isBusy = busyRecipeId === recipe.id;
                  const activeServings = recipeServingsById[recipe.id] || recipe.target_servings;
                  return (
                    <div
                      key={recipe.id}
                      data-testid={`recipe-card-${recipe.id}`}
                      onDoubleClick={() => {
                        if (canWrite) {
                          setEditingRecipe(recipe);
                          setIsRecipeModalOpen(true);
                        }
                      }}
                      className="p-4 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-lime-400 dark:hover:border-lime-700 transition-all space-y-3 cursor-pointer"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2.5">
                        <div className="flex items-start gap-3 min-w-0">
                          {recipe.thumbnail_url && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setLightboxMedia({
                                  src: recipe.image_url || recipe.thumbnail_url!,
                                  alt: recipe.title,
                                });
                              }}
                              onDoubleClick={(e) => e.stopPropagation()}
                              title={t.media.lightboxTitle}
                              className="shrink-0 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-lime-500 transition-all"
                            >
                              <img
                                src={recipe.thumbnail_url}
                                alt={recipe.title}
                                data-testid={`recipe-thumbnail-${recipe.id}`}
                                className="w-12 h-12 object-cover"
                              />
                            </button>
                          )}
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                                {recipe.title}
                              </h3>
                            {recipe.category && (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                                {recipe.category}
                              </span>
                            )}
                            <span
                              data-testid={`recipe-availability-${recipe.id}`}
                              className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                                recipe.ingredients.length === 0
                                  ? 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'
                                  : recipe.can_cook_now
                                  ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                                  : recipe.missing_required_count === 0 && recipe.uncertain_required_count > 0
                                  ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                                  : 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800'
                              }`}
                            >
                              {recipe.ingredients.length === 0
                                ? 'Mangler ingrediensliste'
                                : recipe.can_cook_now
                                ? 'Kan lages nå'
                                : recipe.missing_required_count === 0 && recipe.uncertain_required_count > 0
                                ? `Sjekk beholdning (${recipe.uncertain_required_count})`
                                : `Mangler ${recipe.missing_required_count} vare(r)`}
                            </span>
                            {recipe.expiring_lots_used_count > 0 && (
                              <span
                                data-testid={`recipe-expiring-rescue-${recipe.id}`}
                                className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-900 dark:text-amber-200 border border-amber-300 dark:border-amber-800"
                              >
                                <Sparkles className="w-2.5 h-2.5" />
                                Redder {recipe.expiring_lots_used_count} utløpsvare(r)
                              </span>
                            )}
                            {recipe.allergen_verification_state === 'VERIFIED' ? (
                              <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                                <ShieldCheck className="w-2.5 h-2.5" />
                                {recipe.known_allergens.length > 0
                                  ? `Allergener: ${recipe.known_allergens.join(', ')}`
                                  : 'Verifisert uten allergener'}
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
                                <ShieldAlert className="w-2.5 h-2.5" />
                                Ukjent allergeninnhold
                              </span>
                            )}
                          </div>
                          {recipe.summary && (
                            <p className="text-xs text-slate-600 dark:text-slate-400">{recipe.summary}</p>
                          )}
                          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3 h-3" />
                              {recipe.prep_minutes} min
                            </span>
                            <span>Laget {recipe.times_cooked} ganger</span>
                            <span className="hidden md:inline text-slate-400">
                              Dobbeltklikk for å redigere
                            </span>
                          </div>
                        </div>
                        </div>

                        {/* Servings Stepper + Edit Button */}
                        <div
                          className="flex items-center gap-1.5 shrink-0"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs">
                            <button
                              type="button"
                              onClick={() => void handleRecipeServingsStep(recipe, -1)}
                              data-testid={`recipe-servings-dec-${recipe.id}`}
                              aria-label="Færre porsjoner"
                              className="p-1.5 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-l-lg"
                            >
                              <Minus className="w-3 h-3" />
                            </button>
                            <span
                              data-testid={`recipe-servings-val-${recipe.id}`}
                              className="px-2 font-bold text-slate-800 dark:text-slate-100"
                            >
                              {activeServings} porsj.
                            </span>
                            <button
                              type="button"
                              onClick={() => void handleRecipeServingsStep(recipe, 1)}
                              data-testid={`recipe-servings-inc-${recipe.id}`}
                              aria-label="Flere porsjoner"
                              className="p-1.5 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-r-lg"
                            >
                              <Plus className="w-3 h-3" />
                            </button>
                          </div>

                          {canWrite && (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingRecipe(recipe);
                                setIsRecipeModalOpen(true);
                              }}
                              onDoubleClick={(e) => e.stopPropagation()}
                              data-testid={`recipe-edit-btn-${recipe.id}`}
                              aria-label={`Edit ${recipe.title}`}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                            >
                              <Edit3 className="w-3 h-3" />
                              <span>Edit</span>
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Ingredients Coverage Pills */}
                      {recipe.ingredients.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {recipe.ingredients.map((ing) => {
                            const statusCls =
                              ing.stock_status === 'AVAILABLE'
                                ? 'bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                                : ing.stock_status === 'UNCERTAIN'
                                ? 'bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                                : ing.stock_status === 'PARTIAL'
                                ? 'bg-orange-50 dark:bg-orange-950/50 text-orange-800 dark:text-orange-300 border-orange-200 dark:border-orange-800'
                                : 'bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800';
                            return (
                              <span
                                key={ing.id}
                                className={`text-[11px] px-2 py-0.5 rounded-full border font-medium ${statusCls}`}
                                title={`Behøver ${ing.scaled_quantity} ${ing.unit} · Bekreftet ${ing.available_quantity} ${ing.unit}`}
                              >
                                {ing.name}: {ing.scaled_quantity} {ing.unit}
                                {ing.is_optional ? ' (valgfri)' : ''}
                                {ing.stock_status === 'PARTIAL'
                                  ? ` (mangler ${ing.missing_quantity})`
                                  : ing.stock_status === 'UNCERTAIN'
                                  ? ' (sjekk)'
                                  : ing.stock_status === 'MISSING'
                                  ? ' (mangler)'
                                  : ''}
                              </span>
                            );
                          })}
                        </div>
                      )}

                      {recipe.experience_notes.length > 0 && (
                        <div className="text-[11px] text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-800/50 px-2.5 py-1.5 rounded-lg border border-slate-200/70 dark:border-slate-700/70">
                          <strong>Erfaringer:</strong> {recipe.experience_notes.join(' · ')}
                        </div>
                      )}

                      {/* Actions Footer */}
                      {canWrite && (
                        <div
                          className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100 dark:border-slate-800"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => {
                              setCookingMealPlanEntryId(null);
                              setCookingRecipe(recipe);
                            }}
                            data-testid={`recipe-cook-btn-${recipe.id}`}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white disabled:opacity-50"
                          >
                            <ChefHat className="w-3.5 h-3.5" />
                            <span>Lag mat nå</span>
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleShopMissingRecipe(recipe)}
                            data-testid={`recipe-shop-missing-btn-${recipe.id}`}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-emerald-50 dark:hover:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300"
                          >
                            <ShoppingCart className="w-3.5 h-3.5" />
                            <span>+ Handleliste (manglende)</span>
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleQuickPlanRecipe(recipe)}
                            data-testid={`recipe-plan-btn-${recipe.id}`}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                          >
                            <Calendar className="w-3.5 h-3.5 text-lime-600" />
                            <span>+ Måltidsplan</span>
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleCreateTaskFromRecipe(recipe)}
                            data-testid={`recipe-create-task-btn-${recipe.id}`}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-indigo-50 dark:hover:bg-indigo-950/40 text-indigo-700 dark:text-indigo-300"
                          >
                            <ListChecks className="w-3.5 h-3.5" />
                            <span>{recipe.linked_task_def_id ? 'Åpne/opprett oppgave' : 'Oppgave'}</span>
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {subTab === 'mealplan' && (
          <div data-testid="food-mealplan-panel" className="space-y-4">
            <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                    Planlagte måltider
                  </h3>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">
                    Måltidsplanen påvirker ikke beholdningen før du trykker «Lag nå».
                  </p>
                </div>
                {canWrite && (
                  <button
                    type="button"
                    onClick={() => void handleShopMissingMealPlan()}
                    data-testid="mealplan-shop-missing-btn"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white"
                  >
                    <ShoppingCart className="w-3.5 h-3.5" />
                    <span>Send manglende til handlelisten</span>
                  </button>
                )}
              </div>

              {canWrite && (
                <form onSubmit={handleQuickCreateMealPlan} className="grid grid-cols-12 gap-2">
                  <div className="col-span-6 sm:col-span-3">
                    <input
                      type="date"
                      value={mealPlanDate}
                      onChange={(e) => setMealPlanDate(e.target.value)}
                      data-testid="mealplan-quick-date-input"
                      className="w-full px-2.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    />
                  </div>
                  <div className="col-span-6 sm:col-span-3">
                    <select
                      aria-label="Velg oppskrift"
                      value={mealPlanRecipeId}
                      onChange={(e) => setMealPlanRecipeId(e.target.value)}
                      data-testid="mealplan-quick-recipe-select"
                      className="w-full px-2.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    >
                      <option value="">Fri tekst / egen rett...</option>
                      {recipes.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.title}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="col-span-7 sm:col-span-3">
                    <input
                      type="text"
                      disabled={Boolean(mealPlanRecipeId)}
                      value={mealPlanCustomTitle}
                      onChange={(e) => setMealPlanCustomTitle(e.target.value)}
                      data-testid="mealplan-quick-title-input"
                      placeholder={mealPlanRecipeId ? 'Oppskrift valgt' : 'Eller skriv middag...'}
                      className="w-full px-2.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 disabled:opacity-50"
                    />
                  </div>
                  <div className="col-span-2 sm:col-span-1">
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={mealPlanServings}
                      onChange={(e) => setMealPlanServings(e.target.value)}
                      className="w-full px-2 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-center"
                      title="Porsjoner"
                    />
                  </div>
                  <div className="col-span-3 sm:col-span-2">
                    <button
                      type="submit"
                      disabled={isMealPlanSubmitting}
                      data-testid="mealplan-quick-submit-btn"
                      className="w-full h-full inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-lime-600 hover:bg-lime-700 text-white font-semibold"
                    >
                      <Plus className="w-4 h-4" />
                      <span>Planlegg</span>
                    </button>
                  </div>
                </form>
              )}
            </div>

            {mealPlanEntries.length === 0 ? (
              <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center text-xs text-slate-500 dark:text-slate-400">
                Ingen planlagte måltider ennå. Legg til fra Oppskrifter eller rett ovenfor.
              </div>
            ) : (
              <div className="space-y-2">
                {mealPlanEntries.map((entry) => (
                  <div
                    key={entry.id}
                    data-testid={`mealplan-entry-${entry.id}`}
                    onDoubleClick={() => {
                      if (canWrite) setEditingMealEntry(entry);
                    }}
                    className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-lime-400 dark:hover:border-lime-700 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 cursor-pointer"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                          {entry.planned_date}
                        </span>
                        <span className="font-bold text-sm text-slate-900 dark:text-slate-100">
                          {entry.recipe_title || entry.custom_title}
                        </span>
                        <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                          {entry.servings} porsj.
                        </span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                            entry.status === 'COOKED'
                              ? 'bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                              : entry.status === 'SKIPPED'
                              ? 'bg-slate-100 dark:bg-slate-800 text-slate-500 border-slate-200 dark:border-slate-700'
                              : 'bg-lime-50 dark:bg-lime-950/50 text-lime-700 dark:text-lime-300 border-lime-200 dark:border-lime-800'
                          }`}
                        >
                          {entry.status === 'COOKED'
                            ? 'Laget'
                            : entry.status === 'SKIPPED'
                            ? 'Hoppet over'
                            : 'Planlagt'}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        {entry.recipe_id
                          ? entry.can_cook_now
                            ? 'Ingredienser klare i beholdningen'
                            : `Mangler ${entry.missing_required_count} vare(r)`
                          : 'Egendefinert måltid'}
                        {entry.notes ? ` · ${entry.notes}` : ''}
                        <span className="hidden md:inline text-slate-400 ml-2">
                          · Dobbeltklikk for å redigere
                        </span>
                      </div>
                    </div>

                    {canWrite && (
                      <div className="flex items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
                        {entry.status === 'PLANNED' && (
                          <button
                            type="button"
                            onClick={() => void handleOpenCookForMealEntry(entry)}
                            data-testid={`mealplan-cook-btn-${entry.id}`}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
                          >
                            <ChefHat className="w-3 h-3" />
                            <span>Lag nå</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setEditingMealEntry(entry)}
                          onDoubleClick={(e) => e.stopPropagation()}
                          data-testid={`mealplan-edit-btn-${entry.id}`}
                          aria-label={`Edit ${entry.recipe_title || entry.custom_title || 'meal'}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                        >
                          <Edit3 className="w-3 h-3" />
                          <span>Edit</span>
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {subTab === 'inventory' && (
          <>
        {/* Attention Panel: Expiring Soon, Opened & Unconfirmed */}
        {overview && overview.attention_items.length > 0 && (
          <div
            data-testid="food-attention-section"
            className="p-3.5 rounded-xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/60 dark:bg-amber-950/25 space-y-2.5"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold text-amber-900 dark:text-amber-200">
                <Sparkles className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                <span>Bruk snart &amp; Trenger oppmerksomhet ({overview.attention_items.length})</span>
              </div>
            </div>
            <div className="space-y-2">
              {overview.attention_items.slice(0, 6).map((lot) => renderLotRow(lot))}
            </div>
          </div>
        )}

        {/* Empty State */}
        {(!overview || lots.length === 0) && !isLoading ? (
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center space-y-3">
            <ChefHat className="w-10 h-10 mx-auto text-lime-500 stroke-1" />
            <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">
              Ingen matvarer registrert ennå
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
              Matvarer lagres som vanlige ressurser i kjøkkenplasseringene dine (Kjøleskap, Fryser,
              Tørrvareskap) uten å forstyrre søket etter verktøy og eiendeler.
            </p>
            {canWrite && !hasKitchenContainers && (
              <button
                type="button"
                onClick={handleBootstrapKitchen}
                data-testid="empty-bootstrap-kitchen-btn"
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-lime-600 hover:bg-lime-700 text-white"
              >
                <ChefHat className="w-4 h-4" />
                <span>Klargjør kjøkken + norske matmaler</span>
              </button>
            )}
          </div>
        ) : viewMode === 'ingredients' ? (
          <div className="space-y-3">
            {filteredGroups.map((group) => {
              const expBadge = group.earliest_expiry
                ? getExpiryBadge({
                    expiry_date: group.earliest_expiry,
                    days_remaining: group.days_remaining,
                    expiry_severity: group.worst_severity,
                    expiry_kind: 'BEST_BEFORE',
                  })
                : null;
              const isGroupBusy = busyGroupKey === group.ingredient_key;
              return (
                <div
                  key={group.ingredient_key}
                  data-testid={`food-ingredient-group-${group.ingredient_key}`}
                  className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-2xs"
                >
                  <div className="p-3.5 bg-slate-50/70 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2.5">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm text-slate-900 dark:text-slate-100">
                          {group.display_name}
                        </span>
                        <span
                          data-testid={`food-group-total-${group.ingredient_key}`}
                          className="text-xs font-semibold px-2 py-0.5 rounded-full bg-lime-100 dark:bg-lime-950/70 text-lime-800 dark:text-lime-300 border border-lime-200 dark:border-lime-800"
                        >
                          {group.total_quantity ?? '?'} {group.canonical_unit || ''}
                          {group.has_mixed_units ? ' (blandet)' : ''}
                        </span>
                        <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                          {group.lot_count} lot{group.lot_count === 1 ? '' : 'er'}
                          {group.opened_count > 0 ? ` • ${group.opened_count} åpnet` : ''}
                        </span>
                        {expBadge && (
                          <span
                            className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${expBadge.cls}`}
                          >
                            Tidligste: {expBadge.text}
                          </span>
                        )}
                        {renderAllergenBadge(group.allergen_state, group.allergens, t.food)}
                      </div>
                    </div>

                    {canWrite && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <input
                          type="number"
                          step="any"
                          min="0.01"
                          aria-label={`Forbruk mengde ${group.display_name}`}
                          data-testid={`fefo-qty-${group.ingredient_key}`}
                          value={fefoDraftQty[group.ingredient_key] ?? '1'}
                          onChange={(e) =>
                            setFefoDraftQty((prev) => ({
                              ...prev,
                              [group.ingredient_key]: e.target.value,
                            }))
                          }
                          className="w-16 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                        />
                        <input
                          type="text"
                          aria-label={`Forbruk enhet ${group.display_name}`}
                          data-testid={`fefo-unit-${group.ingredient_key}`}
                          value={
                            fefoDraftUnit[group.ingredient_key] ??
                            group.canonical_unit ??
                            'stk'
                          }
                          onChange={(e) =>
                            setFefoDraftUnit((prev) => ({
                              ...prev,
                              [group.ingredient_key]: e.target.value,
                            }))
                          }
                          className="w-14 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                        />
                        <button
                          type="button"
                          disabled={isGroupBusy}
                          onClick={() => void handleFefoConsume(group)}
                          data-testid={`fefo-consume-btn-${group.ingredient_key}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white"
                          title="Trekk fra eldste/åpnede lot først (FEFO)"
                        >
                          <PackageCheck className="w-3.5 h-3.5" />
                          <span>Trekk (FEFO)</span>
                        </button>
                      </div>
                    )}
                  </div>

                  <div className="p-2.5 space-y-2">
                    {group.lots.map((lot) => renderLotRow(lot))}
                  </div>
                </div>
              );
            })}
          </div>
        ) : viewMode === 'locations' ? (
          <div className="space-y-3">
            {(overview?.locations ?? []).map((loc) => (
              <div
                key={loc.container_id}
                className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden"
              >
                <div className="px-4 py-2.5 bg-slate-50/70 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-800 dark:text-slate-100">
                    <MapPin className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />
                    <span>{loc.container_path}</span>
                    <span className="font-normal text-slate-500">({loc.item_count} varer)</span>
                  </div>
                  {loc.attention_count > 0 && (
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300">
                      {loc.attention_count} krever fokus
                    </span>
                  )}
                </div>
                <div className="p-2.5 space-y-2">
                  {loc.lots.length === 0 ? (
                    <p className="text-xs text-slate-400 px-2 py-1">Tom plassering.</p>
                  ) : (
                    loc.lots.map((lot) => renderLotRow(lot))
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {(
                [
                  { id: 'ALL', label: 'Alle' },
                  { id: 'OPENED', label: 'Åpnet' },
                  { id: 'EXPIRING', label: 'Snart utløp / Utløpt' },
                  { id: 'UNCONFIRMED', label: 'Ubekreftet' },
                ] as const
              ).map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setLotFilter(f.id)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors ${
                    lotFilter === f.id
                      ? 'bg-lime-600 text-white border-lime-600'
                      : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <div className="space-y-2">
              {filteredLots.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-400">
                  Ingen matvarer matcher gjeldende filter.
                </div>
              ) : (
                filteredLots.map((lot) => renderLotRow(lot))
              )}
            </div>
          </div>
        )}
          </>
        )}
      </div>

      {/* Modals (UX-2 / UX-3 parity) */}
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
