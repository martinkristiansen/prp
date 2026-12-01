import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, Trash2, X } from 'lucide-react';
import { FoodLot, WasteReason } from '../types/domain';
import { registerFoodWaste } from '../api/food';

interface FoodWasteModalProps {
  isOpen: boolean;
  lot: FoodLot | null;
  spaceId: string;
  onClose: () => void;
  onSuccess: () => void | Promise<void>;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
}

const WASTE_REASONS: Array<{ value: WasteReason; label: string }> = [
  { value: 'EXPIRED', label: 'Utgått på dato / for gammel' },
  { value: 'SPOILED', label: 'Dårlig lukt / mugg / skjemt' },
  { value: 'LEFTOVERS', label: 'Rester som ikke ble spist opp' },
  { value: 'OTHER', label: 'Annet' },
];

export const FoodWasteModal: React.FC<FoodWasteModalProps> = ({
  isOpen,
  lot,
  spaceId,
  onClose,
  onSuccess,
  onShowToast,
}) => {
  const [reason, setReason] = useState<WasteReason>('EXPIRED');
  const [wasteAll, setWasteAll] = useState<boolean>(true);
  const [quantity, setQuantity] = useState<string>('');
  const [notes, setNotes] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const reasonSelectRef = useRef<HTMLSelectElement | null>(null);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (isOpen && lot) {
      setReason('EXPIRED');
      setWasteAll(true);
      setQuantity(String(lot.quantity));
      setNotes('');
      setError(null);
      setIsSubmitting(false);
      submittingRef.current = false;
      requestAnimationFrame(() => reasonSelectRef.current?.focus());
    }
  }, [isOpen, lot]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isOpen, onClose]);

  if (!isOpen || !lot) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    const numQty = Number(quantity);
    if (!wasteAll && (!Number.isFinite(numQty) || numQty <= 0)) {
      setError('Oppgi en gyldig mengde større enn 0.');
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      const res = await registerFoodWaste(spaceId, lot.id, {
        waste_all: wasteAll,
        quantity: wasteAll ? undefined : numQty,
        reason,
        notes: notes.trim() || undefined,
      });
      onShowToast?.(
        `Registrerte matsvinn for "${lot.name}" (${res.wasted_quantity} ${res.unit}).`,
        'success'
      );
      await onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke registrere matsvinn');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="food-waste-modal-title"
      data-testid="food-waste-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-md border border-slate-200 dark:border-slate-800 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Trash2 className="w-4 h-4 text-rose-600 dark:text-rose-400" />
            <h3
              id="food-waste-modal-title"
              className="text-sm font-bold text-slate-900 dark:text-slate-100"
            >
              Registrer matsvinn: {lot.name}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Lukk dialog"
            className="p-1 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div
              role="alert"
              className="p-2.5 text-xs rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 flex items-center gap-2"
            >
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label
              htmlFor="waste-reason-select"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Årsak til svinn
            </label>
            <select
              id="waste-reason-select"
              ref={reasonSelectRef}
              value={reason}
              onChange={(e) => setReason(e.target.value as WasteReason)}
              data-testid="food-waste-reason-select"
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            >
              {WASTE_REASONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-200">
              <input
                type="checkbox"
                checked={wasteAll}
                onChange={(e) => setWasteAll(e.target.checked)}
                data-testid="food-waste-all-checkbox"
                className="rounded border-slate-300 text-rose-600"
              />
              <span>Kast hele gjenværende lot ({lot.quantity} {lot.unit})</span>
            </label>

            {!wasteAll && (
              <div>
                <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                  Mengde kastet ({lot.unit})
                </label>
                <input
                  type="number"
                  step="any"
                  min="0.01"
                  max={Number(lot.quantity)}
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                />
              </div>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
              Notat (valgfri)
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="F.eks. glemt bakerst i kjøleskapet"
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-3.5 py-2 text-xs font-medium rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              data-testid="food-waste-submit-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-rose-600 hover:bg-rose-700 disabled:opacity-50 text-white"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>{isSubmitting ? 'Registrerer...' : 'Registrer svinn'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
