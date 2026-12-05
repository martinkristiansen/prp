import React from 'react';
import { Package, Plus, Trash2 } from 'lucide-react';
import type {
  ItemSearchResult,
  ItemTemplate,
  TaskResourceRequirementInputPayload,
} from '../../types/domain';

interface TaskDefInventorySectionProps {
  containerId: string;
  assetId: string;
  containerOptions: Array<{ id: string; label: string }>;
  items: ItemSearchResult[];
  templates: ItemTemplate[];
  itemNameById: Map<string, ItemSearchResult>;
  templateById: Map<string, ItemTemplate>;
  resourceReqs: TaskResourceRequirementInputPayload[];
  newResourceTarget: string;
  newResourceQty: string;
  newResourceUnit: string;
  newResourceConsumable: boolean;
  onChangeContainerId: (val: string) => void;
  onChangeAssetId: (val: string) => void;
  onRemoveResourceReq: (idx: number) => void;
  onChangeNewResourceTarget: (val: string) => void;
  onChangeNewResourceQty: (val: string) => void;
  onChangeNewResourceUnit: (val: string) => void;
  onChangeNewResourceConsumable: (val: boolean) => void;
  onAddResourceReq: () => void;
}

export const TaskDefInventorySection: React.FC<TaskDefInventorySectionProps> = ({
  containerId,
  assetId,
  containerOptions,
  items,
  templates,
  itemNameById,
  templateById,
  resourceReqs,
  newResourceTarget,
  newResourceQty,
  newResourceUnit,
  newResourceConsumable,
  onChangeContainerId,
  onChangeAssetId,
  onRemoveResourceReq,
  onChangeNewResourceTarget,
  onChangeNewResourceQty,
  onChangeNewResourceUnit,
  onChangeNewResourceConsumable,
  onAddResourceReq,
}) => {
  return (
    <div className="space-y-3 border-t border-slate-200 dark:border-slate-800 pt-4">
      <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200">
        <Package className="w-4 h-4 text-sky-600 dark:text-sky-400" />
        Kobling til Lager &amp; Eiendeler
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label
            htmlFor="task-def-container"
            className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
          >
            Rom / Plassering (Container)
          </label>
          <select
            id="task-def-container"
            value={containerId}
            onChange={(e) => onChangeContainerId(e.target.value)}
            className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
          >
            <option value="">Ingen valgt plassering</option>
            {containerOptions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="task-def-asset"
            className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
          >
            Knyttet utstyr / gjenstand (Asset)
          </label>
          <select
            id="task-def-asset"
            value={assetId}
            onChange={(e) => onChangeAssetId(e.target.value)}
            className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
          >
            <option value="">Ingen spesifikk eiendel</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.name} ({it.container_name})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-800/40 space-y-2">
        <div className="text-xs font-bold text-slate-700 dark:text-slate-200">
          Tilknyttede ressurser / forbruksmateriell ({resourceReqs.length})
        </div>

        {resourceReqs.length > 0 && (
          <div className="space-y-1.5">
            {resourceReqs.map((req, idx) => {
              const matched = req.resource_id ? itemNameById.get(req.resource_id) : undefined;
              const matchedTpl = req.template_id ? templateById.get(req.template_id) : undefined;
              const label =
                matched?.name ||
                matchedTpl?.name ||
                req.ingredient_key ||
                req.resource_id ||
                req.template_id ||
                'Ressurs';
              const unitLabel = req.unit || matched?.unit || matchedTpl?.default_unit || 'stk';
              const reqKey = req.resource_id || req.template_id || req.ingredient_key || String(idx);
              return (
                <div
                  key={reqKey}
                  className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
                >
                  <div className="min-w-0 truncate">
                    <span className="font-semibold text-slate-800 dark:text-slate-100">
                      {label}
                    </span>{' '}
                    {req.template_id && (
                      <span className="text-[10px] font-semibold px-1 py-0.5 rounded bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 mr-1">
                        FEFO/Mal
                      </span>
                    )}
                    <span className="text-slate-500">
                      • {req.quantity_needed} {unitLabel}
                    </span>{' '}
                    <span
                      className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                        req.is_consumable
                          ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                          : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                      }`}
                    >
                      {req.is_consumable ? 'Auto-trekk forbruk' : 'Gjenbruk / Verktøy'}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => onRemoveResourceReq(idx)}
                    className="p-1 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/50 rounded"
                    title="Fjern ressurskobling"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={newResourceTarget}
            onChange={(e) => {
              const val = e.target.value;
              onChangeNewResourceTarget(val);
              if (val.startsWith('tpl:')) {
                const t = templateById.get(val.slice(4));
                if (t) onChangeNewResourceUnit(t.default_unit || '');
              } else if (val.startsWith('item:')) {
                const it = itemNameById.get(val.slice(5));
                if (it) onChangeNewResourceUnit(it.unit || '');
              }
            }}
            className="flex-1 min-w-[160px] px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
          >
            <option value="">Velg vare eller mal (FEFO)...</option>
            {templates.length > 0 && (
              <optgroup label="Gjenbrukbare maler (FEFO på tvers av lotter)">
                {templates.map((tpl) => (
                  <option key={`tpl-${tpl.id}`} value={`tpl:${tpl.id}`}>
                    [Mal] {tpl.name} ({tpl.default_unit})
                  </option>
                ))}
              </optgroup>
            )}
            <optgroup label="Spesifikke varer fra lager">
              {items.map((it) => (
                <option key={it.id} value={`item:${it.id}`}>
                  {it.name} ({it.quantity} {it.unit} i {it.container_name})
                </option>
              ))}
            </optgroup>
          </select>
          <input
            type="number"
            step="any"
            min={0}
            value={newResourceQty}
            onChange={(e) => onChangeNewResourceQty(e.target.value)}
            placeholder="Antall"
            className="w-20 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
          />
          <input
            type="text"
            value={newResourceUnit}
            onChange={(e) => onChangeNewResourceUnit(e.target.value)}
            placeholder="Enhet"
            className="w-16 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
          />
          <label className="inline-flex items-center gap-1 text-[11px] text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={newResourceConsumable}
              onChange={(e) => onChangeNewResourceConsumable(e.target.checked)}
              className="rounded border-slate-300 text-blue-600"
            />
            Forbruk
          </label>
          <button
            type="button"
            disabled={!newResourceTarget}
            onClick={onAddResourceReq}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40 text-slate-700 dark:text-slate-200"
          >
            <Plus className="w-3.5 h-3.5" />
            Koble
          </button>
        </div>
      </div>
    </div>
  );
};
