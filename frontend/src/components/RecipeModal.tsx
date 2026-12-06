import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, ChefHat, Plus, Save, Trash2, X } from 'lucide-react';
import {
  CreateRecipePayload,
  ItemTemplate,
  PendingImageSelection,
  Recipe,
  RecipeIngredientInput,
  UpdateRecipePayload,
} from '../types/domain';
import { createRecipe, deleteRecipe, updateRecipe } from '../api/recipes';
import { attachPendingImageSelection } from '../api/media';
import { ImagePicker } from './ImagePicker';

interface EditableIngredientRow {
  localId: string;
  name: string;
  ingredient_key: string;
  template_id: string;
  quantity: string;
  unit: string;
  is_optional: boolean;
  substitute_note: string;
}

interface RecipeModalProps {
  isOpen: boolean;
  spaceId: string;
  recipe: Recipe | null;
  initialTitle?: string;
  foodTemplates: ItemTemplate[];
  onClose: () => void;
  onSuccess: () => void | Promise<void>;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
}

function makeEmptyRow(): EditableIngredientRow {
  return {
    localId: Math.random().toString(36).slice(2),
    name: '',
    ingredient_key: '',
    template_id: '',
    quantity: '1',
    unit: 'pcs',
    is_optional: false,
    substitute_note: '',
  };
}

