import React, { useState, useRef, useEffect, useCallback, useMemo } from 'react';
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
  ListPlus,
  Layers,
  Sparkles,
} from 'lucide-react';
import {
  CreateItemPayload,
  ItemDomain,
  ItemTemplate,
  PendingImageSelection,
  PrecisionLevel,
} from '../types/domain';
import { fetchItemTemplates, seedItemTemplates } from '../api/templates';
import { ITEM_STATUS_OPTIONS } from '../utils/itemIcons';
import { StructuredMetadataEditor } from './StructuredMetadataEditor';
import { ImagePicker } from './ImagePicker';
import { useI18n } from '../i18n/I18nContext';

interface AddItemModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (
    payload: CreateItemPayload,
    pendingSelection?: PendingImageSelection | File | null
  ) => Promise<void>;
  onSubmitBatch?: (items: CreateItemPayload[]) => Promise<void>;
  containerName: string;
  containerPath?: string;
  containerCode?: string | null;
  containerId?: string;
  spaceId?: string;
  onOpenTemplatesModal?: () => void;
}

/**
 * Parses a single batch line into name + optional leading quantity (e.g., "4x Sikringer 16A" -> quantity 4, name "Sikringer 16A").
 */
export function parseBatchItemLine(
  line: string,
  defaultQuantity: number,
  defaultUnit: string,
  defaultStatus: string,
  defaultTags: string[],
  defaultMetadata: Record<string, any>
): CreateItemPayload | null {
  const trimmed = line.trim();
  if (!trimmed) return null;

  // Match optional leading quantity prefix like "4x Sikringer" or "2.5 x Kabel"
  const match = /^(\d+(?:\.\d+)?)\s*[xX*]\s+(.+)$/.exec(trimmed);
  if (match) {
    const qty = Number(match[1]);
    const itemName = match[2].trim();
    if (itemName && Number.isFinite(qty) && qty >= 0) {
      return {
        name: itemName,
        quantity: qty,
        unit: defaultUnit,
        status: defaultStatus,
        tags: defaultTags,
        item_metadata: defaultMetadata,
      };
    }
  }

  return {
    name: trimmed,
    quantity: defaultQuantity,
    unit: defaultUnit,
    status: defaultStatus,
    tags: defaultTags,
    item_metadata: defaultMetadata,
  };
}

