import React, { useState, useEffect, useMemo, useRef } from 'react';
import { X, ArrowRightLeft, AlertCircle, Package } from 'lucide-react';
import { Container, Item } from '../types/domain';
import { buildContainerBreadcrumb } from '../utils/hierarchy';
import { evaluateItemPlacementTargets } from '../utils/placement';
import { GuidedPlacementSelector } from './GuidedPlacementSelector';

interface MoveItemModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (targetContainerId: string) => Promise<void>;
  item: Item | null;
  currentContainerName: string;
  allContainers: Container[];
}

export const MoveItemModal: React.FC<MoveItemModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  item,
  currentContainerName,
  allContainers,
}) => {
  const [targetContainerId, setTargetContainerId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submittingRef = useRef(false);

  const placementOptions = useMemo(
    () => (item ? evaluateItemPlacementTargets(item, allContainers) : []),
    [item, allContainers]
  );

  useEffect(() => {
    if (item && isOpen) {
      const firstCompatible = placementOptions.find((o) => o.compatible && o.containerId !== null);
      setTargetContainerId(firstCompatible?.containerId || '');
      setError(null);
      submittingRef.current = false;
    }
  }, [item, isOpen, placementOptions]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isOpen && e.key === 'Escape' && !submittingRef.current) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !item) return null;

  const currentBreadcrumb = buildContainerBreadcrumb(item.container_id, allContainers);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    if (!targetContainerId) {
      setError('Velg en målbeholder for gjenstanden.');
      return;
    }

    if (targetContainerId === item.container_id) {
      setError('Gjenstanden ligger allerede i denne beholderen.');
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit(targetContainerId);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke flytte gjenstand');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="move-item-title"
      data-testid="move-item-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 dark:bg-slate-950/70 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-lg overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h3 id="move-item-title" className="font-semibold text-slate-800 dark:text-slate-100">
              Plasser i beholder
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close dialog"
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div
              role="alert"
              className="p-3 text-xs bg-red-50 dark:bg-red-950/60 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800 rounded-lg flex items-center gap-2"
            >
              <AlertCircle className="w-4 h-4 shrink-0 text-red-600 dark:text-red-400" />
              <span>{error}</span>
            </div>
          )}

          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 text-xs space-y-1.5">
            <div className="flex items-center gap-2">
              <Package className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" />
              <span className="font-semibold text-slate-800 dark:text-slate-100 text-sm">{item.name}</span>
            </div>
            <div className="text-slate-500 dark:text-slate-400">
              Nåværende plassering:{' '}
              <span className="font-medium text-slate-700 dark:text-slate-200">
                {currentBreadcrumb || currentContainerName}
              </span>
            </div>
          </div>

          <GuidedPlacementSelector
            options={placementOptions}
            selectedTargetId={targetContainerId || null}
            hasSelection={Boolean(targetContainerId)}
            onSelect={(id) => setTargetContainerId(id || '')}
            label="Plasser i *"
          />

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-sm text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 font-medium rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting || !targetContainerId || targetContainerId === item.container_id}
              data-testid="confirm-move-item-btn"
              className="flex items-center gap-1.5 px-4 py-2 text-sm bg-indigo-600 hover:bg-indigo-700 text-white font-medium rounded-lg shadow-xs transition-colors disabled:opacity-60"
            >
              <ArrowRightLeft className="w-4 h-4" />
              {isSubmitting ? 'Flytter...' : 'Plasser her'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
