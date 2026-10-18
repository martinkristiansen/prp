import React, { useState, useEffect } from 'react';
import { X, FolderInput, AlertCircle } from 'lucide-react';
import { Container, UpdateContainerPayload } from '../types/domain';
import { buildContainerBreadcrumb, getDescendantIds } from '../utils/hierarchy';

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
  const [selectedParentId, setSelectedParentId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (container) {
      setSelectedParentId(container.parent_id || '');
      setError(null);
    }
  }, [container, isOpen]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isOpen && e.key === 'Escape') {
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
    const targetParentId = selectedParentId ? selectedParentId : null;

    if (targetParentId === container.id) {
      setError('A container cannot be its own parent.');
      return;
    }
    if (targetParentId && descendantIds.has(targetParentId)) {
      setError('Circular reference: Cannot place a container inside its own descendant.');
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit({ parent_id: targetParentId });
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to move container');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="move-container-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 dark:bg-slate-950/70 backdrop-blur-xs p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-xl shadow-xl w-full max-w-md overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <FolderInput className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h3 id="move-container-title" className="font-semibold text-slate-800 dark:text-slate-100">
              Move &quot;{container.name}&quot;
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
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
            <span className="text-slate-500 dark:text-slate-400 font-medium">Current Location:</span>
            <p className="font-semibold text-slate-800 dark:text-slate-100">{currentParentBreadcrumb}</p>
          </div>

          <div>
            <label
              htmlFor="move-container-destination"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Select New Parent Location *
            </label>
            <select
              id="move-container-destination"
              value={selectedParentId}
              onChange={(e) => setSelectedParentId(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 transition-all font-sans"
            >
              <option value="">(Top-level Root Container)</option>
              {allContainers.map((c) => {
                const isSelf = c.id === container.id;
                const isDescendant = descendantIds.has(c.id);
                const isCurrentParent = c.id === container.parent_id;
                const disabled = isSelf || isDescendant;
                const path = buildContainerBreadcrumb(c.id, allContainers);

                return (
                  <option
                    key={c.id}
                    value={c.id}
                    disabled={disabled}
                    className={disabled ? 'text-slate-400 dark:text-slate-600 bg-slate-50 dark:bg-slate-900' : 'text-slate-800 dark:text-slate-100'}
                  >
                    {path} {isCurrentParent ? ' (Current parent)' : ''}
                    {isSelf ? ' (Current container)' : ''}
                    {isDescendant ? ' (Descendant - cannot move inside self/child)' : ''}
                  </option>
                );
              })}
            </select>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              Selecting a descendant is disabled to preserve hierarchy integrity and prevent circular references.
            </p>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-sm text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 font-medium rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex items-center gap-1.5 px-4 py-2 text-sm bg-indigo-600 hover:bg-indigo-700 text-white font-medium rounded-lg shadow-xs transition-colors disabled:opacity-60"
            >
              <FolderInput className="w-4 h-4" />
              {isSubmitting ? 'Moving...' : 'Move Container'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