export const AddItemModal: React.FC<AddItemModalProps> = ({
  isOpen,
  onClose,
  onSubmit,
  onSubmitBatch,
  containerName,
  containerPath,
  containerCode,
  containerId,
  spaceId,
  onOpenTemplatesModal,
}) => {
  const { locale, t } = useI18n();
  const [captureMode, setCaptureMode] = useState<'single' | 'batch'>('single');
  const [name, setName] = useState('');
  const [batchText, setBatchText] = useState('');
  const [quantityInput, setQuantityInput] = useState<string>('1');
  const [unit, setUnit] = useState('pcs');
  const [domain, setDomain] = useState<ItemDomain>('ASSET');
  const [precisionLevel, setPrecisionLevel] = useState<PrecisionLevel>('CONFIRMED');
  const [status, setStatus] = useState('AVAILABLE');
  const [tagsInput, setTagsInput] = useState('');
  const [metadataJson, setMetadataJson] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [keepAdvanced, setKeepAdvanced] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionAddedCount, setSessionAddedCount] = useState(0);
  const [lastAddedItemName, setLastAddedItemName] = useState<string | null>(null);
  const [templates, setTemplates] = useState<ItemTemplate[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');
  const [isSeedingTemplates, setIsSeedingTemplates] = useState(false);
  const [pendingSelection, setPendingSelection] = useState<PendingImageSelection | null>(null);

  const nameInputRef = useRef<HTMLInputElement | null>(null);
  const batchTextareaRef = useRef<HTMLTextAreaElement | null>(null);
  const submittingRef = useRef(false);

  const resetAdvancedFields = useCallback(() => {
    setQuantityInput('1');
    setUnit('pcs');
    setDomain('ASSET');
    setPrecisionLevel('CONFIRMED');
    setStatus('AVAILABLE');
    setTagsInput('');
    setMetadataJson('');
  }, []);

  const resetModalState = useCallback(() => {
    setCaptureMode('single');
    setName('');
    setBatchText('');
    resetAdvancedFields();
    setSelectedTemplateId('');
    setShowAdvanced(false);
    setKeepAdvanced(true);
    setError(null);
    setIsSubmitting(false);
    setSessionAddedCount(0);
    setLastAddedItemName(null);
    setPendingSelection(null);
    submittingRef.current = false;
  }, [resetAdvancedFields]);

  useEffect(() => {
    if (!isOpen || !spaceId) return;
    let active = true;
    fetchItemTemplates(spaceId)
      .then((list) => {
        if (active) setTemplates(list);
      })
      .catch(() => {
        // non-blocking
      });
    return () => {
      active = false;
    };
  }, [isOpen, spaceId]);

  const applyTemplate = (tplId: string) => {
    setSelectedTemplateId(tplId);
    if (!tplId) return;
    const tpl = templates.find((t) => t.id === tplId);
    if (!tpl) return;

    setQuantityInput(String(tpl.default_quantity ?? 1));
    setUnit(tpl.default_unit || 'pcs');
    setDomain((tpl.domain || 'ASSET') as ItemDomain);
    setTagsInput(Array.isArray(tpl.default_tags) ? tpl.default_tags.join(', ') : '');

    const mergedMeta: Record<string, any> = {
      ...(tpl.default_metadata || {}),
      template_id: tpl.id,
      template_name: tpl.name,
    };
    if (tpl.preferred_container_id) {
      mergedMeta.preferred_container_id = tpl.preferred_container_id;
    }
    setMetadataJson(JSON.stringify(mergedMeta, null, 2));

    if (captureMode === 'single' && !name.trim()) {
      setName(tpl.name);
      requestAnimationFrame(() => {
        nameInputRef.current?.focus();
        nameInputRef.current?.select();
      });
    }
  };

  const handleQuickSeedTemplates = async () => {
    if (!spaceId || isSeedingTemplates) return;
    setIsSeedingTemplates(true);
    try {
      const res = await seedItemTemplates(spaceId);
      setTemplates(res.templates);
    } catch {
      // ignore
    } finally {
      setIsSeedingTemplates(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      const frame = requestAnimationFrame(() => {
        if (captureMode === 'batch') {
          batchTextareaRef.current?.focus();
        } else {
          nameInputRef.current?.focus();
        }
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

  const parsedTags = useMemo(
    () =>
      tagsInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
    [tagsInput]
  );

  const parsedBatchLines = useMemo(() => {
    if (!batchText.trim()) return [];
    const defaultQty = quantityInput.trim() === '' ? 1 : Number(quantityInput) || 1;
    const defaultUnit = unit.trim() || 'pcs';
    let meta: Record<string, any> = {};
    if (metadataJson.trim()) {
      try {
        const p = JSON.parse(metadataJson.trim());
        if (p && typeof p === 'object' && !Array.isArray(p)) meta = p;
      } catch {
        // handled on submit
      }
    }
    return batchText
      .split(/\r?\n/)
      .map((line) =>
        parseBatchItemLine(line, defaultQty, defaultUnit, status, parsedTags, meta)
      )
      .filter((x): x is CreateItemPayload => x !== null);
  }, [batchText, quantityInput, unit, status, parsedTags, metadataJson]);

  if (!isOpen) return null;

  const hasCustomAdvancedValues =
    quantityInput.trim() !== '1' ||
    unit.trim() !== 'pcs' ||
    status !== 'AVAILABLE' ||
    parsedTags.length > 0 ||
    metadataJson.trim() !== '';

  const activeStatuses = ITEM_STATUS_OPTIONS.filter((s) => s.group === 'active');
  const inactiveStatuses = ITEM_STATUS_OPTIONS.filter((s) => s.group === 'inactive');

  const submitItem = async (addAnother: boolean) => {
    if (submittingRef.current) {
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

    if (captureMode === 'batch') {
      if (parsedBatchLines.length === 0) {
        setError('Enter at least one item line to batch add.');
        batchTextareaRef.current?.focus();
        return;
      }
      if (parsedBatchLines.length > 100) {
        setError('Batch capture supports up to 100 items at once.');
        return;
      }
      const tooLong = parsedBatchLines.find((item) => item.name.length > 150);
      if (tooLong) {
        setError(`Item name "${tooLong.name.slice(0, 30)}..." exceeds 150 characters.`);
        return;
      }

      submittingRef.current = true;
      setIsSubmitting(true);
      setError(null);

      try {
        if (onSubmitBatch) {
          await onSubmitBatch(parsedBatchLines);
        } else {
          for (const itemPayload of parsedBatchLines) {
            await onSubmit(itemPayload);
          }
        }
        resetModalState();
        onClose();
      } catch (err: any) {
        setError(err.message || 'Failed to batch add items');
      } finally {
        submittingRef.current = false;
        setIsSubmitting(false);
      }
      return;
    }

    // Single Item Mode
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

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      await onSubmit(
        {
          name: trimmedName,
          domain,
          template_id: selectedTemplateId || null,
          precision_level: precisionLevel,
          quantity: rawQuantity,
          unit: trimmedUnit,
          status,
          tags: parsedTags,
          item_metadata: parsedMetadata,
        },
        pendingSelection
      );
      setPendingSelection(null);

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
      void submitItem(captureMode === 'single');
    }
  };

  const displayPath = containerPath || containerName;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/45 dark:bg-slate-950/75 backdrop-blur-xs p-0 sm:p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-item-modal-title"
    >
      <div className="bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        {/* Modal Header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <Package className="w-5 h-5 text-blue-600 dark:text-blue-400 shrink-0" />
            <h3 id="add-item-modal-title" className="font-semibold text-slate-800 dark:text-slate-100 truncate">
              {locale === 'no'
                ? `Ny gjenstand i «${containerName}»`
                : `Add Item to "${containerName}"`}
            </h3>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Single vs Batch Paste Mode Switcher (PRP-CAP-018) */}
            <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => {
                  setCaptureMode('single');
                  setError(null);
                }}
                data-testid="capture-mode-single"
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  captureMode === 'single'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {locale === 'no' ? 'Enkeltvis' : 'Single'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setCaptureMode('batch');
                  setError(null);
                }}
                data-testid="capture-mode-batch"
                className={`px-2.5 py-1 rounded-md font-medium flex items-center gap-1 transition-colors ${
                  captureMode === 'batch'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                <ListPlus className="w-3.5 h-3.5" />
                {locale === 'no' ? 'Lim inn liste' : 'Batch Paste'}
              </button>
            </div>

            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              aria-label="Close modal"
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Selected Storage Location Banner */}
        <div
          className="px-5 py-2.5 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-2 text-xs shrink-0"
          data-testid="selected-location-banner"
        >
          <div className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300 min-w-0">
            <MapPin className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
            <span className="text-slate-500 dark:text-slate-400 font-medium shrink-0">Location:</span>
            <span
              className="font-semibold text-slate-800 dark:text-slate-100 truncate"
              title={displayPath}
              data-testid="selected-location-path"
            >
              {displayPath}
            </span>
          </div>
          {containerCode && (
            <span className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 shrink-0">
              <QrCode className="w-3 h-3 text-slate-500 dark:text-slate-400" />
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
              className="p-3 text-xs bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-200 border border-emerald-200 dark:border-emerald-800/70 rounded-lg flex items-center justify-between gap-2"
            >
              <div className="flex items-center gap-2 min-w-0">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                <span className="truncate">
                  Added <strong className="font-semibold">&quot;{lastAddedItemName}&quot;</strong> to{' '}
                  <span className="font-medium">{containerName}</span>
                </span>
              </div>
              <span
                className="px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/70 text-emerald-800 dark:text-emerald-200 font-semibold text-[11px] shrink-0"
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
              className="p-3 text-xs bg-red-50 dark:bg-red-950/60 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800 rounded-lg"
            >
              {error}
            </div>
          )}

          {/* Optional 1-Click Template / Blueprint Picker (PRP-CAP-021) */}
          {spaceId && (
            <div
              data-testid="template-picker-bar"
              className="flex items-center gap-2 p-2.5 rounded-lg border border-slate-200 dark:border-slate-700/80 bg-slate-50/70 dark:bg-slate-800/50 text-xs"
            >
              <Layers className="w-3.5 h-3.5 text-indigo-500 shrink-0" />
              <select
                value={selectedTemplateId}
                onChange={(e) => applyTemplate(e.target.value)}
                data-testid="template-select"
                aria-label="Velg gjenstandsmal"
                className="flex-1 min-w-0 px-2 py-1 text-xs rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 focus:outline-none focus:border-indigo-500"
              >
                <option value="">Bruk mal / blueprint (valgfritt)...</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.default_quantity} {t.default_unit})
                  </option>
                ))}
              </select>
              {templates.length === 0 ? (
                <button
                  type="button"
                  onClick={handleQuickSeedTemplates}
                  disabled={isSeedingTemplates}
                  data-testid="quick-seed-templates-btn"
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-indigo-50 dark:bg-indigo-950/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800 font-semibold hover:bg-indigo-100 shrink-0"
                >
                  <Sparkles className="w-3 h-3" />
                  <span>{isSeedingTemplates ? '...' : 'Startmaler'}</span>
                </button>
              ) : (
                onOpenTemplatesModal && (
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onOpenTemplatesModal();
                    }}
                    className="px-2 py-1 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 font-medium shrink-0"
                  >
                    Maler
                  </button>
                )
              )}
            </div>
          )}

          {captureMode === 'single' ? (
            /* Primary Capture Field: Single Item Name */
            <div>
              <div className="flex items-center justify-between mb-1">
                <label
                  htmlFor="quick-capture-item-name"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider"
                >
                  Item Name *
                </label>
                <span className="text-[11px] text-slate-400 dark:text-slate-500">Required</span>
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
                className="w-full px-3 py-2.5 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
              />
            </div>
          ) : (
            /* Batch Paste Multi-line Input (PRP-CAP-018) */
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label
                  htmlFor="batch-capture-textarea"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider"
                >
                  Batch Items (One per line) *
                </label>
                <span
                  data-testid="batch-parsed-count"
                  className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800"
                >
                  {parsedBatchLines.length} item{parsedBatchLines.length === 1 ? '' : 's'} ready
                </span>
              </div>
              <textarea
                id="batch-capture-textarea"
                ref={batchTextareaRef}
                rows={5}
                value={batchText}
                onChange={(e) => {
                  setBatchText(e.target.value);
                  if (error) setError(null);
                }}
                placeholder={'Hodelykt\n4x Sikringer 16A\nSkjøteledning 10m\nKabelstrips'}
                className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all resize-y"
              />
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Tip: Prefix a line with <code className="font-mono text-indigo-600 dark:text-indigo-400">4x </code> to set custom quantity for that line. Shared tags/status below apply to all lines.
              </p>
            </div>
          )}

          {/* Shared ImagePicker (Camera, File Upload & Representative Image Search, PRP-CAP-040) */}
          {captureMode === 'single' && spaceId && (
            <ImagePicker
              spaceId={spaceId}
              entityTitle={name}
              pendingSelection={pendingSelection}
              onPendingSelectionChange={setPendingSelection}
            />
          )}

          {/* Defaults Summary & Progressive Disclosure Toggle for Advanced Properties */}
          <div className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-800/50 overflow-hidden">
            <div className="flex items-center justify-between px-3.5 py-2.5 gap-2">
              <button
                type="button"
                onClick={() => setShowAdvanced((prev) => !prev)}
                aria-expanded={showAdvanced}
                aria-controls="quick-capture-advanced-panel"
                data-testid="toggle-advanced-properties"
                className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors"
              >
                {showAdvanced ? (
                  <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />
                )}
                <span>Advanced properties &amp; Enrichment</span>
              </button>

              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`text-[11px] font-medium px-2 py-0.5 rounded-full border truncate ${
                    hasCustomAdvancedValues
                      ? 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800'
                      : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'
                  }`}
                  data-testid="defaults-summary-badge"
                >
                  {quantityInput.trim() || '1'} {unit.trim() || 'pcs'} &bull; {status}
                  {parsedTags.length > 0
                    ? ` • ${parsedTags.length} tag${parsedTags.length === 1 ? '' : 's'}`
                    : ''}
                  {metadataJson.trim() ? ' • Enriched' : ''}
                </span>

                {hasCustomAdvancedValues && (
                  <button
                    type="button"
                    onClick={resetAdvancedFields}
                    title="Reset advanced properties to defaults"
                    data-testid="reset-advanced-btn"
                    className="text-[11px] text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-slate-200/60 dark:hover:bg-slate-700 transition-colors shrink-0"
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
                className="p-3.5 pt-3 border-t border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 space-y-3.5"
              >
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="quick-capture-quantity"
                      className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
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
                      className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="quick-capture-unit"
                      className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                    >
                      Unit
                    </label>
                    <input
                      id="quick-capture-unit"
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
                      htmlFor="quick-capture-domain"
                      className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                    >
                      Domain
                    </label>
                    <select
                      id="quick-capture-domain"
                      data-testid="quick-capture-domain"
                      value={domain}
                      onChange={(e) => setDomain(e.target.value as ItemDomain)}
                      className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    >
                      <option value="ASSET">ASSET — Eiendel / Utstyr</option>
                      <option value="CONSUMABLE">CONSUMABLE — Forbruk</option>
                      <option value="FOOD">FOOD — Matvare</option>
                    </select>
                  </div>
                  <div>
                    <label
                      htmlFor="quick-capture-precision"
                      className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                    >
                      Precision
                    </label>
                    <select
                      id="quick-capture-precision"
                      value={precisionLevel}
                      onChange={(e) => setPrecisionLevel(e.target.value as PrecisionLevel)}
                      className="w-full px-3 py-2 text-sm border border-slate-300 dark:border-slate-700 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    >
                      <option value="CONFIRMED">CONFIRMED — Bekreftet</option>
                      <option value="ESTIMATED">ESTIMATED — Estimert</option>
                      <option value="AVAILABLE_ONLY">AVAILABLE_ONLY — På lager</option>
                      <option value="UNCONFIRMED">UNCONFIRMED — Ubekreftet</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="quick-capture-status"
                    className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                  >
                    Lifecycle Status
                  </label>
                  <select
                    id="quick-capture-status"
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
                    htmlFor="quick-capture-tags"
                    className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                  >
                    Tags (Comma separated)
                  </label>
                  <input
                    id="quick-capture-tags"
                    type="text"
                    value={tagsInput}
                    onChange={(e) => setTagsInput(e.target.value)}
                    placeholder="electronics, peripheral, wireless"
                    className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all"
                  />
                </div>

                {/* Structured Metadata Editor + Raw JSON Switcher (PRP-CAP-002 + FR-01 + FR-04A + FR-05A) */}
                <StructuredMetadataEditor
                  metadataJson={metadataJson}
                  onChangeMetadataJson={setMetadataJson}
                  idPrefix="quick-capture"
                />

                {captureMode === 'single' && (
                  <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer select-none pt-1">
                    <input
                      type="checkbox"
                      checked={keepAdvanced}
                      onChange={(e) => setKeepAdvanced(e.target.checked)}
                      data-testid="keep-advanced-checkbox"
                      className="rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span>Keep advanced properties when using &quot;Save &amp; Add Another&quot;</span>
                  </label>
                )}
              </div>
            )}
          </div>

          {/* Modal Action Footer */}
          <div className="flex flex-col-reverse sm:flex-row sm:items-center justify-between gap-2 pt-3 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              data-testid="cancel-add-item-btn"
              className="px-3.5 py-2 text-xs sm:text-sm text-slate-600 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 font-medium rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {sessionAddedCount > 0 ? (locale === 'no' ? 'Ferdig' : 'Done') : t.common.cancel}
            </button>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
              {captureMode === 'single' && (
                <button
                  type="button"
                  onClick={() => void submitItem(true)}
                  disabled={isSubmitting}
                  data-testid="save-and-add-another-btn"
                  title="Ctrl+Enter"
                  className="flex items-center justify-center gap-1.5 px-3.5 py-2 text-xs sm:text-sm border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/60 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-700 dark:text-blue-300 font-semibold rounded-lg transition-colors disabled:opacity-60"
                >
                  <CornerDownLeft className="w-3.5 h-3.5" />
                  <span>
                    {isSubmitting
                      ? t.common.loading
                      : locale === 'no'
                      ? 'Lagre & legg til neste'
                      : 'Save & Add Another'}
                  </span>
                </button>
              )}

              <button
                type="submit"
                disabled={isSubmitting}
                data-testid="save-and-close-btn"
                className="flex items-center justify-center gap-1.5 px-4 py-2 text-xs sm:text-sm bg-blue-600 hover:bg-blue-700 text-white font-semibold rounded-lg shadow-sm transition-colors disabled:opacity-60"
              >
                {sessionAddedCount > 0 ? (
                  <Check className="w-4 h-4" />
                ) : (
                  <Plus className="w-4 h-4" />
                )}
                <span>
                  {isSubmitting
                    ? t.common.loading
                    : captureMode === 'batch'
                    ? `${t.common.add} (${parsedBatchLines.length})`
                    : locale === 'no'
                    ? 'Lagre & lukk'
                    : 'Save & Close'}
                </span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
