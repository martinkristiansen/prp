import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, ChefHat, Utensils, X } from 'lucide-react';
import { Container, Recipe, RecipeCookOverride } from '../types/domain';
import { cookRecipe } from '../api/recipes';

interface CookRecipeModalProps {
  isOpen: boolean;
  spaceId: string;
  recipe: Recipe | null;
  initialServings?: number;
  mealPlanEntryId?: string | null;
  containers: Container[];
  onClose: () => void;
  onSuccess: () => void | Promise<void>;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
}

interface CookIngredientLine {
  ingredient_id: string;
  name: string;
  unit: string;
  quantity: string;
  skip: boolean;
  has_stock: boolean;
  is_optional: boolean;
}

export const CookRecipeModal: React.FC<CookRecipeModalProps> = ({
  isOpen,
  spaceId,
  recipe,
  initialServings,
  mealPlanEntryId = null,
  containers,
  onClose,
  onSuccess,
  onShowToast,
}) => {
  const [servings, setServings] = useState<number>(4);
  const [checkedSteps, setCheckedSteps] = useState<Record<number, boolean>>({});
  const [lines, setLines] = useState<CookIngredientLine[]>([]);
  const [createLeftover, setCreateLeftover] = useState(false);
  const [leftoverName, setLeftoverName] = useState('');
  const [leftoverQty, setLeftoverQty] = useState('2');
  const [leftoverUnit, setLeftoverUnit] = useState('porsjon');
  const [leftoverContainerId, setLeftoverContainerId] = useState('');
  const [leftoverExpiryDays, setLeftoverExpiryDays] = useState('3');
  const [experienceNote, setExperienceNote] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submittingRef = useRef(false);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!isOpen || !recipe) return;
    const targetS = initialServings || recipe.target_servings || recipe.base_servings || 4;
    const baseS = Math.max(1, recipe.base_servings || 4);
    const scale = targetS / baseS;
    setServings(targetS);
    setCheckedSteps({});
    setLines(
      (recipe.ingredients || []).map((ing) => {
        const scaled = (Number(ing.quantity) * scale).toFixed(2).replace(/\.00$/, '');
        return {
          ingredient_id: ing.id,
          name: ing.name,
          unit: ing.unit,
          quantity: scaled,
          skip: Boolean(ing.is_optional),
          has_stock: ing.stock_status !== 'MISSING',
          is_optional: Boolean(ing.is_optional),
        };
      })
    );
    setCreateLeftover(false);
    setLeftoverName(`Rester: ${recipe.title}`);
    setLeftoverQty('2');
    setLeftoverUnit('porsjon');
    const fridge = containers.find((c) => /kjøleskap|fridge/i.test(c.name));
    setLeftoverContainerId(fridge?.id || containers[0]?.id || '');
    setLeftoverExpiryDays('3');
    setExperienceNote('');
    setError(null);
    setIsSubmitting(false);
    submittingRef.current = false;
    requestAnimationFrame(() => closeBtnRef.current?.focus());
  }, [isOpen, recipe, initialServings, containers]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  if (!isOpen || !recipe) return null;

  const handleServingsChange = (nextServings: number) => {
    const safe = Math.max(1, Math.min(50, nextServings));
    const baseS = Math.max(1, recipe.base_servings || 4);
    const scale = safe / baseS;
    setServings(safe);
    setLines((prev) =>
      prev.map((line) => {
        const orig = recipe.ingredients.find((i) => i.id === line.ingredient_id);
        if (!orig) return line;
        const scaled = (Number(orig.quantity) * scale).toFixed(2).replace(/\.00$/, '');
        return { ...line, quantity: scaled };
      })
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    const overrides: RecipeCookOverride[] = lines.map((line) => ({
      ingredient_id: line.ingredient_id,
      quantity: Math.max(0, Number(line.quantity) || 0),
      unit: line.unit,
      skip: line.skip,
    }));

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      const res = await cookRecipe(spaceId, recipe.id, {
        servings,
        overrides,
        meal_plan_entry_id: mealPlanEntryId || undefined,
        new_experience_note: experienceNote.trim() || undefined,
        create_leftover: createLeftover,
        leftover_name: createLeftover ? leftoverName.trim() || undefined : undefined,
        leftover_quantity: createLeftover ? Math.max(0.1, Number(leftoverQty) || 1) : undefined,
        leftover_unit: createLeftover ? leftoverUnit.trim() || 'porsjon' : undefined,
        leftover_container_id: createLeftover && leftoverContainerId ? leftoverContainerId : undefined,
        leftover_expiry_days: createLeftover ? Math.max(1, Number(leftoverExpiryDays) || 3) : undefined,
      });
      const lotMsg =
        res.lot_changes.length > 0
          ? `trakk fra ${res.lot_changes.length} matbeholdning(er)`
          : 'registrert';
      const leftoverMsg = res.leftover_item ? ` · Lagret "${res.leftover_item.name}"` : '';
      onShowToast?.(`Laget "${recipe.title}" (${lotMsg})${leftoverMsg}.`, 'success');
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke registrere matlaging');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="cook-recipe-modal-title"
      data-testid="cook-recipe-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-xl max-h-[90vh] flex flex-col border border-slate-200 dark:border-slate-800 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2">
            <ChefHat className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
            <h3 id="cook-recipe-modal-title" className="text-sm font-bold text-slate-900 dark:text-slate-100">
              Lag mat nå: {recipe.title}
            </h3>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Lukk"
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto text-xs">
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex items-center justify-between bg-slate-50 dark:bg-slate-800/60 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700">
            <span className="font-semibold text-slate-700 dark:text-slate-200">Antall porsjoner</span>
            <input
              type="number"
              min={1}
              max={50}
              value={servings}
              onChange={(e) => handleServingsChange(Number(e.target.value) || 1)}
              className="w-20 px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 font-semibold text-center"
            />
          </div>

          {recipe.steps.length > 0 && (
            <div className="space-y-1.5">
              <div className="font-bold text-slate-700 dark:text-slate-300">Fremgangsmåte</div>
              <div className="space-y-1">
                {recipe.steps.map((step, idx) => (
                  <label
                    key={idx}
                    className={`flex items-start gap-2 p-2 rounded-lg border cursor-pointer ${
                      checkedSteps[idx]
                        ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800 line-through text-slate-400'
                        : 'bg-white dark:bg-slate-800/40 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={Boolean(checkedSteps[idx])}
                      onChange={(e) =>
                        setCheckedSteps((prev) => ({ ...prev, [idx]: e.target.checked }))
                      }
                      className="mt-0.5"
                    />
                    <span>
                      {idx + 1}. {step}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {lines.length > 0 && (
            <div className="space-y-1.5">
              <div className="font-bold text-slate-700 dark:text-slate-300">
                FEFO-trekk fra matbeholdning
              </div>
              <div className="space-y-1.5">
                {lines.map((line) => (
                  <div
                    key={line.ingredient_id}
                    className="flex items-center justify-between gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800/40"
                  >
                    <label className="flex items-center gap-2 min-w-0 flex-1 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={!line.skip}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l) =>
                              l.ingredient_id === line.ingredient_id
                                ? { ...l, skip: !e.target.checked }
                                : l
                            )
                          )
                        }
                      />
                      <span className="font-medium text-slate-800 dark:text-slate-200 truncate">
                        {line.name}
                        {line.is_optional && ' (valgfri)'}
                      </span>
                      {!line.has_stock && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500">
                          Ikke på lager
                        </span>
                      )}
                    </label>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <input
                        type="number"
                        step="any"
                        min="0"
                        disabled={line.skip}
                        value={line.quantity}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((l) =>
                              l.ingredient_id === line.ingredient_id
                                ? { ...l, quantity: e.target.value }
                                : l
                            )
                          )
                        }
                        className="w-20 px-2 py-1 rounded border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 disabled:opacity-50"
                      />
                      <span className="w-10 text-slate-500 dark:text-slate-400">{line.unit}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Optional Leftovers Registration */}
          <div className="p-3 rounded-xl border border-lime-200 dark:border-lime-900/70 bg-lime-50/50 dark:bg-lime-950/20 space-y-2.5">
            <label className="flex items-center gap-2 font-semibold text-slate-800 dark:text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={createLeftover}
                onChange={(e) => setCreateLeftover(e.target.checked)}
                data-testid="cook-create-leftover-checkbox"
              />
              <Utensils className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />
              <span>Lagre rester i kjøleskap/fryser som egen matlot</span>
            </label>

            {createLeftover && (
              <div className="grid grid-cols-12 gap-2 pt-1">
                <div className="col-span-12 sm:col-span-6">
                  <label className="block text-[11px] text-slate-500 mb-0.5">Navn på rester</label>
                  <input
                    type="text"
                    value={leftoverName}
                    onChange={(e) => setLeftoverName(e.target.value)}
                    data-testid="cook-leftover-name-input"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div className="col-span-4 sm:col-span-3">
                  <label className="block text-[11px] text-slate-500 mb-0.5">Mengde</label>
                  <input
                    type="number"
                    step="any"
                    min="0.01"
                    value={leftoverQty}
                    onChange={(e) => setLeftoverQty(e.target.value)}
                    className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div className="col-span-8 sm:col-span-3">
                  <label className="block text-[11px] text-slate-500 mb-0.5">Enhet</label>
                  <input
                    type="text"
                    value={leftoverUnit}
                    onChange={(e) => setLeftoverUnit(e.target.value)}
                    className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div className="col-span-8">
                  <label className="block text-[11px] text-slate-500 mb-0.5">Plassering</label>
                  <select
                    value={leftoverContainerId}
                    onChange={(e) => setLeftoverContainerId(e.target.value)}
                    className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  >
                    {containers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="col-span-4">
                  <label className="block text-[11px] text-slate-500 mb-0.5">Holdbar (dager)</label>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    value={leftoverExpiryDays}
                    onChange={(e) => setLeftoverExpiryDays(e.target.value)}
                    className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
              </div>
            )}
          </div>

          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
              Nytt erfaringstips til oppskriften (valgfri KCS-oppdatering)
            </label>
            <input
              type="text"
              value={experienceNote}
              onChange={(e) => setExperienceNote(e.target.value)}
              data-testid="cook-experience-note-input"
              placeholder="F.eks. Brukte litt mindre salt neste gang"
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            />
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-3.5 py-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 font-medium"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              data-testid="confirm-cook-recipe-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-60"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {isSubmitting ? 'Fullfører...' : 'Fullfør matlaging'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
