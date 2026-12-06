import React, { useState, useEffect } from 'react';
import { X, Save, Edit3, AlertCircle } from 'lucide-react';
import { Container, ContainerType, UpdateContainerPayload } from '../types/domain';
import { buildContainerBreadcrumb, getDescendantIds } from '../utils/hierarchy';
import { ImagePicker } from './ImagePicker';
import { useI18n } from '../i18n/I18nContext';

interface EditContainerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: UpdateContainerPayload) => Promise<void>;
  container: Container | null;
  allContainers: Container[];
  spaceId?: string;
  onMediaChanged?: () => void | Promise<void>;
  onShowToast?: (message: string, type?: 'success' | 'error') => void;
}

const CONTAINER_TYPES: { value: ContainerType; label: string }[] = [
  { value: 'LOCATION', label: 'Location (Room, Building, Area)' },
  { value: 'FURNITURE', label: 'Furniture (Desk, Shelf, Closet)' },
  { value: 'CONTAINER', label: 'Container (Box, Bin, Crate)' },
  { value: 'BAG', label: 'Bag (Backpack, Toolbox, Pouch)' },
];

export const EditContainerModal: React.FC<EditContainerModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  container,
  allContainers,
  spaceId,
  onMediaChanged,
  onShowToast,
}) => {
  const { locale, t } = useI18n();
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [containerType, setContainerType] = useState<ContainerType>('CONTAINER');
  const [description, setDescription] = useState('');
  const [parentId, setParentId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Sync state when container changes
  useEffect(() => {
    if (container) {
      setName(container.name || '');
      setCode(container.code || '');
      setContainerType(container.container_type || 'CONTAINER');
      setDescription(container.description || '');
      setParentId(container.parent_id || '');
      setError(null);
    }
  }, [container, isOpen]);

  // Handle ESC key to close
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

  // Cycle detection: Find all descendants of the container being edited
  const descendantIds = getDescendantIds(container.id, allContainers);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Container name is required.');
      return;
    }

    const targetParentId = parentId ? parentId : null;

    // Client-side cycle prevention validation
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
      await onSubmit({
        name: name.trim(),
        code: code.trim() || null,
        container_type: containerType,
        description: description.trim() || null,
        parent_id: targetParentId,
      });
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to update container');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-container-title"
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-0 sm:p-4"
    >
      <div className="bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-xl w-full max-w-md max-h-[90vh] overflow-y-auto border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        {/* Modal Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Edit3 className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            <h3 id="edit-container-title" className="font-semibold text-slate-800 dark:text-slate-100">
              {locale === 'no' ? 'Rediger plassering' : 'Edit Container'}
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

        {/* Modal Form */}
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

          <div>
            <label
              htmlFor="edit-container-name"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Container Name *
            </label>
            <input
              id="edit-container-name"
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Living Room Shelf A"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all"
            />
          </div>

          <div>
            <label
              htmlFor="edit-container-type"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Container Type *
            </label>
            <select
              id="edit-container-type"
              value={containerType}
              onChange={(e) => setContainerType(e.target.value as ContainerType)}
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 transition-all"
            >
              {CONTAINER_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="edit-container-parent"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Parent Container / Hierarchy Location
            </label>
            <select
              id="edit-container-parent"
              value={parentId}
              onChange={(e) => setParentId(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 transition-all font-sans"
            >
              <option value="">(None - Top-level Root Container)</option>
              {allContainers.map((c) => {
                const isSelf = c.id === container.id;
                const isDescendant = descendantIds.has(c.id);
                const disabled = isSelf || isDescendant;
                const path = buildContainerBreadcrumb(c.id, allContainers);

                return (
                  <option
                    key={c.id}
                    value={c.id}
                    disabled={disabled}
                    className={disabled ? 'text-slate-400 dark:text-slate-600 bg-slate-50 dark:bg-slate-900' : 'text-slate-800 dark:text-slate-100'}
                  >
                    {path} {isSelf ? ' (Current container)' : isDescendant ? ' (Descendant - invalid target)' : ''}
                  </option>
                );
              })}
            </select>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              Move this container to a new parent or to the top-level. Circular moves are strictly disabled.
            </p>
          </div>

          <div>
            <label
              htmlFor="edit-container-code"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Code / QR Tag (Optional)
            </label>
            <input
              id="edit-container-code"
              type="text"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. QR-BOX-0042"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 font-mono transition-all"
            />
          </div>

          <div>
            <label
              htmlFor="edit-container-desc"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Description (Optional)
            </label>
            <textarea
              id="edit-container-desc"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Notes, location hints..."
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all resize-none"
            />
          </div>

          {spaceId && (
            <ImagePicker
              spaceId={spaceId}
              containerId={container.id}
              entityTitle={name}
              onMediaChanged={onMediaChanged}
              onShowToast={onShowToast}
            />
          )}

          {/* Modal Actions */}
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-sm text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 font-medium rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {t.common.cancel}
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex items-center gap-1.5 px-4 py-2 text-sm bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg shadow-sm transition-colors disabled:opacity-60"
            >
              <Save className="w-4 h-4" />
              {isSubmitting ? t.common.loading : t.common.save}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
