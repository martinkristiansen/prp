import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  X,
  Plus,
  Package,
  MapPin,
  QrCode,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
  RotateCcw,
  CornerDownLeft,
  Check,
} from 'lucide-react';
import { CreateItemPayload } from '../types/domain';

interface AddItemModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (payload: CreateItemPayload) => Promise<void>;
  containerName: string;
  containerPath?: string;
  containerCode?: string | null;
  containerId?: string;
}

export const AddItemModal: React.FC<AddItemModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  containerName,
  containerPath,
  containerCode,
  containerId,
}) => {
  const [name, setName] = useState('');
  const [quantityInput, setQuantityInput] = useState<string>('1');
  const [unit, setUnit] = useState('pcs');
  const [status, setStatus] = useState('AVAILABLE');
  const [tagsInput, setTagsInput] = useState('');
  const [metadataJson, setMetadataJson] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [keepAdvanced, setKeepAdvanced] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionAddedCount, setSessionAddedCount] = useState(0);
  const [lastAddedItemName, setLastAddedItemName] = useState<string | null>(null);

  const nameInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  const resetAdvancedFields = useCallback(() => {
    setQuantityInput('1');
    setUnit('pcs');
    setStatus('AVAILABLE');
    setTagsInput('');
    setMetadataJson('');
  }, []);

  const resetModalState = useCallback(() => {
    setName('');
    resetAdvancedFields();
    setShowAdvanced(false);
    setKeepAdvanced(true);
    setError(null);
    setIsSubmitting(false);
    setSessionAddedCount(0);
    setLastAddedItemName(null);
    submittingRef.current = false;
  }, [resetAdvancedFields]);

  useEffect(() => {
    if (isOpen) {
      const frame = requestAnimationFrame(() => {
        nameInputRef.current?.focus();
      });
      return () => cancelAnimationFrame(frame);
    } else {
      resetModalState();
    }
  }, [isOpen, containerId, resetModalState]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const parsedTags = tagsInput
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean);

  const hasCustomAdvancedValues =
    quantityInput.trim() !== '1' ||
    unit.trim() !== 'pcs' ||
    status !== 'AVAILABLE' ||
    parsedTags.length > 0 ||
    metadataJson.trim() !== '';

  const submitItem = async (addAnother: boolean) => {
    if (submittingRef.current) {
      return;
    }

    const trimmedName = name.trim();
    if (!trimmedName) {
      setError('Item name is required.');
      nameInputRef.current?.focus();
      return;
    }
    if (trimmedName.length > 150) {
      setError('Item name cannot exceed 150 characters.');
      nameInputRef.current?.focus();
      return;
    }

    const rawQuantity = quantityInput.trim() === '' ? 1 : Number(quantityInput);
    if (!Number.isFinite(rawQuantity) || rawQuantity < 0) {
      setError('Quantity must be a valid non-negative number.');
      setShowAdvanced(true);
      return;
    }
    if (rawQuantity >= 100000000) {
      setError('Quantity exceeds maximum supported limit (99,999,999.99).');
      setShowAdvanced(true);
      return;
    }

    const trimmedUnit = unit.trim() || 'pcs';
    if (trimmedUnit.length > 20) {
      setError('Unit cannot exceed 20 characters.');
      setShowAdvanced(true);
      return;
    }

    let parsedMetadata: Record<string, any> = {};
    if (metadataJson.trim()) {
      try {
        const parsed = JSON.parse(metadataJson.trim());
        if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setError('Custom metadata must be valid JSON format (e.g. {"brand": "DeWalt"}).');
          setShowAdvanced(true);
          return;
        }
        parsedMetadata = parsed;
      } catch {
        setError('Custom metadata must be valid JSON format (e.g. {"brand": "DeWalt"}).');
        setShowAdvanced(true);
        return;
      }
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit({
        name: trimmedName,
        quantity: rawQuantity,
        unit: trimmedUnit,
        status,
        tags: parsedTags,
        item_metadata: parsedMetadata,
      });

      if (addAnother) {
        setName('');
        if (!keepAdvanced) {
          resetAdvancedFields();
        }
        setSessionAddedCount((prev) => prev + 1);
        setLastAddedItemName(trimmedName);
        requestAnimationFrame(() => {
          nameInputRef.current?.focus();
        });
      } else {
        resetModalState();
        onClose();
      }
    } catch (err: any) {
      setError(err.message || 'Failed to add item');
      requestAnimationFrame(() => {
        nameInputRef.current?.focus();
      });
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitItem(false);
  };

  const handleFormKeyDown = (e: React.KeyboardEvent<HTMLFormElement>) => {
    if (
      e.key === 'Enter' &&
      (e.ctrlKey ||
        e.metaKey ||
        (e.shiftKey && (e.target as HTMLElement).tagName !== 'TEXTAREA'))
    ) {
      e.preventDefault();
      void submitItem(true);
    }
  };

  const displayPath = containerPath || containerName;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-xs p-3 sm:p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-item-modal-title"
    >
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg max-h-[92vh] flex flex-col overflow-hidden border border-slate-200 animate-in fade-in zoom-in-95 duration-150">
        {/* Modal Header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <Package className="w-5 h-5 text-indigo-600 shrink-0" />
            <h3 id="add-item-modal-title" className="font-semibold text-slate-800 truncate">
              Add Item to &quot;{containerName}&quot;
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close modal"
            className="text-slate-400 hover:text-slate-600 p-1 rounded-md hover:bg-slate-100 transition-colors shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Selected Storage Location Banner */}
        <div
          className="px-5 py-2.5 bg-slate-50 border-b border-slate-200/80 flex items-center justify-between gap-2 text-xs shrink-0"
          data-testid="selected-location-banner"
        >
          <div className="flex items-center gap-1.5 text-slate-600 min-w-0">
            <MapPin className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
            <span className="text-slate-500 font-medium shrink-0">Location:</span>
            <span
              className="font-semibold text-slate-800 truncate"
              title={displayPath}
              data-testid="selected-location-path"
            >
              {displayPath}
            </span>
          </div>
          {containerCode && (
            <span className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded bg-white text-slate-700 border border-slate-200 shrink-0">
              <QrCode className="w-3 h-3 text-slate-500" />
              {containerCode}
            </span>
          )}
        </div>

        <form
          onSubmit={handleSubmit}
          onKeyDown={handleFormKeyDown}
          noValidate
          className="p-5 space-y-4 overflow-y-auto flex-1"
        >
          {/* In-Modal Confirmation for Consecutive Quick Capture */}
          {sessionAddedCount > 0 && lastAddedItemName && (
            <div
              role="status"
              aria-live="polite"
              data-testid="quick-capture-confirmation"
              className="p-3 text-xs bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-lg flex items-center justify-between gap-2"
            >
              <div className="flex items-center gap-2 min-w-0">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span className="truncate">
                  Added <strong className="font-semibold">&quot;{lastAddedItemName}&quot;</strong> to{' '}
                  <span className="font-medium">{containerName}</span>
                </span>
              </div>
              <span
                className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-semibold text-[11px] shrink-0"
                data-testid="session-added-count"
              >
                {sessionAddedCount} saved
              </span>
            </div>
          )}

          {/* Error Banner */}
          {error && (
            <div
              role="alert"
              data-testid="add-item-error"
              className="p-3 text-xs bg-red-50 text-red-700 border border-red-200 rounded-lg"
            >
              {error}
            </div>
          )}

          {/* Primary Capture Field: Item Name */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <label
                htmlFor="quick-capture-item-name"
                className="block text-xs font-semibold text-slate-600 uppercase tracking-wider"
              >
                Item Name *
              </label>
              <span className="text-[11px] text-slate-400">Required</span>
            </div>
            <input
              id="quick-capture-item-name"
              ref={nameInputRef}
              type="text"
              required
              autoFocus
              readOnly={isSubmitting}
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                if (error) setError(null);
              }}
              placeholder="e.g. Wireless Mouse"
              className="w-full px-3 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
            />
          </div>

          {/* Defaults Summary & Progressive Disclosure Toggle for Advanced Properties */}
          <div className="rounded-lg border border-slate-200 bg-slate-50/60 overflow-hidden">
            <div className="flex items-center justify-between px-3.5 py-2.5 gap-2">
              <button
                type="button"
                onClick={() => setShowAdvanced((prev) => !prev)}
                aria-expanded={showAdvanced}
                aria-controls="quick-capture-advanced-panel"
                data-testid="toggle-advanced-properties"
                className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 hover:text-indigo-600 transition-colors"
              >
                {showAdvanced ? (
                  <ChevronUp className="w-4 h-4 text-slate-500" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-500" />
                )}
                <span>Advanced properties</span>
              </button>

              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`text-[11px] font-medium px-2 py-0.5 rounded-full border truncate ${
                    hasCustomAdvancedValues
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                      : 'bg-white text-slate-600 border-slate-200'
                  }`}
                  data-testid="defaults-summary-badge"
                >
                  {quantityInput.trim() || '1'} {unit.trim() || 'pcs'} &bull; {status}
                  {parsedTags.length > 0
                    ? ` • ${parsedTags.length} tag${parsedTags.length === 1 ? '' : 's'}`
                    : ''}
                  {metadataJson.trim() ? ' • JSON' : ''}
                </span>

                {hasCustomAdvancedValues && (
                  <button
                    type="button"
                    onClick={resetAdvancedFields}
                    title="Reset advanced properties to defaults"
                    data-testid="reset-advanced-btn"
                    className="text-[11px] text-slate-500 hover:text-slate-800 inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-slate-200/60 transition-colors shrink-0"
                  >
                    <RotateCcw className="w-3 h-3" />
                    <span>Reset</span>
                  </button>
                )}
              </div>
            </div>

            {showAdvanced && (
              <div
                id="quick-capture-advanced-panel"
                data-testid="advanced-properties-panel"
                className="p-3.5 pt-3 border-t border-slate-200 bg-white space-y-3.5"
              >
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="quick-capture-quantity"
                      className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1"
                    >
                      Quantity *
                    </label>
                    <input
                      id="quick-capture-quantity"
                      type="number"
                      step="any"
                      min="0"
                      required
                      value={quantityInput}
                      onChange={(e) => setQuantityInput(e.target.value)}
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="quick-capture-unit"
                      className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1"
                    >
                      Unit
                    </label>
                    <input
                      id="quick-capture-unit"
                      type="text"
                      value={unit}
                      onChange={(e) => setUnit(e.target.value)}
                      placeholder="pcs, kg, m..."
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="quick-capture-status"
                    className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1"
                  >
                    Status
                  </label>
                  <select
                    id="quick-capture-status"
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 bg-white transition-all"
                  >
                    <option value="AVAILABLE">AVAILABLE (In Stock)</option>
                    <option value="IN_USE">IN_USE (Currently deployed)</option>
                    <option value="RESERVED">RESERVED</option>
                    <option value="MAINTENANCE">MAINTENANCE (Repair/Check)</option>
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="quick-capture-tags"
                    className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1"
                  >
                    Tags (Comma separated)
                  </label>
                  <input
                    id="quick-capture-tags"
                    type="text"
                    value={tagsInput}
                    onChange={(e) => setTagsInput(e.target.value)}
                    placeholder="electronics, peripheral, wireless"
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                  />
                </div>

                <div>
                  <label
                    htmlFor="quick-capture-metadata"
                    className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-1"
                  >
                    Custom Metadata (Optional JSON)
                  </label>
                  <textarea
                    id="quick-capture-metadata"
                    rows={2}
                    value={metadataJson}
                    onChange={(e) => setMetadataJson(e.target.value)}
                    placeholder='{"model": "M510", "serial": "SN-8273"}'
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 font-mono text-xs transition-all resize-none"
                  />
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer select-none pt-1">
                  <input
                    type="checkbox"
                    checked={keepAdvanced}
                    onChange={(e) => setKeepAdvanced(e.target.checked)}
                    data-testid="keep-advanced-checkbox"
                    className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>Keep advanced properties when using &quot;Save &amp; Add Another&quot;</span>
                </label>
              </div>
            )}
          </div>

          {/* Modal Action Footer */}
          <div className="flex flex-col-reverse sm:flex-row sm:items-center justify-between gap-2 pt-3 border-t border-slate-100">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              data-testid="cancel-add-item-btn"
              className="px-3.5 py-2 text-xs sm:text-sm text-slate-600 hover:text-slate-800 font-medium rounded-lg hover:bg-slate-100 transition-colors"
            >
              {sessionAddedCount > 0 ? 'Done' : 'Cancel'}
            </button>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
              <button
                type="button"
                onClick={() => void submitItem(true)}
                disabled={isSubmitting}
                data-testid="save-and-add-another-btn"
                title="Save item and stay in this form to register the next item (Ctrl+Enter)"
                className="flex items-center justify-center gap-1.5 px-3.5 py-2 text-xs sm:text-sm border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold rounded-lg transition-colors disabled:opacity-60"
              >
                <CornerDownLeft className="w-3.5 h-3.5" />
                <span>{isSubmitting ? 'Saving...' : 'Save & Add Another'}</span>
              </button>

              <button
                type="submit"
                disabled={isSubmitting}
                data-testid="save-and-close-btn"
                title="Save item and close dialog (Enter)"
                className="flex items-center justify-center gap-1.5 px-4 py-2 text-xs sm:text-sm bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded-lg shadow-xs transition-colors disabled:opacity-60"
              >
                {sessionAddedCount > 0 ? (
                  <Check className="w-4 h-4" />
                ) : (
                  <Plus className="w-4 h-4" />
                )}
                <span>{isSubmitting ? 'Saving...' : 'Save & Close'}</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};

