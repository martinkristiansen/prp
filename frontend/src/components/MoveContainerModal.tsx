import React, { useState, useEffect, useMemo, useRef } from 'react';
import { X, FolderInput, AlertCircle } from 'lucide-react';
import { Container, UpdateContainerPayload } from '../types/domain';
import { buildContainerBreadcrumb, getDescendantIds } from '../utils/hierarchy';
import { evaluateContainerPlacementTargets } from '../utils/placement';
import { GuidedPlacementSelector } from './GuidedPlacementSelector';

interface MoveContainerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: UpdateContainerPayload) => Promise<void>;
  container: Container | null;
  allContainers: Container[];
}

export const MoveContainerModal: React.FC<MoveContainerModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  container,
  allContainers,
}) => {
  const [selectedParentId, setSelectedParentId] = useState<string | null>(null);
  const [hasSelection, setHasSelection] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submittingRef = useRef(false);

  const placementOptions = useMemo(
    () => (container ? evaluateContainerPlacementTargets(container, allContainers) : []),
    [container, allContainers]
  );

  useEffect(() => {
    if (container && isOpen) {
      const firstCompatible = placementOptions.find((o) => o.compatible);
      if (firstCompatible) {
        setSelectedParentId(firstCompatible.containerId);
        setHasSelection(true);
      } else {
        setSelectedParentId(null);
        setHasSelection(false);
      }
      setError(null);
      submittingRef.current = false;
    }
  }, [container, isOpen, placementOptions]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isOpen && e.key === 'Escape' && !submittingRef.current) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !container) return null;

  const descendantIds = getDescendantIds(container.id, allContainers);
  const currentParentBreadcrumb = buildContainerBreadcrumb(container.parent_id, allContainers);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current || !hasSelection) return;

    const targetParentId = selectedParentId;

    if (targetParentId === container.id) {
      setError('En beholder kan ikke plasseres i seg selv.');
      return;
    }
    if (targetParentId && descendantIds.has(targetParentId)) {
      setError('Sirkulær referanse: Kan ikke plassere en beholder inne i sin egen etterkommer.');
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit({ parent_id: targetParentId });
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke flytte beholder');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="move-container-title"
      data-testid="move-container-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 dark:bg-slate-950/70 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-lg overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <FolderInput className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h3 id="move-container-title" className="font-semibold text-slate-800 dark:text-slate-100">
              Flytt beholder – Plasser i &quot;{container.name}&quot;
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

          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 text-xs space-y-1">
            <span className="text-slate-500 dark:text-slate-400 font-medium">Nåværende plassering:</span>
            <p className="font-semibold text-slate-800 dark:text-slate-100">{currentParentBreadcrumb}</p>
          </div>

          <GuidedPlacementSelector
            options={placementOptions}
            selectedTargetId={selectedParentId}
            hasSelection={hasSelection}
            onSelect={(id) => {
              setSelectedParentId(id);
              setHasSelection(true);
            }}
            label="Velg ny overordnet plassering *"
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
              disabled={isSubmitting || !hasSelection}
              data-testid="confirm-move-container-btn"
              className="flex items-center gap-1.5 px-4 py-2 text-sm bg-indigo-600 hover:bg-indigo-700 text-white font-medium rounded-lg shadow-xs transition-colors disabled:opacity-60"
            >
              <FolderInput className="w-4 h-4" />
              {isSubmitting ? 'Flytter...' : 'Plasser her'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
