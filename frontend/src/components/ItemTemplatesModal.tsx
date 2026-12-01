import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  X,
  Layers,
  Plus,
  Edit3,
  Trash2,
  Sparkles,
  Save,
  SlidersHorizontal,
  Tag,
  MapPin,
} from 'lucide-react';
import {
  Container,
  ItemTemplate,
  TemplateDomain,
} from '../types/domain';
import {
  createItemTemplate,
  deleteItemTemplate,
  fetchItemTemplates,
  seedItemTemplates,
  updateItemTemplate,
} from '../api/templates';
import { buildContainerBreadcrumb } from '../utils/hierarchy';
import { StructuredMetadataEditor } from './StructuredMetadataEditor';

interface ItemTemplatesModalProps {
  isOpen: boolean;
  spaceId: string;
  allContainers: Container[];
  canWrite: boolean;
  onClose: () => void;
  onShowToast?: (message: string, type: 'success' | 'error') => void;
  onTemplatesChanged?: () => void | Promise<void>;
}

const DOMAIN_BADGE: Record<TemplateDomain, { label: string; cls: string }> = {
  ASSET: {
    label: 'Eiendel',
    cls: 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800',
  },
  CONSUMABLE: {
    label: 'Forbruk',
    cls: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800',
  },
  FOOD: {
    label: 'Matvare',
    cls: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800',
  },
};

