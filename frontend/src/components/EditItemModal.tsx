import React, { useState, useEffect } from 'react';
import { X, Save, Edit3, AlertCircle, Layers } from 'lucide-react';
import { Item, ItemDomain, PrecisionLevel, UpdateItemPayload } from '../types/domain';
import { createItemTemplate } from '../api/templates';
import { ITEM_STATUS_OPTIONS } from '../utils/itemIcons';
import { StructuredMetadataEditor } from './StructuredMetadataEditor';
import { ImagePicker } from './ImagePicker';
import { useI18n } from '../i18n/I18nContext';

interface EditItemModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: UpdateItemPayload) => Promise<void>;
  item: Item | null;
  spaceId?: string;
  onShowToast?: (message: string, type: 'success' | 'error') => void;
  onTemplateCreated?: () => void | Promise<void>;
  onMediaChanged?: () => void | Promise<void>;
}

export const EditItemModal: React.FC<EditItemModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  item,
  spaceId,
  onShowToast,
  onTemplateCreated,
  onMediaChanged,
}) => {
  const { locale, t } = useI18n();
  const [name, setName] = useState('');
  const [domain, setDomain] = useState<ItemDomain>('ASSET');
  const [precisionLevel, setPrecisionLevel] = useState<PrecisionLevel>('CONFIRMED');
  const [quantity, setQuantity] = useState<number>(1);
  const [unit, setUnit] = useState('pcs');
  const [status, setStatus] = useState('AVAILABLE');
  const [tagsInput, setTagsInput] = useState('');
  const [metadataJson, setMetadataJson] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSavingTemplate, setIsSavingTemplate] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (item) {
      setName(item.name || '');
      setDomain((item.domain || 'ASSET') as ItemDomain);
      setPrecisionLevel((item.precision_level || 'CONFIRMED') as PrecisionLevel);
      setQuantity(
        typeof item.quantity === 'number'
          ? item.quantity
          : parseFloat(item.quantity as string) || 0
      );
      setUnit(item.unit || 'pcs');
      setStatus(item.status || 'AVAILABLE');
      setTagsInput(Array.isArray(item.tags) ? item.tags.join(', ') : '');
      setMetadataJson(
        item.item_metadata && Object.keys(item.item_metadata).length > 0
          ? JSON.stringify(item.item_metadata, null, 2)
          : ''
      );
      setError(null);
    }
  }, [item, isOpen]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (isOpen && e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !item) return null;

  const activeStatuses = ITEM_STATUS_OPTIONS.filter((s) => s.group === 'active');
  const inactiveStatuses = ITEM_STATUS_OPTIONS.filter((s) => s.group === 'inactive');

  const handleSaveAsTemplate = async () => {
    if (!spaceId || !item || isSavingTemplate) return;
    setIsSavingTemplate(true);
    setError(null);
    try {
      const tpl = await createItemTemplate(spaceId, {
        name: name.trim() || item.name,
        domain,
        from_item_id: item.id,
      });
      onShowToast?.(`Lagret "${tpl.name}" som gjenbrukbar mal.`, 'success');
      await onTemplateCreated?.();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke lagre mal');
    } finally {
      setIsSavingTemplate(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Item name is required.');
      return;
    }

    if (quantity < 0) {
      setError('Quantity cannot be negative.');
      return;
    }

    let parsedMetadata: Record<string, any> = {};
    if (metadataJson.trim()) {
      try {
        const parsed = JSON.parse(metadataJson.trim());
        if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setError('Custom metadata must be valid JSON format (e.g. {"brand": "DeWalt"}).');
          return;
        }
        parsedMetadata = parsed;
      } catch {
        setError('Custom metadata must be valid JSON format (e.g. {"brand": "DeWalt"}).');
        return;
      }
    }

    const tags = tagsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit({
        name: name.trim(),
        domain,
        precision_level: precisionLevel,
        quantity: Number(quantity),
        unit: unit.trim() || 'pcs',
        status,
        tags,
        item_metadata: parsedMetadata,
      });
      onClose();
    } catch (err: any) {
      setError(err.message || 'Failed to update item');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-item-title"
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-0 sm:p-4 overflow-y-auto"
    >
      <div className="bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2">
            <Edit3 className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h3 id="edit-item-title" className="font-semibold text-slate-800 dark:text-slate-100">
              {locale === 'no' ? 'Rediger gjenstand' : 'Edit Item Properties'}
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

        <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto flex-1">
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
              htmlFor="edit-item-name"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Item Name *
            </label>
            <input
              id="edit-item-name"
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Fluke Multimeter"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="edit-item-quantity"
                className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
              >
                Quantity *
              </label>
              <input
                id="edit-item-quantity"
                type="number"
                step="any"
                min="0"
                required
                value={quantity}
                onChange={(e) => setQuantity(parseFloat(e.target.value) || 0)}
                className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
              />
            </div>
            <div>
              <label
                htmlFor="edit-item-unit"
                className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
              >
                Unit
              </label>
              <input
                id="edit-item-unit"
                type="text"
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="pcs, kg, m..."
                className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="edit-item-domain"
                className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
              >
                Domain
              </label>
              <select
                id="edit-item-domain"
                data-testid="edit-item-domain"
                value={domain}
                onChange={(e) => setDomain(e.target.value as ItemDomain)}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              >
                <option value="ASSET">ASSET</option>
                <option value="CONSUMABLE">CONSUMABLE</option>
                <option value="FOOD">FOOD</option>
              </select>
            </div>
            <div>
              <label
                htmlFor="edit-item-precision"
                className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
              >
                Precision Level
              </label>
              <select
                id="edit-item-precision"
                data-testid="edit-item-precision"
                value={precisionLevel}
                onChange={(e) => setPrecisionLevel(e.target.value as PrecisionLevel)}
                className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              >
                <option value="CONFIRMED">CONFIRMED</option>
                <option value="ESTIMATED">ESTIMATED</option>
                <option value="AVAILABLE_ONLY">AVAILABLE_ONLY</option>
                <option value="UNCONFIRMED">UNCONFIRMED</option>
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="edit-item-status"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Lifecycle Status
            </label>
            <select
              id="edit-item-status"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 transition-all"
            >
              <optgroup label="Active / In Stock">
                {activeStatuses.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Depleted / Historical">
                {inactiveStatuses.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </optgroup>
            </select>
          </div>

          <div>
            <label
              htmlFor="edit-item-tags"
              className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
            >
              Tags (Comma separated)
            </label>
            <input
              id="edit-item-tags"
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="electronics, measurement, handheld"
              className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
            />
          </div>

          {/* Structured Metadata Editor + Raw JSON Switcher */}
          <StructuredMetadataEditor
            metadataJson={metadataJson}
            onChangeMetadataJson={setMetadataJson}
            idPrefix="edit-item"
          />

          {spaceId && (
            <ImagePicker
              spaceId={spaceId}
              itemId={item.id}
              entityTitle={name}
              onMediaChanged={onMediaChanged ?? onTemplateCreated}
              onShowToast={onShowToast}
            />
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
            <div>
              {spaceId && (
                <button
                  type="button"
                  onClick={handleSaveAsTemplate}
                  disabled={isSavingTemplate || isSubmitting}
                  data-testid="save-item-as-template-btn"
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-indigo-200 dark:border-indigo-800 bg-indigo-50/80 dark:bg-indigo-950/50 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 text-indigo-700 dark:text-indigo-300 transition-colors disabled:opacity-50"
                >
                  <Layers className="w-3.5 h-3.5" />
                  <span>{isSavingTemplate ? 'Lagrer mal...' : 'Lagre som mal'}</span>
                </button>
              )}
            </div>
            <div className="flex items-center gap-2">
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
          </div>
        </form>
      </div>
    </div>
  );
};
