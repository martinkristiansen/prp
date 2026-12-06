import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  ChefHat,
  ListChecks,
  Plus,
  ShoppingCart,
  Utensils,
} from 'lucide-react';
import {
  Container,
  CreateContainerPayload,
  LifecycleAlert,
  MealPlanEntry,
  ProcurementItem,
  ProcurementSummary,
  Recipe,
  SpaceModuleKey,
  TaskInstance,
} from '../types/domain';
import { fetchLifecycleAlerts } from '../api/lifecycle';
import { fetchTaskInstances } from '../api/tasks';
import { fetchMealPlanEntries, fetchRecipes } from '../api/recipes';
import { createProcurementItem, fetchProcurementItems } from '../api/procurement';
import { useI18n } from '../i18n/I18nContext';
import { OnboardingWelcomeCard } from './OnboardingWelcomeCard';

export type AppModule = 'today' | 'inventory' | 'food' | 'tasks' | 'procurement';

interface TodayViewProps {
  spaceId: string;
  spaceName: string;
  allContainers: Container[];
  enabledModules?: SpaceModuleKey[];
  isTreeLoading: boolean;
  canWrite: boolean;
  refreshTrigger: number;
  onNavigateModule: (mod: AppModule) => void;
  onNavigateToInventory: (containerId: string, itemId?: string | null) => void;
  onCreateFirstLocation: (payload: CreateContainerPayload) => Promise<void>;
  onSeedKitchen: () => Promise<void>;
  onSeedRecipes: () => Promise<void>;
  onSeedTasks: () => Promise<void>;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onProcurementChanged: () => void | Promise<void>;
}

