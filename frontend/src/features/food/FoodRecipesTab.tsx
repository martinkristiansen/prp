import React from 'react';
import {
  Calendar,
  ChefHat,
  Clock,
  Edit3,
  ListChecks,
  Minus,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type { Recipe } from '../../types/domain';
import { COMMON_ALLERGEN_FILTERS } from './foodBadges';

interface FoodRecipesTabProps {
  recipes: Recipe[];
  canWrite: boolean;
  quickRecipeTitle: string;
  isQuickRecipeSubmitting: boolean;
  isSeedingRecipes: boolean;
  recipeSearch: string;
  recipeMaxPrep: string;
  excludedAllergens: string[];
  recipeServingsById: Record<string, number>;
  busyRecipeId: string | null;
  onChangeQuickRecipeTitle: (val: string) => void;
  onQuickCreateRecipe: (e: React.FormEvent) => void;
  onOpenCreateModal: () => void;
  onSeedRecipes: () => void;
  onChangeRecipeSearch: (val: string) => void;
  onChangeRecipeMaxPrep: (val: string) => void;
  onToggleAllergenFilter: (alg: string) => void;
  onEditRecipe: (recipe: Recipe) => void;
  onOpenLightbox: (src: string, alt: string) => void;
  onServingsStep: (recipe: Recipe, delta: number) => void;
  onCookRecipe: (recipe: Recipe) => void;
  onShopMissingRecipe: (recipe: Recipe) => void;
  onQuickPlanRecipe: (recipe: Recipe) => void;
  onCreateTaskFromRecipe: (recipe: Recipe) => void;
}

export const FoodRecipesTab: React.FC<FoodRecipesTabProps> = ({
  recipes,
  canWrite,
  quickRecipeTitle,
  isQuickRecipeSubmitting,
  isSeedingRecipes,
  recipeSearch,
  recipeMaxPrep,
  excludedAllergens,
  recipeServingsById,
  busyRecipeId,
  onChangeQuickRecipeTitle,
  onQuickCreateRecipe,
  onOpenCreateModal,
  onSeedRecipes,
  onChangeRecipeSearch,
  onChangeRecipeMaxPrep,
  onToggleAllergenFilter,
  onEditRecipe,
  onOpenLightbox,
  onServingsStep,
  onCookRecipe,
  onShopMissingRecipe,
  onQuickPlanRecipe,
  onCreateTaskFromRecipe,
}) => {
  const { t } = useI18n();

  return (
    <div data-testid="food-recipes-panel" className="space-y-4">
      {canWrite && (
        <div className="p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-2.5">
          <form onSubmit={onQuickCreateRecipe} className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <ChefHat className="w-4 h-4 text-lime-600 dark:text-lime-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={quickRecipeTitle}
                onChange={(e) => onChangeQuickRecipeTitle(e.target.value)}
                data-testid="recipe-quick-capture-input"
                placeholder="Hurtigoppskrift: Skriv rett (f.eks. Tomatsuppe) og trykk Enter..."
                className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-lime-500/30 focus:border-lime-500"
              />
            </div>
            <button
              type="button"
              onClick={onOpenCreateModal}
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
              onClick={onSeedRecipes}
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
              onChange={(e) => onChangeRecipeSearch(e.target.value)}
              data-testid="recipe-search-input"
              placeholder="Søk i oppskrifter eller ingredienser..."
              className="w-full pl-8 pr-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            />
          </div>
          <select
            aria-label="Maks tilberedningstid"
            value={recipeMaxPrep}
            onChange={(e) => onChangeRecipeMaxPrep(e.target.value)}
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
                onClick={() => onToggleAllergenFilter(alg)}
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
                  if (canWrite) onEditRecipe(recipe);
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
                          onOpenLightbox(recipe.image_url || recipe.thumbnail_url!, recipe.title);
                        }}
                        onDoubleClick={(e) => e.stopPropagation()}
                        title={
                          recipe.primary_media_origin === 'REPRESENTATIVE'
                            ? `${t.media.representativeBadge} · ${t.media.lightboxTitle}`
                            : t.media.lightboxTitle
                        }
                        className="relative shrink-0 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-lime-500 transition-all"
                      >
                        <img
                          src={recipe.thumbnail_url}
                          alt={recipe.title}
                          data-testid={`recipe-thumbnail-${recipe.id}`}
                          className="w-12 h-12 object-cover"
                        />
                        {recipe.primary_media_origin === 'REPRESENTATIVE' && (
                          <span className="absolute bottom-0 right-0 px-1 bg-amber-500/90 text-white text-[8px] font-bold leading-tight rounded-tl">
                            {t.media.representativeShortBadge}
                          </span>
                        )}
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

                  <div
                    className="flex items-center gap-1.5 shrink-0"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <div className="inline-flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs">
                      <button
                        type="button"
                        onClick={() => onServingsStep(recipe, -1)}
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
                        onClick={() => onServingsStep(recipe, 1)}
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
                        onClick={() => onEditRecipe(recipe)}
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

                {canWrite && (
                  <div
                    className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100 dark:border-slate-800"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onCookRecipe(recipe)}
                      data-testid={`recipe-cook-btn-${recipe.id}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white disabled:opacity-50"
                    >
                      <ChefHat className="w-3.5 h-3.5" />
                      <span>Lag mat nå</span>
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onShopMissingRecipe(recipe)}
                      data-testid={`recipe-shop-missing-btn-${recipe.id}`}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-emerald-50 dark:hover:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300"
                    >
                      <ShoppingCart className="w-3.5 h-3.5" />
                      <span>+ Handleliste (manglende)</span>
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onQuickPlanRecipe(recipe)}
                      data-testid={`recipe-plan-btn-${recipe.id}`}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                    >
                      <Calendar className="w-3.5 h-3.5 text-lime-600" />
                      <span>+ Måltidsplan</span>
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => onCreateTaskFromRecipe(recipe)}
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
  );
};
