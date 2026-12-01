import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, Calendar, Save, Trash2, X } from 'lucide-react';
import { MealPlanEntry, MealPlanStatus, MealSlot, Recipe } from '../types/domain';
import { deleteMealPlanEntry, updateMealPlanEntry } from '../api/recipes';

interface MealPlanEntryModalProps {
  isOpen: boolean;
  spaceId: string;
  entry: MealPlanEntry | null;
  recipes: Recipe[];
  onClose: () => void;
  onSuccess: () => void | Promise<void>;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
}

export const MealPlanEntryModal: React.FC<MealPlanEntryModalProps> = ({
  isOpen,
  spaceId,
  entry,
  recipes,
  onClose,
  onSuccess,
  onShowToast,
}) => {
  const [plannedDate, setPlannedDate] = useState('');
  const [mealSlot, setMealSlot] = useState<MealSlot>('DINNER');
  const [recipeId, setRecipeId] = useState('');
  const [customTitle, setCustomTitle] = useState('');
  const [servings, setServings] = useState('4');
  const [status, setStatus] = useState<MealPlanStatus>('PLANNED');
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const dateInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (!isOpen || !entry) return;
    setPlannedDate(entry.planned_date || '');
    setMealSlot(entry.meal_slot || 'DINNER');
    setRecipeId(entry.recipe_id || '');
    setCustomTitle(entry.custom_title || '');
    setServings(String(entry.servings || 4));
    setStatus(entry.status || 'PLANNED');
    setNotes(entry.notes || '');
    setError(null);
    setIsSubmitting(false);
    submittingRef.current = false;
    requestAnimationFrame(() => dateInputRef.current?.focus());
  }, [isOpen, entry]);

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

  if (!isOpen || !entry) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;
    if (!recipeId && !customTitle.trim()) {
      setError('Velg enten en oppskrift eller skriv inn en måltidstittel.');
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);
    try {
      await updateMealPlanEntry(spaceId, entry.id, {
        planned_date: plannedDate,
        meal_slot: mealSlot,
        recipe_id: recipeId || null,
        custom_title: recipeId ? null : customTitle.trim(),
        servings: Math.max(1, Math.min(50, Number(servings) || 4)),
        status,
        notes: notes.trim() || null,
      });
      onShowToast?.('Oppdaterte planlagt måltid.', 'success');
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke oppdatere måltid');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setIsSubmitting(true);
    try {
      await deleteMealPlanEntry(spaceId, entry.id);
      onShowToast?.('Fjernet planlagt måltid.', 'success');
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke slette måltid');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="mealplan-entry-modal-title"
      data-testid="mealplan-entry-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-md border border-slate-200 dark:border-slate-800 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-lime-600 dark:text-lime-400" />
            <h3 id="mealplan-entry-modal-title" className="text-sm font-bold text-slate-900 dark:text-slate-100">
              Rediger planlagt måltid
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

        <form onSubmit={handleSave} className="p-5 space-y-3 text-xs">
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Dato</label>
              <input
                ref={dateInputRef}
                type="date"
                value={plannedDate}
                onChange={(e) => setPlannedDate(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Måltid</label>
              <select
                value={mealSlot}
                onChange={(e) => setMealSlot(e.target.value as MealSlot)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              >
                <option value="DINNER">Middag</option>
                <option value="LUNCH">Lunsj</option>
                <option value="BREAKFAST">Frokost</option>
                <option value="OTHER">Annet</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Oppskrift</label>
            <select
              value={recipeId}
              onChange={(e) => setRecipeId(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            >
              <option value="">Egendefinert tekst (ingen oppskrift)...</option>
              {recipes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          </div>

          {!recipeId && (
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Tittel</label>
              <input
                type="text"
                value={customTitle}
                onChange={(e) => setCustomTitle(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Porsjoner</label>
              <input
                type="number"
                min={1}
                max={50}
                value={servings}
                onChange={(e) => setServings(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as MealPlanStatus)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              >
                <option value="PLANNED">Planlagt</option>
                <option value="COOKED">Laget</option>
                <option value="SKIPPED">Hoppet over</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block font-semibold text-slate-700 dark:text-slate-300 mb-1">Notat</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Valgfritt notat..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            />
          </div>

          <div className="flex items-center justify-between pt-3 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => void handleDelete()}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Slett
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="px-3 py-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Avbryt
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                data-testid="mealplan-entry-save-btn"
                className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg bg-lime-600 hover:bg-lime-700 text-white font-semibold"
              >
                <Save className="w-3.5 h-3.5" />
                Lagre
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