export const RecipeModal: React.FC<RecipeModalProps> = ({
  isOpen,
  spaceId,
  recipe,
  initialTitle = '',
  foodTemplates,
  onClose,
  onSuccess,
  onShowToast,
}) => {
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [category, setCategory] = useState('');
  const [baseServings, setBaseServings] = useState('4');
  const [prepMinutes, setPrepMinutes] = useState('20');
  const [knowledgeStatus, setKnowledgeStatus] = useState<'DRAFT' | 'VERIFIED'>('DRAFT');
  const [stepsText, setStepsText] = useState('');
  const [experienceText, setExperienceText] = useState('');
  const [equipmentText, setEquipmentText] = useState('');
  const [tagsText, setTagsText] = useState('');
  const [ingredients, setIngredients] = useState<EditableIngredientRow[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingSelection, setPendingSelection] = useState<PendingImageSelection | null>(null);

  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (!isOpen) return;
    if (recipe) {
      setTitle(recipe.title || '');
      setSummary(recipe.summary || '');
      setCategory(recipe.category || '');
      setBaseServings(String(recipe.base_servings || 4));
      setPrepMinutes(String(recipe.prep_minutes || 20));
      setKnowledgeStatus(recipe.knowledge_status || 'DRAFT');
      setStepsText((recipe.steps || []).join('\n'));
      setExperienceText((recipe.experience_notes || []).join('\n'));
      setEquipmentText((recipe.equipment_notes || []).join(', '));
      setTagsText((recipe.tags || []).join(', '));
      setIngredients(
        (recipe.ingredients || []).map((ing) => ({
          localId: ing.id || Math.random().toString(36).slice(2),
          name: ing.name,
          ingredient_key: ing.ingredient_key || '',
          template_id: ing.template_id || '',
          quantity: String(ing.quantity),
          unit: ing.unit || 'pcs',
          is_optional: Boolean(ing.is_optional),
          substitute_note: ing.substitute_note || '',
        }))
      );
    } else {
      setTitle(initialTitle);
      setSummary('');
      setCategory('Hverdagsmiddag');
      setBaseServings('4');
      setPrepMinutes('20');
      setKnowledgeStatus('DRAFT');
      setStepsText('');
      setExperienceText('');
      setEquipmentText('');
      setTagsText('');
      setIngredients([makeEmptyRow()]);
    }
    setError(null);
    setIsSubmitting(false);
    submittingRef.current = false;
    requestAnimationFrame(() => titleInputRef.current?.focus());
  }, [isOpen, recipe, initialTitle]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleTemplatePick = (localId: string, templateId: string) => {
    const tpl = foodTemplates.find((t) => t.id === templateId);
    setIngredients((prev) =>
      prev.map((row) => {
        if (row.localId !== localId) return row;
        if (!tpl) {
          return { ...row, template_id: '' };
        }
        const metaKey =
          tpl.default_metadata && typeof tpl.default_metadata.ingredient_key === 'string'
            ? tpl.default_metadata.ingredient_key
            : tpl.name.toLowerCase();
        return {
          ...row,
          template_id: tpl.id,
          name: tpl.name,
          ingredient_key: metaKey,
          unit: tpl.default_unit || row.unit,
          quantity: String(tpl.default_quantity || row.quantity || '1'),
        };
      })
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    const cleanedTitle = title.trim();
    if (!cleanedTitle) {
      setError('Oppskriften må ha en tittel.');
      return;
    }

    const parsedIngredients: RecipeIngredientInput[] = [];
    for (let idx = 0; idx < ingredients.length; idx++) {
      const row = ingredients[idx];
      const ingName = row.name.trim();
      if (!ingName) continue;
      const qtyNum = Number(row.quantity);
      if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
        setError(`Ugyldig mengde for ingrediensen "${ingName}".`);
        return;
      }
      parsedIngredients.push({
        name: ingName,
        ingredient_key: row.ingredient_key.trim() || ingName.toLowerCase(),
        template_id: row.template_id || null,
        quantity: qtyNum,
        unit: row.unit.trim() || 'pcs',
        is_optional: row.is_optional,
        substitute_note: row.substitute_note.trim() || null,
        sort_order: idx,
      });
    }

    const steps = stepsText
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    const experience_notes = experienceText
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    const equipment_notes = equipmentText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    const tags = tagsText
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      if (recipe) {
        const payload: UpdateRecipePayload = {
          title: cleanedTitle,
          summary: summary.trim() || null,
          category: category.trim() || null,
          base_servings: Math.max(1, Math.min(50, Number(baseServings) || 4)),
          prep_minutes: Math.max(1, Number(prepMinutes) || 20),
          knowledge_status: knowledgeStatus,
          steps,
          experience_notes,
          equipment_notes,
          tags,
          ingredients: parsedIngredients,
        };
        await updateRecipe(spaceId, recipe.id, payload);
        onShowToast?.(`Oppdaterte "${cleanedTitle}".`, 'success');
      } else {
        const payload: CreateRecipePayload = {
          title: cleanedTitle,
          summary: summary.trim() || null,
          category: category.trim() || null,
          base_servings: Math.max(1, Math.min(50, Number(baseServings) || 4)),
          prep_minutes: Math.max(1, Number(prepMinutes) || 20),
          knowledge_status: knowledgeStatus,
          steps,
          experience_notes,
          equipment_notes,
          tags,
          ingredients: parsedIngredients,
        };
        const created = await createRecipe(spaceId, payload);
        if (pendingSelection) {
          await attachPendingImageSelection(spaceId, { recipeId: created.id }, pendingSelection);
          setPendingSelection(null);
        }
        onShowToast?.(`Opprettet oppskriften "${cleanedTitle}".`, 'success');
      }
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke lagre oppskrift');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!recipe || submittingRef.current) return;
    submittingRef.current = true;
    setIsSubmitting(true);
    try {
      await deleteRecipe(spaceId, recipe.id);
      onShowToast?.(`Slettet "${recipe.title}".`, 'success');
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke slette oppskrift');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="recipe-modal-title"
      data-testid="recipe-modal"
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-0 sm:p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col border border-slate-200 dark:border-slate-800 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2">
            <ChefHat className="w-4 h-4 text-lime-600 dark:text-lime-400" />
            <h3 id="recipe-modal-title" className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {recipe ? `Rediger oppskrift: ${recipe.title}` : 'Ny oppskrift'}
            </h3>
          </div>
          <button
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

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Tittel *
              </label>
              <input
                ref={titleInputRef}
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                data-testid="recipe-modal-title-input"
                placeholder="F.eks. Pannekaker"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>

            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Kategori
              </label>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="F.eks. Hverdagsmiddag, Pasta, Rask"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Porsjoner
                </label>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={baseServings}
                  onChange={(e) => setBaseServings(e.target.value)}
                  data-testid="recipe-modal-servings-input"
                  className="w-full px-2.5 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Tid (min)
                </label>
                <input
                  type="number"
                  min={1}
                  value={prepMinutes}
                  onChange={(e) => setPrepMinutes(e.target.value)}
                  data-testid="recipe-modal-prep-input"
                  className="w-full px-2.5 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  KCS-status
                </label>
                <select
                  value={knowledgeStatus}
                  onChange={(e) => setKnowledgeStatus(e.target.value as 'DRAFT' | 'VERIFIED')}
                  className="w-full px-2 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                >
                  <option value="DRAFT">Utkast</option>
                  <option value="VERIFIED">Verifisert</option>
                </select>
              </div>
            </div>

            <div className="sm:col-span-2">
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Kort beskrivelse
              </label>
              <input
                type="text"
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Valgfri kort beskrivelse..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
          </div>

          {/* Ingredients section */}
          <div className="space-y-2 border-t border-slate-100 dark:border-slate-800 pt-3">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-800 dark:text-slate-200">
                Ingredienser (for {baseServings || 4} porsjoner)
              </span>
              <button
                type="button"
                onClick={() => setIngredients((prev) => [...prev, makeEmptyRow()])}
                data-testid="recipe-modal-add-ingredient-btn"
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-lime-50 dark:bg-lime-950/50 text-lime-700 dark:text-lime-300 border border-lime-200 dark:border-lime-800 font-semibold"
              >
                <Plus className="w-3.5 h-3.5" />
                Legg til ingrediens
              </button>
            </div>

            <div className="space-y-2">
              {ingredients.map((row, idx) => (
                <div
                  key={row.localId}
                  className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/40 space-y-2"
                >
                  <div className="grid grid-cols-12 gap-2 items-center">
                    <div className="col-span-12 sm:col-span-4">
                      <select
                        aria-label={`Mal for ingrediens ${idx + 1}`}
                        value={row.template_id}
                        onChange={(e) => handleTemplatePick(row.localId, e.target.value)}
                        className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                      >
                        <option value="">Koble mot matmal (valgfri)...</option>
                        {foodTemplates.map((tpl) => (
                          <option key={tpl.id} value={tpl.id}>
                            {tpl.name} ({tpl.default_unit})
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="col-span-6 sm:col-span-4">
                      <input
                        type="text"
                        value={row.name}
                        onChange={(e) =>
                          setIngredients((prev) =>
                            prev.map((r) =>
                              r.localId === row.localId ? { ...r, name: e.target.value } : r
                            )
                          )
                        }
                        placeholder="Ingrediensnavn"
                        className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                      />
                    </div>
                    <div className="col-span-3 sm:col-span-2">
                      <input
                        type="number"
                        step="any"
                        min="0.01"
                        value={row.quantity}
                        onChange={(e) =>
                          setIngredients((prev) =>
                            prev.map((r) =>
                              r.localId === row.localId ? { ...r, quantity: e.target.value } : r
                            )
                          )
                        }
                        className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                      />
                    </div>
                    <div className="col-span-2 sm:col-span-1">
                      <input
                        type="text"
                        value={row.unit}
                        onChange={(e) =>
                          setIngredients((prev) =>
                            prev.map((r) =>
                              r.localId === row.localId ? { ...r, unit: e.target.value } : r
                            )
                          )
                        }
                        placeholder="dl"
                        className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                      />
                    </div>
                    <div className="col-span-1 flex justify-end">
                      <button
                        type="button"
                        onClick={() =>
                          setIngredients((prev) => prev.filter((r) => r.localId !== row.localId))
                        }
                        aria-label="Fjern ingrediens"
                        className="p-1 rounded text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-400">
                      <input
                        type="checkbox"
                        checked={row.is_optional}
                        onChange={(e) =>
                          setIngredients((prev) =>
                            prev.map((r) =>
                              r.localId === row.localId
                                ? { ...r, is_optional: e.target.checked }
                                : r
                            )
                          )
                        }
                      />
                      Valgfri ingrediens
                    </label>
                    <input
                      type="text"
                      value={row.substitute_note}
                      onChange={(e) =>
                        setIngredients((prev) =>
                          prev.map((r) =>
                            r.localId === row.localId
                              ? { ...r, substitute_note: e.target.value }
                              : r
                          )
                        )
                      }
                      placeholder="Alternativ / kommentar (f.eks. kan bruke havremelk)"
                      className="flex-1 min-w-[180px] px-2 py-1 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-[11px] text-slate-700 dark:text-slate-300"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 border-t border-slate-100 dark:border-slate-800 pt-3">
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Fremgangsmåte (ett steg per linje)
              </label>
              <textarea
                rows={4}
                value={stepsText}
                onChange={(e) => setStepsText(e.target.value)}
                placeholder={'1. Visp sammen egg og melk\n2. Stek gylne i panne'}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Erfaringer & KCS-tips (ett per linje)
              </label>
              <textarea
                rows={4}
                value={experienceText}
                onChange={(e) => setExperienceText(e.target.value)}
                placeholder="F.eks. La røren hvile 15 min for best resultat"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Utstyr (komma-separert)
              </label>
              <input
                type="text"
                value={equipmentText}
                onChange={(e) => setEquipmentText(e.target.value)}
                placeholder="Stekepanne, visp"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Tags (komma-separert)
              </label>
              <input
                type="text"
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="rask, middag"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
          </div>

          <ImagePicker
            spaceId={spaceId}
            recipeId={recipe?.id}
            entityTitle={title}
            pendingSelection={recipe ? undefined : pendingSelection}
            onPendingSelectionChange={recipe ? undefined : setPendingSelection}
            onMediaChanged={onSuccess}
            onShowToast={onShowToast}
          />

          <div className="flex items-center justify-between pt-3 border-t border-slate-100 dark:border-slate-800">
            <div>
              {recipe && (
                <button
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => void handleDelete()}
                  data-testid="recipe-modal-delete-btn"
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/50 font-medium"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Slett
                </button>
              )}
            </div>
            <div className="flex items-center gap-2">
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
                data-testid="recipe-modal-save-btn"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-lime-600 hover:bg-lime-700 text-white font-semibold disabled:opacity-60"
              >
                <Save className="w-3.5 h-3.5" />
                {isSubmitting ? 'Lagrer...' : 'Lagre oppskrift'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