export const ItemTemplatesModal: React.FC<ItemTemplatesModalProps> = ({
  isOpen,
  spaceId,
  allContainers,
  canWrite,
  onClose,
  onShowToast,
  onTemplatesChanged,
}) => {
  const [templates, setTemplates] = useState<ItemTemplate[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isSeeding, setIsSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // UX-1 Quick Capture + Details/Edit state
  const [quickName, setQuickName] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<ItemTemplate | null>(null);
  const [name, setName] = useState('');
  const [domain, setDomain] = useState<TemplateDomain>('ASSET');
  const [category, setCategory] = useState('');
  const [defaultQty, setDefaultQty] = useState('1');
  const [defaultUnit, setDefaultUnit] = useState('pcs');
  const [tagsInput, setTagsInput] = useState('');
  const [preferredContainerId, setPreferredContainerId] = useState('');
  const [metadataJson, setMetadataJson] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const quickInputRef = useRef<HTMLInputElement | null>(null);
  const formNameRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  const loadTemplates = useCallback(async () => {
    if (!spaceId) return;
    setIsLoading(true);
    setError(null);
    try {
      const list = await fetchItemTemplates(spaceId);
      setTemplates(list);
    } catch (err: any) {
      setError(err.message || 'Kunne ikke hente gjenstandsmaler');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId]);

  useEffect(() => {
    if (!isOpen) {
      setShowForm(false);
      setEditingTemplate(null);
      setQuickName('');
      setError(null);
      return;
    }
    void loadTemplates();
    const timer = window.setTimeout(() => {
      quickInputRef.current?.focus();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [isOpen, loadTemplates]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        if (showForm) {
          setShowForm(false);
          setEditingTemplate(null);
        } else {
          onClose();
        }
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, showForm, onClose]);

  if (!isOpen) return null;

  const openCreateDetails = (seedName: string = '') => {
    setEditingTemplate(null);
    setName(seedName);
    setDomain('ASSET');
    setCategory('');
    setDefaultQty('1');
    setDefaultUnit('pcs');
    setTagsInput('');
    setPreferredContainerId('');
    setMetadataJson('');
    setShowForm(true);
    setError(null);
    window.setTimeout(() => formNameRef.current?.focus(), 30);
  };

  const openEditDetails = (tpl: ItemTemplate) => {
    setEditingTemplate(tpl);
    setName(tpl.name || '');
    setDomain(tpl.domain || 'ASSET');
    setCategory(tpl.category || '');
    setDefaultQty(String(tpl.default_quantity ?? 1));
    setDefaultUnit(tpl.default_unit || 'pcs');
    setTagsInput(Array.isArray(tpl.default_tags) ? tpl.default_tags.join(', ') : '');
    setPreferredContainerId(tpl.preferred_container_id || '');
    setMetadataJson(
      tpl.default_metadata && Object.keys(tpl.default_metadata).length > 0
        ? JSON.stringify(tpl.default_metadata, null, 2)
        : ''
    );
    setShowForm(true);
    setError(null);
    window.setTimeout(() => formNameRef.current?.focus(), 30);
  };

  const handleQuickCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || submittingRef.current) return;
    const trimmed = quickName.trim();
    if (!trimmed) return;

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);
    try {
      await createItemTemplate(spaceId, { name: trimmed });
      setQuickName('');
      onShowToast?.(`Mal "${trimmed}" opprettet.`, 'success');
      await loadTemplates();
      await onTemplatesChanged?.();
      quickInputRef.current?.focus();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke opprette mal');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleSaveDetails = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || submittingRef.current) return;

    const trimmedName = name.trim();
    if (!trimmedName) {
      setError('Malnavn kan ikke være tomt.');
      return;
    }

    const numQty = Number(defaultQty);
    if (!Number.isFinite(numQty) || numQty < 0) {
      setError('Standardantall må være 0 eller høyere.');
      return;
    }

    let parsedMeta: Record<string, any> = {};
    if (metadataJson.trim()) {
      try {
        const parsed = JSON.parse(metadataJson.trim());
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          setError('Metadata må være gyldig JSON-objekt.');
          return;
        }
        parsedMeta = parsed;
      } catch {
        setError('Metadata må være gyldig JSON-objekt.');
        return;
      }
    }

    const parsedTags = tagsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);
    try {
      const payload = {
        name: trimmedName,
        domain,
        category: category.trim() || null,
        default_quantity: numQty,
        default_unit: defaultUnit.trim() || 'pcs',
        default_tags: parsedTags,
        default_metadata: parsedMeta,
        preferred_container_id: preferredContainerId || null,
      };
      if (editingTemplate) {
        await updateItemTemplate(spaceId, editingTemplate.id, payload);
        onShowToast?.(`Mal "${trimmedName}" oppdatert.`, 'success');
      } else {
        await createItemTemplate(spaceId, payload);
        onShowToast?.(`Mal "${trimmedName}" opprettet.`, 'success');
      }
      setShowForm(false);
      setEditingTemplate(null);
      await loadTemplates();
      await onTemplatesChanged?.();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke lagre mal');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (tpl: ItemTemplate) => {
    if (!canWrite || submittingRef.current) return;
    submittingRef.current = true;
    try {
      await deleteItemTemplate(spaceId, tpl.id);
      onShowToast?.(`Mal "${tpl.name}" slettet.`, 'success');
      await loadTemplates();
      await onTemplatesChanged?.();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke slette mal');
    } finally {
      submittingRef.current = false;
    }
  };

  const handleSeed = async () => {
    if (!canWrite || isSeeding) return;
    setIsSeeding(true);
    setError(null);
    try {
      const res = await seedItemTemplates(spaceId);
      setTemplates(res.templates);
      onShowToast?.(
        `Startmaler synkronisert: ${res.created_count} nye, ${res.skipped_count} fantes allerede.`,
        'success'
      );
      await onTemplatesChanged?.();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke seede standardmaler');
    } finally {
      setIsSeeding(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="item-templates-modal-title"
      data-testid="item-templates-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[1px] p-4"
      onClick={() => {
        if (!submittingRef.current) onClose();
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-2xl max-h-[90vh] flex flex-col rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-50 dark:bg-indigo-950/60 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
              <Layers className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="item-templates-modal-title"
                className="text-sm font-bold text-slate-900 dark:text-slate-100"
              >
                Gjenstandsmaler &amp; Blueprints ({templates.length})
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                1-klikks utfylling av enhet, tags, metadata og standardplassering · Dobbeltklikk for å redigere
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {canWrite && (
              <button
                type="button"
                onClick={handleSeed}
                disabled={isSeeding}
                data-testid="seed-item-templates-btn"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-200 dark:border-indigo-800 bg-indigo-50 dark:bg-indigo-950/50 hover:bg-indigo-100 dark:hover:bg-indigo-900/60 text-indigo-700 dark:text-indigo-300 text-xs font-semibold disabled:opacity-50 transition-colors"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>{isSeeding ? 'Seeder...' : 'Seed standardmaler'}</span>
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Lukk"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {error && (
            <div
              role="alert"
              className="px-3 py-2 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300"
            >
              {error}
            </div>
          )}

          {/* UX-1 Quick Capture Bar */}
          {canWrite && !showForm && (
            <form onSubmit={handleQuickCreate} className="flex items-center gap-2">
              <input
                ref={quickInputRef}
                type="text"
                value={quickName}
                onChange={(e) => setQuickName(e.target.value)}
                data-testid="template-quick-input"
                placeholder="Ny mal (f.eks. IKEA SAMLA 45L) — trykk Enter..."
                className="flex-1 px-3 py-2 text-sm rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
              />
              <button
                type="submit"
                disabled={isSubmitting || !quickName.trim()}
                data-testid="template-quick-submit"
                className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-40 transition-colors"
              >
                <Plus className="w-4 h-4" />
                <span>Opprett</span>
              </button>
              <button
                type="button"
                onClick={() => openCreateDetails(quickName.trim())}
                data-testid="template-open-details-btn"
                className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-semibold transition-colors"
              >
                <SlidersHorizontal className="w-3.5 h-3.5" />
                <span>+ Detaljer</span>
              </button>
            </form>
          )}

          {/* Detailed Create/Edit Form */}
          {showForm && (
            <form
              onSubmit={handleSaveDetails}
              data-testid="template-details-form"
              className="p-4 rounded-xl border border-indigo-200 dark:border-indigo-800/70 bg-indigo-50/40 dark:bg-indigo-950/20 space-y-3.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-indigo-700 dark:text-indigo-300">
                  {editingTemplate ? `Rediger mal: ${editingTemplate.name}` : 'Ny detaljert mal'}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setShowForm(false);
                    setEditingTemplate(null);
                  }}
                  className="text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
                >
                  Avbryt
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="sm:col-span-2">
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Malnavn *
                  </label>
                  <input
                    ref={formNameRef}
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    data-testid="template-form-name"
                    placeholder="F.eks. ThinkPad X220"
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Domene
                  </label>
                  <select
                    value={domain}
                    onChange={(e) => setDomain(e.target.value as TemplateDomain)}
                    data-testid="template-form-domain"
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  >
                    <option value="ASSET">Eiendel (ASSET)</option>
                    <option value="CONSUMABLE">Forbruk (CONSUMABLE)</option>
                    <option value="FOOD">Matvare (FOOD)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Standardantall
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={defaultQty}
                    onChange={(e) => setDefaultQty(e.target.value)}
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Enhet
                  </label>
                  <input
                    type="text"
                    value={defaultUnit}
                    onChange={(e) => setDefaultUnit(e.target.value)}
                    placeholder="pcs, l, kg..."
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div className="col-span-2">
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Kategori
                  </label>
                  <input
                    type="text"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="F.eks. Oppbevaring, Verktøy"
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Standardtags (kommaseparert)
                  </label>
                  <input
                    type="text"
                    value={tagsInput}
                    onChange={(e) => setTagsInput(e.target.value)}
                    placeholder="boks, oppbevaring"
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Standardplassering (valgfritt)
                  </label>
                  <select
                    value={preferredContainerId}
                    onChange={(e) => setPreferredContainerId(e.target.value)}
                    className="w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  >
                    <option value="">Ingen fast standardplassering</option>
                    {allContainers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {buildContainerBreadcrumb(c.id, allContainers)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <StructuredMetadataEditor
                metadataJson={metadataJson}
                onChangeMetadataJson={setMetadataJson}
                idPrefix="tpl-meta"
              />

              <div className="flex justify-end gap-2 pt-2 border-t border-indigo-200/70 dark:border-indigo-800/50">
                <button
                  type="button"
                  onClick={() => {
                    setShowForm(false);
                    setEditingTemplate(null);
                  }}
                  className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
                >
                  Avbryt
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  data-testid="template-form-submit"
                  className="inline-flex items-center gap-1.5 px-4 py-1.5 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-50"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>{isSubmitting ? 'Lagrer...' : 'Lagre mal'}</span>
                </button>
              </div>
            </form>
          )}

          {/* Templates List */}
          {isLoading ? (
            <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
              Laster gjenstandsmaler...
            </div>
          ) : templates.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center space-y-2">
              <Layers className="w-8 h-8 text-slate-300 dark:text-slate-600 mx-auto" />
              <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">
                Ingen maler opprettet ennå
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Opprett din første mal øverst eller klikk «Seed standardmaler» for praktiske startmaler.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {templates.map((tpl) => {
                const badge = DOMAIN_BADGE[tpl.domain] || DOMAIN_BADGE.ASSET;
                return (
                  <div
                    key={tpl.id}
                    data-testid={`template-row-${tpl.id}`}
                    onDoubleClick={() => {
                      if (canWrite) openEditDetails(tpl);
                    }}
                    className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/40 hover:border-indigo-300 dark:hover:border-indigo-700 flex items-center justify-between gap-3 transition-colors"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {tpl.name}
                        </span>
                        <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${badge.cls}`}>
                          {badge.label}
                        </span>
                        <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300">
                          {tpl.default_quantity} {tpl.default_unit}
                        </span>
                        {tpl.category && (
                          <span className="text-[11px] text-slate-500 dark:text-slate-400">
                            {tpl.category}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-2 flex-wrap text-[11px] text-slate-500 dark:text-slate-400">
                        {tpl.default_tags?.map((t) => (
                          <span
                            key={t}
                            className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-700"
                          >
                            <Tag className="w-2.5 h-2.5 opacity-60" />
                            {t}
                          </span>
                        ))}
                        {tpl.preferred_container_path && (
                          <span className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400">
                            <MapPin className="w-3 h-3" />
                            {tpl.preferred_container_path}
                          </span>
                        )}
                      </div>
                    </div>

                    {canWrite && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            openEditDetails(tpl);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          data-testid={`template-edit-${tpl.id}`}
                          aria-label={`Rediger ${tpl.name}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          <span>Rediger</span>
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleDelete(tpl);
                          }}
                          onDoubleClick={(e) => e.stopPropagation()}
                          data-testid={`template-delete-${tpl.id}`}
                          aria-label={`Slett ${tpl.name}`}
                          className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-rose-50 dark:hover:bg-rose-950/60 hover:border-rose-300 text-slate-500 hover:text-rose-600 dark:hover:text-rose-400 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
