import React, { useEffect, useRef, useState } from 'react';
import { Plus, SlidersHorizontal, Utensils } from 'lucide-react';
import { createItem } from '../../api/containers';
import { useI18n } from '../../i18n/I18nContext';
import type { Container, ItemTemplate, PrecisionLevel } from '../../types/domain';

interface FoodQuickCaptureBarProps {
  spaceId: string;
  kitchenContainers: Container[];
  foodTemplates: ItemTemplate[];
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onCaptured: () => Promise<void>;
}

export const FoodQuickCaptureBar: React.FC<FoodQuickCaptureBarProps> = ({
  spaceId,
  kitchenContainers,
  foodTemplates,
  onShowToast,
  onCaptured,
}) => {
  const { t } = useI18n();
  const [quickName, setQuickName] = useState('');
  const [quickContainerId, setQuickContainerId] = useState('');
  const [quickTemplateId, setQuickTemplateId] = useState('');
  const [showQuickDetails, setShowQuickDetails] = useState(false);
  const [quickQty, setQuickQty] = useState('1');
  const [quickUnit, setQuickUnit] = useState('stk');
  const [quickExpiryDate, setQuickExpiryDate] = useState('');
  const [quickExpiryKind, setQuickExpiryKind] = useState<'BEST_BEFORE' | 'USE_BY'>('BEST_BEFORE');
  const [quickPrecision, setQuickPrecision] = useState<PrecisionLevel>('CONFIRMED');
  const [quickEstimatedPct, setQuickEstimatedPct] = useState('100');
  const [quickOpened, setQuickOpened] = useState(false);
  const [quickAllergens, setQuickAllergens] = useState('');
  const [isQuickSubmitting, setIsQuickSubmitting] = useState(false);

  const quickInputRef = useRef<HTMLInputElement | null>(null);
  const quickSubmitRef = useRef(false);

  useEffect(() => {
    if (kitchenContainers.length === 0) return;
    if (!kitchenContainers.some((c) => c.id === quickContainerId)) {
      const fridge = kitchenContainers.find((c) => c.name.trim().toLowerCase() === 'kjøleskap');
      setQuickContainerId((fridge || kitchenContainers[0]).id);
    }
  }, [kitchenContainers, quickContainerId]);

  const applyFoodTemplate = (tplId: string) => {
    setQuickTemplateId(tplId);
    if (!tplId) return;
    const tpl = foodTemplates.find((ft) => ft.id === tplId);
    if (!tpl) return;
    if (!quickName.trim()) setQuickName(tpl.name);
    setQuickQty(String(tpl.default_quantity ?? 1));
    setQuickUnit(tpl.default_unit || 'stk');
    const meta = tpl.default_metadata || {};
    if (Array.isArray(meta.allergens)) {
      setQuickAllergens(meta.allergens.join(', '));
    }
    if (
      tpl.preferred_container_id &&
      kitchenContainers.some((c) => c.id === tpl.preferred_container_id)
    ) {
      setQuickContainerId(tpl.preferred_container_id);
    }
  };

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    if (quickSubmitRef.current) return;
    const trimmedName = quickName.trim();
    if (!trimmedName) {
      quickInputRef.current?.focus();
      return;
    }
    if (!quickContainerId) {
      onShowToast('Velg eller klargjør en kjøkkenplassering først.', 'error');
      return;
    }

    const tpl = quickTemplateId ? foodTemplates.find((ft) => ft.id === quickTemplateId) : undefined;
    const parsedAllergens = quickAllergens
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);

    const metadata: Record<string, any> = {
      ...(tpl?.default_metadata || {}),
      ingredient_key: (tpl?.default_metadata?.ingredient_key || trimmedName).toLowerCase(),
      perishable: tpl?.default_metadata?.perishable ?? true,
    };
    if (quickExpiryDate.trim()) {
      metadata.expiry_date = quickExpiryDate.trim();
      metadata.expiry_kind = quickExpiryKind;
    }
    if (quickOpened) {
      metadata.opened = true;
      metadata.opened_at = new Date().toISOString().slice(0, 10);
    }
    if (quickPrecision === 'ESTIMATED') {
      const pct = Number(quickEstimatedPct);
      if (Number.isFinite(pct) && pct >= 0 && pct <= 100) {
        metadata.estimated_percent = Math.round(pct);
      }
    }
    if (parsedAllergens.length > 0) {
      metadata.allergens = parsedAllergens;
    }

    const qtyNum = Number(quickQty);
    quickSubmitRef.current = true;
    setIsQuickSubmitting(true);
    try {
      await createItem(spaceId, quickContainerId, {
        name: trimmedName,
        domain: 'FOOD',
        template_id: quickTemplateId || undefined,
        precision_level: quickPrecision,
        quantity: Number.isFinite(qtyNum) && qtyNum >= 0 ? qtyNum : 1,
        unit: quickUnit.trim() || 'stk',
        status: 'AVAILABLE',
        tags: tpl?.default_tags?.length ? tpl.default_tags : ['mat'],
        item_metadata: metadata,
      });
      onShowToast(`La til "${trimmedName}" i matbeholdningen.`, 'success');
      setQuickName('');
      setQuickTemplateId('');
      setQuickExpiryDate('');
      setQuickOpened(false);
      setQuickAllergens('');
      setQuickPrecision('CONFIRMED');
      setQuickQty('1');
      await onCaptured();
      requestAnimationFrame(() => quickInputRef.current?.focus());
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke registrere matvare', 'error');
    } finally {
      quickSubmitRef.current = false;
      setIsQuickSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleQuickCapture} className="space-y-2.5">
      <div className="flex flex-wrap gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Utensils className="w-4 h-4 text-lime-600 dark:text-lime-400 absolute left-3 top-2.5" />
          <input
            ref={quickInputRef}
            type="text"
            value={quickName}
            onChange={(e) => setQuickName(e.target.value)}
            data-testid="food-quick-capture-input"
            placeholder={t.food.quickPlaceholder}
            className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
          />
        </div>

        <select
          aria-label="Kjøkkenplassering"
          data-testid="food-quick-container-select"
          value={quickContainerId}
          onChange={(e) => setQuickContainerId(e.target.value)}
          className="px-2.5 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
        >
          {kitchenContainers.length === 0 ? (
            <option value="">{t.inventory.noContainerSelected}</option>
          ) : (
            kitchenContainers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))
          )}
        </select>

        {foodTemplates.length > 0 && (
          <select
            aria-label={t.food.templatesBtn}
            data-testid="food-quick-template-select"
            value={quickTemplateId}
            onChange={(e) => applyFoodTemplate(e.target.value)}
            className="px-2.5 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
          >
            <option value="">{t.food.templatesBtn}...</option>
            {foodTemplates.map((tpl) => (
              <option key={tpl.id} value={tpl.id}>
                {tpl.name} ({tpl.default_quantity} {tpl.default_unit})
              </option>
            ))}
          </select>
        )}

        <button
          type="button"
          onClick={() => setShowQuickDetails((p) => !p)}
          data-testid="food-quick-details-toggle"
          className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
        >
          <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
          <span>{t.common.details}</span>
        </button>

        <button
          type="submit"
          disabled={!quickName.trim() || isQuickSubmitting}
          data-testid="food-quick-submit-btn"
          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white shadow-sm"
        >
          <Plus className="w-4 h-4" />
          <span>{t.common.add}</span>
        </button>
      </div>

      {showQuickDetails && (
        <div
          data-testid="food-quick-details-panel"
          className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/40 grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs"
        >
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Mengde
            </label>
            <input
              type="number"
              step="any"
              min="0"
              data-testid="food-quick-qty-input"
              value={quickQty}
              onChange={(e) => setQuickQty(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Enhet
            </label>
            <input
              type="text"
              data-testid="food-quick-unit-input"
              value={quickUnit}
              onChange={(e) => setQuickUnit(e.target.value)}
              placeholder="l, ml, kg, g, stk"
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Holdbarhetsdato
            </label>
            <input
              type="date"
              data-testid="food-quick-expiry-input"
              value={quickExpiryDate}
              onChange={(e) => setQuickExpiryDate(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Type dato
            </label>
            <select
              value={quickExpiryKind}
              onChange={(e) => setQuickExpiryKind(e.target.value as 'BEST_BEFORE' | 'USE_BY')}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            >
              <option value="BEST_BEFORE">Best før</option>
              <option value="USE_BY">Siste forbruksdag</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Presisjonsnivå
            </label>
            <select
              data-testid="food-quick-precision-select"
              value={quickPrecision}
              onChange={(e) => setQuickPrecision(e.target.value as PrecisionLevel)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            >
              <option value="CONFIRMED">Bekreftet mengde</option>
              <option value="ESTIMATED">Estimert (%)</option>
              <option value="AVAILABLE_ONLY">Har på lager</option>
              <option value="UNCONFIRMED">Ubekreftet</option>
            </select>
          </div>
          {quickPrecision === 'ESTIMATED' && (
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
                Estimert % igjen
              </label>
              <input
                type="number"
                min={0}
                max={100}
                data-testid="food-quick-est-pct-input"
                value={quickEstimatedPct}
                onChange={(e) => setQuickEstimatedPct(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
              />
            </div>
          )}
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-1">
              Allergener (komma)
            </label>
            <input
              type="text"
              value={quickAllergens}
              onChange={(e) => setQuickAllergens(e.target.value)}
              placeholder="melk, egg, gluten"
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
            />
          </div>
          <div className="flex items-end pb-1">
            <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-200">
              <input
                type="checkbox"
                checked={quickOpened}
                onChange={(e) => setQuickOpened(e.target.checked)}
                className="rounded border-slate-300 text-amber-600"
              />
              <span>Allerede åpnet</span>
            </label>
          </div>
        </div>
      )}
    </form>
  );
};
