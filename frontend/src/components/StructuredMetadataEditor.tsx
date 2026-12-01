import React, { useState } from 'react';
import {
  Code,
  Sliders,
  Plus,
  Trash2,
  ExternalLink,
  Calendar,
  Ruler,
  Tag as TagIcon,
} from 'lucide-react';
import { ITEM_ICON_CATALOG } from '../utils/itemIcons';

interface StructuredMetadataEditorProps {
  metadataJson: string;
  onChangeMetadataJson: (jsonString: string) => void;
  idPrefix?: string;
}

const KNOWN_STRUCTURED_KEYS = new Set([
  'brand',
  'model',
  'serial',
  'icon',
  'doc_url',
  'doc_title',
  'warranty_until',
  'next_service_date',
  'expiry_date',
  'expiry_kind',
  'dimensions_mm',
  'mass_g',
  'restock_threshold',
  'opened',
  'opened_at',
  'estimated_percent',
  'allergens',
  'allergens_verified',
  'ingredient_key',
  'food_category',
  'perishable',
]);

function safeParseObject(raw: string): Record<string, any> | null {
  if (!raw || !raw.trim()) return {};
  try {
    const parsed = JSON.parse(raw.trim());
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

export const StructuredMetadataEditor: React.FC<StructuredMetadataEditorProps> = ({
  metadataJson,
  onChangeMetadataJson,
  idPrefix = 'meta',
}) => {
  const [mode, setMode] = useState<'structured' | 'json'>('structured');
  const [newCustomKey, setNewCustomKey] = useState('');
  const [newCustomVal, setNewCustomVal] = useState('');

  const parsedObj = safeParseObject(metadataJson);
  const isInvalidJson = parsedObj === null;
  const activeObj: Record<string, any> = parsedObj || {};

  const updateField = (key: string, value: any) => {
    const base = safeParseObject(metadataJson) || {};
    const next = { ...base };
    if (value === '' || value === null || value === undefined) {
      delete next[key];
    } else {
      next[key] = value;
    }
    if (Object.keys(next).length === 0) {
      onChangeMetadataJson('');
    } else {
      onChangeMetadataJson(JSON.stringify(next));
    }
  };

  const handleAddCustomPair = () => {
    const k = newCustomKey.trim();
    if (!k) return;
    updateField(k, newCustomVal.trim());
    setNewCustomKey('');
    setNewCustomVal('');
  };

  const extraEntries = Object.entries(activeObj).filter(
    ([k]) => !KNOWN_STRUCTURED_KEYS.has(k)
  );

  return (
    <div className="space-y-3 pt-1">
      {/* Mode Header & Switcher */}
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
          <Sliders className="w-3.5 h-3.5 text-indigo-500" />
          Progressive Enrichment &amp; Details
        </span>

        <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setMode('structured')}
            data-testid={`${idPrefix}-mode-structured`}
            className={`px-2 py-0.5 rounded-md font-medium transition-colors ${
              mode === 'structured' && !isInvalidJson
                ? 'bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-2xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            Structured Fields
          </button>
          <button
            type="button"
            onClick={() => setMode('json')}
            data-testid={`${idPrefix}-mode-json`}
            className={`px-2 py-0.5 rounded-md font-medium flex items-center gap-1 transition-colors ${
              mode === 'json' || isInvalidJson
                ? 'bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-2xs'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Code className="w-3 h-3" />
            Raw JSON
          </button>
        </div>
      </div>

      {mode === 'json' || isInvalidJson ? (
        <div>
          <label
            htmlFor={`${idPrefix}-metadata`}
            className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1"
          >
            Custom Metadata (JSON format)
          </label>
          <textarea
            id={`${idPrefix}-metadata`}
            data-testid={`${idPrefix}-raw-json-textarea`}
            rows={3}
            value={metadataJson}
            onChange={(e) => onChangeMetadataJson(e.target.value)}
            placeholder='{"brand": "Fluke", "model": "115", "doc_url": "https://..."}'
            className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 font-mono text-xs transition-all resize-none"
          />
          {isInvalidJson && (
            <p className="text-[11px] text-amber-600 dark:text-amber-400 mt-1">
              Fix JSON syntax above to switch back to Structured Fields.
            </p>
          )}
        </div>
      ) : (
        <div
          className="space-y-3 bg-slate-50/70 dark:bg-slate-800/40 p-3 rounded-lg border border-slate-200/80 dark:border-slate-700/80"
          data-testid={`${idPrefix}-structured-panel`}
        >
          {/* Row 1: Category Icon Override + Brand + Model */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label
                htmlFor={`${idPrefix}-icon`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Icon (FR-04)
              </label>
              <select
                id={`${idPrefix}-icon`}
                value={activeObj.icon || ''}
                onChange={(e) => updateField('icon', e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              >
                <option value="">Auto (from tags/name)</option>
                {ITEM_ICON_CATALOG.map((cat) => (
                  <option key={cat.key} value={cat.key}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-brand`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Brand / Make
              </label>
              <input
                id={`${idPrefix}-brand`}
                type="text"
                value={activeObj.brand || ''}
                onChange={(e) => updateField('brand', e.target.value)}
                placeholder="e.g. Fluke, DeWalt"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-model`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Model
              </label>
              <input
                id={`${idPrefix}-model`}
                type="text"
                value={activeObj.model || ''}
                onChange={(e) => updateField('model', e.target.value)}
                placeholder="e.g. 115, X220"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          {/* Row 2: Serial + Warranty/Expiry Date (FR-01) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label
                htmlFor={`${idPrefix}-serial`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Serial / Asset Number
              </label>
              <input
                id={`${idPrefix}-serial`}
                type="text"
                value={activeObj.serial || ''}
                onChange={(e) => updateField('serial', e.target.value)}
                placeholder="e.g. SN-98210"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-warranty`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1"
              >
                <Calendar className="w-3 h-3 text-slate-400" />
                Warranty Until
              </label>
              <input
                id={`${idPrefix}-warranty`}
                type="date"
                value={activeObj.warranty_until || ''}
                onChange={(e) => updateField('warranty_until', e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          {/* Row 2b: Lifecycle Service & Expiry Dates (PRP-CAP-020 / EPIC 4) */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label
                htmlFor={`${idPrefix}-next-service`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1"
              >
                <Calendar className="w-3 h-3 text-amber-500" />
                Next Service Date
              </label>
              <input
                id={`${idPrefix}-next-service`}
                data-testid={`${idPrefix}-next-service-date`}
                type="date"
                value={activeObj.next_service_date || ''}
                onChange={(e) => updateField('next_service_date', e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-expiry-date`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1"
              >
                <Calendar className="w-3 h-3 text-rose-500" />
                Expiry / Best Before Date
              </label>
              <input
                id={`${idPrefix}-expiry-date`}
                data-testid={`${idPrefix}-expiry-date`}
                type="date"
                value={activeObj.expiry_date || ''}
                onChange={(e) => updateField('expiry_date', e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-expiry-kind`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Expiry Type
              </label>
              <select
                id={`${idPrefix}-expiry-kind`}
                value={activeObj.expiry_kind || 'BEST_BEFORE'}
                onChange={(e) => updateField('expiry_kind', e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              >
                <option value="BEST_BEFORE">Best before (Best før)</option>
                <option value="USE_BY">Use by (Siste forbruk)</option>
              </select>
            </div>
          </div>

          {/* Row 2c: Food Allergens & Opened Status */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div className="sm:col-span-2">
              <label
                htmlFor={`${idPrefix}-allergens`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Allergens (Comma separated)
              </label>
              <input
                id={`${idPrefix}-allergens`}
                type="text"
                value={Array.isArray(activeObj.allergens) ? activeObj.allergens.join(', ') : ''}
                onChange={(e) => {
                  const list = e.target.value
                    .split(',')
                    .map((s) => s.trim().toLowerCase())
                    .filter(Boolean);
                  updateField('allergens', list.length > 0 ? list : '');
                }}
                placeholder="e.g. melk, egg, gluten"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div className="flex flex-col justify-end gap-1 pb-0.5 text-[11px] text-slate-600 dark:text-slate-300">
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={Boolean(activeObj.allergens_verified)}
                  onChange={(e) => updateField('allergens_verified', e.target.checked ? true : '')}
                  className="rounded border-slate-300 text-emerald-600"
                />
                <span>Allergens verified</span>
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={Boolean(activeObj.opened)}
                  onChange={(e) => updateField('opened', e.target.checked ? true : '')}
                  className="rounded border-slate-300 text-amber-600"
                />
                <span>Opened package</span>
              </label>
            </div>
          </div>

          {/* Row 3: Documentation / Manual / KCS Link (FR-05 Phase A) */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div className="sm:col-span-2">
              <label
                htmlFor={`${idPrefix}-doc-url`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1"
              >
                <ExternalLink className="w-3 h-3 text-indigo-500" />
                Manual / Datasheet / KCS URL (FR-05)
              </label>
              <input
                id={`${idPrefix}-doc-url`}
                type="url"
                value={activeObj.doc_url || ''}
                onChange={(e) => updateField('doc_url', e.target.value)}
                placeholder="https://manuals.example.com/fluke-115.pdf"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-doc-title`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Link Label (Optional)
              </label>
              <input
                id={`${idPrefix}-doc-title`}
                type="text"
                value={activeObj.doc_title || ''}
                onChange={(e) => updateField('doc_title', e.target.value)}
                placeholder="e.g. Pinout / Manual"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          {/* Row 4: Optional Physical Dimensions, Weight & Restock Threshold */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label
                htmlFor={`${idPrefix}-dimensions`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1"
              >
                <Ruler className="w-3 h-3 text-slate-400" />
                Dimensions (mm, W×H×D)
              </label>
              <input
                id={`${idPrefix}-dimensions`}
                type="text"
                value={activeObj.dimensions_mm || ''}
                onChange={(e) => updateField('dimensions_mm', e.target.value)}
                placeholder="e.g. 390x280x140"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500 font-mono"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-mass`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Weight / Mass (g)
              </label>
              <input
                id={`${idPrefix}-mass`}
                type="number"
                min="0"
                step="any"
                value={activeObj.mass_g ?? ''}
                onChange={(e) =>
                  updateField(
                    'mass_g',
                    e.target.value === '' ? '' : Number(e.target.value)
                  )
                }
                placeholder="e.g. 550"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div>
              <label
                htmlFor={`${idPrefix}-restock-threshold`}
                className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
              >
                Restock Threshold
              </label>
              <input
                id={`${idPrefix}-restock-threshold`}
                data-testid={`${idPrefix}-restock-threshold`}
                type="number"
                min="0"
                step="any"
                value={activeObj.restock_threshold ?? ''}
                onChange={(e) =>
                  updateField(
                    'restock_threshold',
                    e.target.value === '' ? '' : Number(e.target.value)
                  )
                }
                placeholder="e.g. 1"
                className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          {/* Preserved Extra / Custom Attributes */}
          {extraEntries.length > 0 && (
            <div className="pt-1 border-t border-slate-200/70 dark:border-slate-700/70 space-y-1.5">
              <span className="block text-[10px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                Additional Attributes
              </span>
              <div className="flex flex-wrap gap-1.5">
                {extraEntries.map(([k, v]) => (
                  <span
                    key={k}
                    className="inline-flex items-center gap-1.5 text-[11px] font-mono px-2 py-0.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                  >
                    <TagIcon className="w-2.5 h-2.5 text-slate-400" />
                    <span>
                      {k}: <strong>{String(v)}</strong>
                    </span>
                    <button
                      type="button"
                      onClick={() => updateField(k, '')}
                      title={`Remove ${k}`}
                      className="text-slate-400 hover:text-rose-600 dark:hover:text-rose-400"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Add Custom Key-Value Pair */}
          <div className="pt-1.5 border-t border-slate-200/70 dark:border-slate-700/70 flex items-center gap-2">
            <input
              type="text"
              value={newCustomKey}
              onChange={(e) => setNewCustomKey(e.target.value)}
              placeholder="Custom key (e.g. calibrated)"
              aria-label="Custom attribute key"
              className="w-1/3 px-2 py-1 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 border border-slate-300 dark:border-slate-700 rounded-md focus:outline-none focus:border-indigo-500 font-mono"
            />
            <input
              type="text"
              value={newCustomVal}
              onChange={(e) => setNewCustomVal(e.target.value)}
              placeholder="Value (e.g. 2026-10-01)"
              aria-label="Custom attribute value"
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  handleAddCustomPair();
                }
              }}
              className="flex-1 px-2 py-1 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 border border-slate-300 dark:border-slate-700 rounded-md focus:outline-none focus:border-indigo-500"
            />
            <button
              type="button"
              onClick={handleAddCustomPair}
              disabled={!newCustomKey.trim()}
              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-md bg-slate-200/80 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 text-slate-700 dark:text-slate-200 disabled:opacity-40 transition-colors shrink-0"
            >
              <Plus className="w-3 h-3" />
              Add Field
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
