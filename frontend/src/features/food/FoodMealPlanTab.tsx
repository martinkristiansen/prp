import React from 'react';
import { ChefHat, Edit3, Plus, ShoppingCart } from 'lucide-react';
import type { MealPlanEntry, Recipe } from '../../types/domain';

interface FoodMealPlanTabProps {
  entries: MealPlanEntry[];
  recipes: Recipe[];
  canWrite: boolean;
  mealPlanDate: string;
  mealPlanRecipeId: string;
  mealPlanCustomTitle: string;
  mealPlanServings: string;
  isMealPlanSubmitting: boolean;
  onChangeDate: (val: string) => void;
  onChangeRecipeId: (val: string) => void;
  onChangeCustomTitle: (val: string) => void;
  onChangeServings: (val: string) => void;
  onSubmitQuickMealPlan: (e: React.FormEvent) => void;
  onShopMissingMealPlan: () => void;
  onCookMealEntry: (entry: MealPlanEntry) => void;
  onEditMealEntry: (entry: MealPlanEntry) => void;
}

export const FoodMealPlanTab: React.FC<FoodMealPlanTabProps> = ({
  entries,
  recipes,
  canWrite,
  mealPlanDate,
  mealPlanRecipeId,
  mealPlanCustomTitle,
  mealPlanServings,
  isMealPlanSubmitting,
  onChangeDate,
  onChangeRecipeId,
  onChangeCustomTitle,
  onChangeServings,
  onSubmitQuickMealPlan,
  onShopMissingMealPlan,
  onCookMealEntry,
  onEditMealEntry,
}) => {
  return (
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
              onClick={onShopMissingMealPlan}
              data-testid="mealplan-shop-missing-btn"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white"
            >
              <ShoppingCart className="w-3.5 h-3.5" />
              <span>Send manglende til handlelisten</span>
            </button>
          )}
        </div>

        {canWrite && (
          <form onSubmit={onSubmitQuickMealPlan} className="grid grid-cols-12 gap-2">
            <div className="col-span-6 sm:col-span-3">
              <input
                type="date"
                value={mealPlanDate}
                onChange={(e) => onChangeDate(e.target.value)}
                data-testid="mealplan-quick-date-input"
                className="w-full px-2.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div className="col-span-6 sm:col-span-3">
              <select
                aria-label="Velg oppskrift"
                value={mealPlanRecipeId}
                onChange={(e) => onChangeRecipeId(e.target.value)}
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
                onChange={(e) => onChangeCustomTitle(e.target.value)}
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
                onChange={(e) => onChangeServings(e.target.value)}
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

      {entries.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center text-xs text-slate-500 dark:text-slate-400">
          Ingen planlagte måltider ennå. Legg til fra Oppskrifter eller rett ovenfor.
        </div>
      ) : (
        <div className="space-y-2">
          {entries.map((entry) => (
            <div
              key={entry.id}
              data-testid={`mealplan-entry-${entry.id}`}
              onDoubleClick={() => {
                if (canWrite) onEditMealEntry(entry);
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
                      onClick={() => onCookMealEntry(entry)}
                      data-testid={`mealplan-cook-btn-${entry.id}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
                    >
                      <ChefHat className="w-3 h-3" />
                      <span>Lag nå</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onEditMealEntry(entry)}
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
  );
};
