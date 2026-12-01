import React, { useEffect, useRef, useState } from 'react';
import { X, CheckCircle2, PackageCheck, Store } from 'lucide-react';
import {
  CompleteTripPayload,
  Container,
  ProcurementItem,
} from '../types/domain';
import { buildContainerBreadcrumb } from '../utils/hierarchy';

interface CompleteTripModalProps {
  isOpen: boolean;
  cartItems: ProcurementItem[];
  allContainers: Container[];
  onClose: () => void;
  onConfirm: (payload: CompleteTripPayload) => Promise<void>;
}

export const CompleteTripModal: React.FC<CompleteTripModalProps> = ({
  isOpen,
  cartItems,
  allContainers,
  onClose,
  onConfirm,
}) => {
  const [storeName, setStoreName] = useState('');
  const [totalActualPrice, setTotalActualPrice] = useState('');
  const [defaultContainerId, setDefaultContainerId] = useState('');
  const [autoReceive, setAutoReceive] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const storeInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    setStoreName('');
    setTotalActualPrice('');
    setDefaultContainerId('');
    setAutoReceive(true);
    const timer = window.setTimeout(() => {
      storeInputRef.current?.focus();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const estimatedSum = cartItems.reduce((acc, item) => {
    const p = item.estimated_price !== null && item.estimated_price !== undefined
      ? Number(item.estimated_price)
      : 0;
    return acc + (Number.isFinite(p) ? p : 0);
  }, 0);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    let parsedTotal: number | null = null;
    if (totalActualPrice.trim() !== '') {
      const n = Number(totalActualPrice);
      if (!Number.isFinite(n) || n < 0) {
        setError('Totalbeløp må være 0 eller høyere.');
        return;
      }
      parsedTotal = n;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        item_ids: cartItems.map((i) => i.id),
        store_name: storeName.trim() || null,
        total_actual_price: parsedTotal,
        currency: 'NOK',
        auto_receive: autoReceive,
        default_container_id: defaultContainerId || null,
      });
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke fullføre handletur');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[1px] p-4"
      onClick={() => {
        if (!submittingRef.current) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="complete-trip-modal-title"
        data-testid="complete-trip-modal"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
              <PackageCheck className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="complete-trip-modal-title"
                className="text-sm font-bold text-slate-900 dark:text-slate-100"
              >
                Fullfør handletur ({cartItems.length} {cartItems.length === 1 ? 'vare' : 'varer'})
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Bekreft kjøp og motta varer med fast plassering rett i lageret
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Lukk"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div
              role="alert"
              className="px-3 py-2 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300"
            >
              {error}
            </div>
          )}

          {/* Items summary */}
          <div className="max-h-44 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800 bg-slate-50/70 dark:bg-slate-800/40">
            {cartItems.map((item) => {
              const destLabel =
                item.preferred_container_path ||
                (defaultContainerId
                  ? buildContainerBreadcrumb(defaultContainerId, allContainers)
                  : null);
              return (
                <div
                  key={item.id}
                  className="px-3 py-2 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <span className="font-semibold text-slate-800 dark:text-slate-100">
                      {item.title}
                    </span>{' '}
                    <span className="text-slate-500 dark:text-slate-400">
                      ({item.quantity} {item.unit})
                    </span>
                  </div>
                  <span
                    className={`shrink-0 text-[11px] px-2 py-0.5 rounded-full ${
                      autoReceive && (destLabel || item.linked_item_id)
                        ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                        : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                    }`}
                  >
                    {autoReceive && (destLabel || item.linked_item_id)
                      ? `→ ${destLabel || item.linked_item_name}`
                      : 'Beholde som Kjøpt'}
                  </span>
                </div>
              );
            })}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="trip-store"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1 flex items-center gap-1"
              >
                <Store className="w-3.5 h-3.5 text-slate-400" />
                Butikk (valgfritt)
              </label>
              <input
                ref={storeInputRef}
                id="trip-store"
                data-testid="complete-trip-store"
                type="text"
                value={storeName}
                onChange={(e) => setStoreName(e.target.value)}
                placeholder="F.eks. REMA 1000, Oda, Clas Ohlson"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label
                htmlFor="trip-total"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Faktisk totalsum (NOK, valgfritt)
              </label>
              <input
                id="trip-total"
                data-testid="complete-trip-total"
                type="number"
                min="0"
                step="0.01"
                value={totalActualPrice}
                onChange={(e) => setTotalActualPrice(e.target.value)}
                placeholder={estimatedSum > 0 ? `Estimert ~${estimatedSum.toFixed(0)} kr` : 'Valgfri'}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="space-y-2.5">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={autoReceive}
                onChange={(e) => setAutoReceive(e.target.checked)}
                data-testid="complete-trip-auto-receive"
                className="rounded border-slate-300 dark:border-slate-700 text-emerald-600 focus:ring-emerald-500"
              />
              <span>Motta varer automatisk inn i koblet lagervare / foretrukket plassering</span>
            </label>

            {autoReceive && (
              <div>
                <label
                  htmlFor="trip-default-container"
                  className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
                >
                  Standardplassering for varer uten fast plassering (valgfritt)
                </label>
                <select
                  id="trip-default-container"
                  data-testid="complete-trip-default-container"
                  value={defaultContainerId}
                  onChange={(e) => setDefaultContainerId(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
                >
                  <option value="">Ingen — la varer uten plassering stå som «Kjøpt»</option>
                  {allContainers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {buildContainerBreadcrumb(c.id, allContainers)}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-3.5 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              data-testid="complete-trip-confirm"
              className="inline-flex items-center gap-1.5 px-4 py-2.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white disabled:opacity-50 transition-colors shadow-xs"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>{isSubmitting ? 'Fullfører...' : 'Fullfør handletur'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
