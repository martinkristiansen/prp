import React, { useEffect, useRef, useState } from 'react';
import { X, ShoppingCart, Save } from 'lucide-react';
import {
  Container,
  CreateProcurementItemPayload,
  ProcurementItem,
  ProcurementStatus,
  UpdateProcurementItemPayload,
} from '../types/domain';
import { buildContainerBreadcrumb } from '../utils/hierarchy';

interface ProcurementItemModalProps {
  isOpen: boolean;
  item: ProcurementItem | null;
  initialTitle?: string;
  allContainers: Container[];
  onClose: () => void;
  onCreate: (payload: CreateProcurementItemPayload) => Promise<void>;
  onUpdate: (itemId: string, payload: UpdateProcurementItemPayload) => Promise<void>;
}

const UNIT_SUGGESTIONS = ['pcs', 'stk', 'l', 'dl', 'ml', 'kg', 'g', 'pk'];

const STATUS_OPTIONS: Array<{ value: ProcurementStatus; label: string }> = [
  { value: 'SUGGESTED', label: 'Foreslått (Restock)' },
  { value: 'PLANNED', label: 'Planlagt (På handleliste)' },
  { value: 'IN_CART', label: 'I handlekurv (Krysset av)' },
  { value: 'PURCHASED', label: 'Kjøpt (Venter på mottak)' },
  { value: 'RECEIVED', label: 'Mottatt i lager' },
  { value: 'CANCELLED', label: 'Avvist / Avbrutt' },
];

export const ProcurementItemModal: React.FC<ProcurementItemModalProps> = ({
  isOpen,
  item,
  initialTitle = '',
  allContainers,
  onClose,
  onCreate,
  onUpdate,
}) => {
  const isEditing = Boolean(item);
  const [title, setTitle] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('pcs');
  const [category, setCategory] = useState('');
  const [estimatedPrice, setEstimatedPrice] = useState('');
  const [currency, setCurrency] = useState('NOK');
  const [status, setStatus] = useState<ProcurementStatus>('PLANNED');
  const [preferredContainerId, setPreferredContainerId] = useState('');
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    if (item) {
      setTitle(item.title || '');
      setQuantity(String(item.quantity ?? 1));
      setUnit(item.unit || 'pcs');
      setCategory(item.category || '');
      setEstimatedPrice(
        item.estimated_price !== null && item.estimated_price !== undefined
          ? String(item.estimated_price)
          : ''
      );
      setCurrency(item.currency || 'NOK');
      setStatus(item.status || 'PLANNED');
      setPreferredContainerId(item.preferred_container_id || '');
      setNotes(item.notes || '');
    } else {
      setTitle(initialTitle);
      setQuantity('1');
      setUnit('pcs');
      setCategory('');
      setEstimatedPrice('');
      setCurrency('NOK');
      setStatus('PLANNED');
      setPreferredContainerId('');
      setNotes('');
    }
    const timer = window.setTimeout(() => {
      titleInputRef.current?.focus();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [isOpen, item, initialTitle]);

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

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setError('Varenavn kan ikke være tomt.');
      return;
    }

    const numQty = Number(quantity);
    if (!Number.isFinite(numQty) || numQty < 0) {
      setError('Antall må være 0 eller høyere.');
      return;
    }

    let parsedPrice: number | null = null;
    if (estimatedPrice.trim() !== '') {
      const p = Number(estimatedPrice);
      if (!Number.isFinite(p) || p < 0) {
        setError('Estimert pris må være 0 eller høyere.');
        return;
      }
      parsedPrice = p;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      if (isEditing && item) {
        await onUpdate(item.id, {
          title: trimmedTitle,
          quantity: numQty,
          unit: unit.trim() || 'pcs',
          category: category.trim() || null,
          estimated_price: parsedPrice,
          currency: currency.trim().toUpperCase() || 'NOK',
          status,
          preferred_container_id: preferredContainerId || null,
          notes: notes.trim() || null,
        });
      } else {
        await onCreate({
          title: trimmedTitle,
          quantity: numQty,
          unit: unit.trim() || 'pcs',
          category: category.trim() || null,
          estimated_price: parsedPrice,
          currency: currency.trim().toUpperCase() || 'NOK',
          status,
          preferred_container_id: preferredContainerId || null,
          notes: notes.trim() || null,
        });
      }
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke lagre vare');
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
        aria-labelledby="procurement-item-modal-title"
        data-testid="procurement-item-modal"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden"
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
              <ShoppingCart className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="procurement-item-modal-title"
                className="text-sm font-bold text-slate-900 dark:text-slate-100"
              >
                {isEditing ? 'Rediger vare på handleliste' : 'Ny vare på handleliste'}
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Valgfrie detaljer — kun navn er påkrevd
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

          <div>
            <label
              htmlFor="proc-title"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
            >
              Varenavn *
            </label>
            <input
              ref={titleInputRef}
              id="proc-title"
              data-testid="procurement-modal-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="F.eks. Tine Lettmelk, Skruer 4x40, Color-vaskemiddel"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="col-span-1">
              <label
                htmlFor="proc-qty"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Antall
              </label>
              <input
                id="proc-qty"
                data-testid="procurement-modal-quantity"
                type="number"
                min="0"
                step="any"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="col-span-1">
              <label
                htmlFor="proc-unit"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Enhet
              </label>
              <input
                id="proc-unit"
                data-testid="procurement-modal-unit"
                type="text"
                list="procurement-unit-options"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
              <datalist id="procurement-unit-options">
                {UNIT_SUGGESTIONS.map((u) => (
                  <option key={u} value={u} />
                ))}
              </datalist>
            </div>

            <div className="col-span-2">
              <label
                htmlFor="proc-price"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Estimert pris ({currency})
              </label>
              <input
                id="proc-price"
                data-testid="procurement-modal-price"
                type="number"
                min="0"
                step="0.01"
                value={estimatedPrice}
                onChange={(e) => setEstimatedPrice(e.target.value)}
                placeholder="Valgfri"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="proc-category"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Kategori
              </label>
              <input
                id="proc-category"
                data-testid="procurement-modal-category"
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="F.eks. Dagligvare, Renhold, Verktøy"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label
                htmlFor="proc-status"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Status
              </label>
              <select
                id="proc-status"
                data-testid="procurement-modal-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as ProcurementStatus)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
              >
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="proc-container"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
            >
              Foretrukket plassering ved mottak
            </label>
            <select
              id="proc-container"
              data-testid="procurement-modal-container"
              value={preferredContainerId}
              onChange={(e) => setPreferredContainerId(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500"
            >
              <option value="">Ingen fast plassering (behold som «Kjøpt» etter handel)</option>
              {allContainers.map((c) => (
                <option key={c.id} value={c.id}>
                  {buildContainerBreadcrumb(c.id, allContainers)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="proc-notes"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
            >
              Notat
            </label>
            <textarea
              id="proc-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Valgfritt notat, f.eks. foretrukket merke eller størrelse"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-blue-500 resize-none"
            />
          </div>

          {item?.linked_item_name && (
            <div className="px-3 py-2 rounded-lg bg-blue-50 dark:bg-blue-950/40 border border-blue-200/80 dark:border-blue-800/60 text-xs text-blue-800 dark:text-blue-200">
              Koblet til lagervare: <strong>{item.linked_item_name}</strong> (nå{' '}
              {item.linked_item_quantity ?? 0} {item.linked_item_unit || ''})
            </div>
          )}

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
              data-testid="procurement-modal-submit"
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50 transition-colors shadow-xs"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{isSubmitting ? 'Lagrer...' : isEditing ? 'Lagre endringer' : 'Legg til'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
