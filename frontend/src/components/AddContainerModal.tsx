import React, { useState } from 'react';
import { X, Plus, Box } from 'lucide-react';
import { ContainerType, CreateContainerPayload, PendingImageSelection } from '../types/domain';
import { useI18n } from '../i18n/I18nContext';
import { useModalEscape } from '../utils/useModalEscape';
import { ImagePicker } from './ImagePicker';

interface AddContainerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (
    payload: CreateContainerPayload,
    pendingSelection?: PendingImageSelection | null
  ) => Promise<void>;
  spaceId?: string;
  parentId?: string | null;
  parentName?: string | null;
}

const CONTAINER_TYPES: { value: ContainerType; label: string }[] = [
  { value: 'LOCATION', label: 'Location (Room, Building, Area)' },
  { value: 'FURNITURE', label: 'Furniture (Desk, Shelf, Closet)' },
  { value: 'CONTAINER', label: 'Container (Box, Bin, Crate)' },
  { value: 'BAG', label: 'Bag (Backpack, Toolbox, Pouch)' },
];

export const AddContainerModal: React.FC<AddContainerModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  spaceId,
  parentId = null,
  parentName = null,
}) => {
  const { locale, t } = useI18n();
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [containerType, setContainerType] = useState<ContainerType>('CONTAINER');
  const [description, setDescription] = useState('');
  const [pendingSelection, setPendingSelection] = useState<PendingImageSelection | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useModalEscape(isOpen, onClose);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Container name is required.');
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit(
        {
          name: name.trim(),
          code: code.trim() || null,
          container_type: containerType,
          description: description.trim() || null,
          parent_id: parentId,
        },
        pendingSelection
      );
      setName('');
      setCode('');
      setDescription('');
      setPendingSelection(null);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to create container');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-0 sm:p-4">
      <div className="bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-xl w-full max-w-md max-h-[90vh] overflow-y-auto border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Box className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            <h3 className="font-semibold text-slate-800 dark:text-slate-100">
              {parentName
                ? locale === 'no'
                  ? `Ny underboks i «${parentName}»`
                  : `Add Sub-container to "${parentName}"`
                : locale === 'no'
                ? 'Ny plassering / boks'
                : 'New Container'}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div className="p-3 text-xs bg-red-50 dark:bg-red-950/60 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800 rounded-lg">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
              Container Name *
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Living Room Shelf A"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
              Container Type *
            </label>
            <select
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
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
              Code / QR Tag (Optional)
            </label>
            <input
              type="text"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="e.g. QR-BOX-0042"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 font-mono transition-all"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1">
              Description (Optional)
            </label>
            <textarea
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
              entityTitle={name}
              pendingSelection={pendingSelection}
              onPendingSelectionChange={setPendingSelection}
            />
          )}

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
              <Plus className="w-4 h-4" />
              {isSubmitting
                ? t.common.loading
                : locale === 'no'
                ? 'Opprett'
                : 'Create Container'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
