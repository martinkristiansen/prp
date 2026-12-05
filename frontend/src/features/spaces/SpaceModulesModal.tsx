import React, { useEffect, useState } from 'react';
import { Boxes, CheckSquare, Plug, ShoppingCart, Sliders, Utensils, X } from 'lucide-react';
import { fetchSpaceModules, updateSpaceModule } from '../../api/spaces';
import { ModalShell } from '../../components/ui/ModalShell';
import { useI18n } from '../../i18n/I18nContext';
import type { SpaceModuleKey, SpaceModuleState } from '../../types/identity';

interface SpaceModulesModalProps {
  isOpen: boolean;
  spaceId: string;
  canAdmin: boolean;
  onClose: () => void;
  onModulesChanged: (enabledModules: SpaceModuleKey[]) => void;
}

const MODULE_ORDER: SpaceModuleKey[] = [
  'inventory',
  'tasks',
  'procurement',
  'food',
  'integrations',
];

const MODULE_ICONS: Record<SpaceModuleKey, React.ReactNode> = {
  inventory: <Boxes className="w-4 h-4 text-sky-600 dark:text-sky-400" />,
  tasks: <CheckSquare className="w-4 h-4 text-amber-600 dark:text-amber-400" />,
  procurement: <ShoppingCart className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />,
  food: <Utensils className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />,
  integrations: <Plug className="w-4 h-4 text-purple-600 dark:text-purple-400" />,
};

export const SpaceModulesModal: React.FC<SpaceModulesModalProps> = ({
  isOpen,
  spaceId,
  canAdmin,
  onClose,
  onModulesChanged,
}) => {
  const { t } = useI18n();
  const [modules, setModules] = useState<SpaceModuleState[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingKey, setSavingKey] = useState<SpaceModuleKey | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    setLoading(true);
    setError(null);
    fetchSpaceModules(spaceId)
      .then((res) => {
        if (!active) return;
        const byKey = new Map(res.modules.map((m) => [m.module_key, m]));
        const ordered = MODULE_ORDER.map(
          (key) =>
            byKey.get(key) || {
              module_key: key,
              enabled: true,
              config_json: {},
              updated_at: null,
            }
        );
        setModules(ordered);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Failed to load modules');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isOpen, spaceId]);

  const handleToggle = async (mod: SpaceModuleState) => {
    if (!canAdmin || savingKey) return;
    const nextEnabled = !mod.enabled;
    setSavingKey(mod.module_key);
    setError(null);
    try {
      const updated = await updateSpaceModule(spaceId, mod.module_key, nextEnabled);
      const nextList = modules.map((m) => (m.module_key === updated.module_key ? updated : m));
      setModules(nextList);
      onModulesChanged(nextList.filter((m) => m.enabled).map((m) => m.module_key));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update module');
    } finally {
      setSavingKey(null);
    }
  };

  return (
    <ModalShell
      isOpen={isOpen}
      onClose={onClose}
      ariaLabelledBy="space-modules-modal-title"
      testId="space-modules-modal"
      maxWidthClass="max-w-lg"
    >
      <div className="px-5 py-4 border-b border-slate-100 dark:border-slate-800 flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="p-2 rounded-lg bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-100 dark:border-indigo-900 shrink-0">
            <Sliders className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
          </div>
          <div>
            <h2
              id="space-modules-modal-title"
              className="text-base font-bold text-slate-900 dark:text-slate-100"
            >
              {t.modules.modalTitle}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {t.modules.modalSubtitle}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={t.common.close}
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="p-5 space-y-4">
        {!canAdmin && (
          <div className="text-xs px-3 py-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 text-amber-800 dark:text-amber-200">
            {t.modules.ownerOnlyHint}
          </div>
        )}

        {error && (
          <div className="text-xs px-3 py-2 rounded-lg bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800/50 text-red-700 dark:text-red-300">
            {error}
          </div>
        )}

        {loading ? (
          <div className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
            {t.common.loading}
          </div>
        ) : (
          <div className="space-y-2.5">
            {modules.map((mod) => {
              const isSaving = savingKey === mod.module_key;
              return (
                <div
                  key={mod.module_key}
                  data-testid={`space-module-row-${mod.module_key}`}
                  className="flex items-center justify-between gap-3 p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/50"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="mt-0.5 p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shrink-0">
                      {MODULE_ICONS[mod.module_key]}
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {t.modules.names[mod.module_key]}
                      </div>
                      <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                        {t.modules.descriptions[mod.module_key]}
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={mod.enabled}
                    data-testid={`space-module-toggle-${mod.module_key}`}
                    disabled={!canAdmin || isSaving}
                    onClick={() => handleToggle(mod)}
                    className={`shrink-0 px-3 py-1.5 rounded-full text-xs font-semibold transition-colors ${
                      mod.enabled
                        ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                        : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-300 dark:hover:bg-slate-600'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                  >
                    {isSaving
                      ? t.modules.saving
                      : mod.enabled
                        ? t.modules.enabledLabel
                        : t.modules.disabledLabel}
                  </button>
                </div>
              );
            })}
          </div>
        )}

        <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1">
          {t.modules.coreNote}
        </p>

        <div className="flex justify-end pt-2 border-t border-slate-100 dark:border-slate-800">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700"
          >
            {t.common.close}
          </button>
        </div>
      </div>
    </ModalShell>
  );
};