export const TodayView: React.FC<TodayViewProps> = ({
  spaceId,
  spaceName,
  allContainers,
  enabledModules = ['inventory', 'tasks', 'procurement', 'food', 'integrations'],
  isTreeLoading,
  canWrite,
  refreshTrigger,
  onNavigateModule,
  onNavigateToInventory,
  onCreateFirstLocation,
  onSeedKitchen,
  onSeedRecipes,
  onSeedTasks,
  onShowToast,
  onProcurementChanged,
}) => {
  const { locale, t } = useI18n();
  const [alerts, setAlerts] = useState<LifecycleAlert[]>([]);
  const [readyTasks, setReadyTasks] = useState<TaskInstance[]>([]);
  const [mealEntries, setMealEntries] = useState<MealPlanEntry[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [shoppingItems, setShoppingItems] = useState<ProcurementItem[]>([]);
  const [shoppingSummary, setShoppingSummary] = useState<ProcurementSummary | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [quickShopTitle, setQuickShopTitle] = useState('');
  const [isQuickShopSaving, setIsQuickShopSaving] = useState(false);

  const todayIso = useMemo(() => new Date().toISOString().slice(0, 10), []);
  const hasTasks = enabledModules.includes('tasks');
  const hasFood = enabledModules.includes('food');
  const hasProcurement = enabledModules.includes('procurement');
  const hasInventoryOrFood = enabledModules.includes('inventory') || hasFood;

  const loadTodayOverview = useCallback(async () => {
    if (!spaceId.trim() || allContainers.length === 0) return;
    setLoadError(null);
    const failures: string[] = [];
    const safeFetch = async <T, F = T>(promise: Promise<T>, fallback: F, label: string): Promise<T | F> => {
      try {
        return await promise;
      } catch (err: any) {
        if (err?.name !== 'AbortError') {
          failures.push(label);
        }
        return fallback;
      }
    };
    const [alertsRes, tasksRes, mealsRes, recipesRes, shopRes] = await Promise.all([
      hasInventoryOrFood
        ? safeFetch(fetchLifecycleAlerts(spaceId, { domain: 'ALL' }), { alerts: [] as LifecycleAlert[] }, 'alerts')
        : Promise.resolve({ alerts: [] as LifecycleAlert[] }),
      hasTasks
        ? safeFetch(fetchTaskInstances(spaceId, 'ready_now'), [] as TaskInstance[], 'tasks')
        : Promise.resolve([] as TaskInstance[]),
      hasFood
        ? safeFetch(fetchMealPlanEntries(spaceId, { dateFrom: todayIso, dateTo: todayIso }), [] as MealPlanEntry[], 'meals')
        : Promise.resolve([] as MealPlanEntry[]),
      hasFood
        ? safeFetch(fetchRecipes(spaceId, { sort: 'suggested' }), [] as Recipe[], 'recipes')
        : Promise.resolve([] as Recipe[]),
      hasProcurement
        ? safeFetch(fetchProcurementItems(spaceId, { activeOnly: true }), { items: [] as ProcurementItem[], summary: null }, 'procurement')
        : Promise.resolve({ items: [] as ProcurementItem[], summary: null }),
    ]);
    setAlerts(alertsRes.alerts || []);
    setReadyTasks(tasksRes);
    setMealEntries(mealsRes);
    setRecipes(recipesRes);
    setShoppingItems(shopRes.items || []);
    setShoppingSummary(shopRes.summary || null);
    if (failures.length > 0) {
      setLoadError(
        locale === 'no'
          ? `Kunne ikke hente alle oversiktsdata (${failures.join(', ')}).`
          : `Could not load all overview data (${failures.join(', ')}).`
      );
    }
  }, [spaceId, allContainers.length, todayIso, hasInventoryOrFood, hasTasks, hasFood, hasProcurement, locale]);

  useEffect(() => {
    void loadTodayOverview();
  }, [loadTodayOverview, refreshTrigger]);

  const handleQuickAddShopping = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = quickShopTitle.trim();
    if (!cleaned || !canWrite || isQuickShopSaving) return;
    setIsQuickShopSaving(true);
    try {
      await createProcurementItem(spaceId, {
        title: cleaned,
        status: 'PLANNED',
        source: 'MANUAL',
      });
      setQuickShopTitle('');
      onShowToast(`${t.today.quickAddShoppingSuccess}: "${cleaned}"`, 'success');
      await loadTodayOverview();
      await onProcurementChanged();
    } catch (err: any) {
      onShowToast(err.message || 'Error', 'error');
    } finally {
      setIsQuickShopSaving(false);
    }
  };

  if (allContainers.length === 0 && !isTreeLoading) {
    return (
      <div data-testid="today-view" className="h-full overflow-y-auto px-4 sm:px-6 py-4">
        <OnboardingWelcomeCard
          canWrite={canWrite}
          onCreateFirstLocation={onCreateFirstLocation}
          onSeedKitchen={onSeedKitchen}
          onSeedRecipes={onSeedRecipes}
          onSeedTasks={onSeedTasks}
        />
      </div>
    );
  }

  const formattedDate = new Date().toLocaleDateString(locale === 'no' ? 'nb-NO' : 'en-US', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  });

  const activeShoppingCount = shoppingSummary
    ? shoppingSummary.planned_count + shoppingSummary.in_cart_count + shoppingSummary.suggested_count
    : shoppingItems.length;

  return (
    <div data-testid="today-view" className="h-full overflow-y-auto bg-slate-50/70 dark:bg-slate-950">
      <div className="max-w-5xl mx-auto p-4 sm:p-6 space-y-5">
        {/* Calm Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">
              {t.today.title} &middot; {spaceName}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 capitalize mt-0.5">
              {formattedDate} &mdash; {t.today.subtitle}
            </p>
          </div>
        </div>

        {loadError && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-300 flex items-center gap-2"
          >
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{loadError}</span>
          </div>
        )}

        {/* 2x2 Calm Overview Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* 1. Alerts */}
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <CalendarClock className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                  <span>{t.today.alertsTitle}</span>
                </h3>
                {alerts.length > 0 && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
                    {alerts.length}
                  </span>
                )}
              </div>

              {alerts.length === 0 ? (
                <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 py-3">
                  <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
                  <span>{t.today.noAlerts}</span>
                </div>
              ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                  {alerts.slice(0, 4).map((a) => (
                    <li key={`${a.item_id}-${a.alert_type}`} className="py-2 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          if (a.domain === 'FOOD') {
                            onNavigateModule('food');
                          } else {
                            onNavigateToInventory(a.container_id, a.item_id);
                          }
                        }}
                        className="text-left min-w-0 flex items-center gap-2 hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
                      >
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                        <span className="text-xs font-medium text-slate-800 dark:text-slate-200 truncate">
                          {a.item_name}
                        </span>
                      </button>
                      <span className="text-xs text-slate-500 dark:text-slate-400 shrink-0">
                        {a.due_date}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigateModule('food')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
              >
                <span>{t.today.openAlerts}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </section>

          {/* 2. Ready Tasks */}
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <ListChecks className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                  <span>{t.today.tasksTitle}</span>
                </h3>
                {readyTasks.length > 0 && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    {readyTasks.length}
                  </span>
                )}
              </div>

              {readyTasks.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 py-3">
                  {t.today.noReadyTasks}
                </p>
              ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                  {readyTasks.slice(0, 4).map((task) => (
                    <li key={task.id} className="py-2 flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-slate-800 dark:text-slate-200 truncate">
                        {task.task_title}
                      </span>
                      <span className="text-xs text-slate-500 dark:text-slate-400 shrink-0">
                        {task.base_points ?? 10} p
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigateModule('tasks')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
              >
                <span>{t.today.openTasks}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </section>

          {/* 3. Meals & Recipes */}
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <Utensils className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                  <span>{t.today.mealsTitle}</span>
                </h3>
              </div>

              {mealEntries.length > 0 ? (
                <div className="space-y-2">
                  <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                    {t.today.plannedToday}
                  </div>
                  <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                    {mealEntries.slice(0, 3).map((m) => (
                      <li key={m.id} className="py-1.5 flex items-center justify-between gap-2 text-xs">
                        <span className="font-medium text-slate-800 dark:text-slate-200 truncate">
                          {m.recipe_title || m.custom_title || 'Meal'}
                        </span>
                        <span className="text-slate-500 dark:text-slate-400 shrink-0">
                          {m.servings} porsj.
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : recipes.length > 0 ? (
                <div className="space-y-2">
                  <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                    {t.today.suggestedRecipes}
                  </div>
                  <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                    {recipes.slice(0, 2).map((r) => (
                      <li key={r.id} className="py-1.5 flex items-center justify-between gap-2 text-xs">
                        <span className="font-medium text-slate-800 dark:text-slate-200 flex items-center gap-1.5 truncate">
                          <ChefHat className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                          <span className="truncate">{r.title}</span>
                        </span>
                        <span className="text-slate-500 dark:text-slate-400 shrink-0">
                          {r.prep_minutes} min
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="text-xs text-slate-500 dark:text-slate-400 py-3">
                  {t.today.noMealsOrRecipes}
                </p>
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigateModule('food')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
              >
                <span>{t.today.openFood}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </section>

          {/* 4. Shopping List */}
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 flex flex-col justify-between gap-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <ShoppingCart className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                  <span>{t.today.shoppingTitle}</span>
                </h3>
                {activeShoppingCount > 0 && (
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    {activeShoppingCount} {t.today.shoppingSummary}
                  </span>
                )}
              </div>

              {canWrite && (
                <form onSubmit={handleQuickAddShopping} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={quickShopTitle}
                    onChange={(e) => setQuickShopTitle(e.target.value)}
                    placeholder={t.today.quickAddShoppingPlaceholder}
                    className="flex-1 px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
                  />
                  <button
                    type="submit"
                    disabled={!quickShopTitle.trim() || isQuickShopSaving}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-45 text-white text-xs font-semibold transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>{t.common.add}</span>
                  </button>
                </form>
              )}

              {shoppingItems.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 py-1">
                  {t.today.shoppingEmpty}
                </p>
              ) : (
                <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                  {shoppingItems.slice(0, 3).map((item) => (
                    <li key={item.id} className="py-1.5 flex items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-slate-800 dark:text-slate-200 truncate">
                        {item.title}
                      </span>
                      <span className="text-slate-500 dark:text-slate-400 shrink-0">
                        {item.quantity} {item.unit}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-end">
              <button
                type="button"
                onClick={() => onNavigateModule('procurement')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
              >
                <span>{t.today.openShopping}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
