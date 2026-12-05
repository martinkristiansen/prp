import React from 'react';
import { ChefHat, MapPin, PackageCheck, Sparkles } from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type {
  FoodIngredientGroup,
  FoodLot,
  FoodOverview,
  Item,
  PrecisionLevel,
} from '../../types/domain';
import { getExpiryBadge, renderAllergenBadge } from './foodBadges';
import { FoodLotRow } from './FoodLotRow';

export type FoodViewMode = 'ingredients' | 'locations' | 'lots';
export type LotFilter = 'ALL' | 'OPENED' | 'EXPIRING' | 'UNCONFIRMED';

interface FoodStockTabProps {
  overview: FoodOverview | null;
  isLoading: boolean;
  canWrite: boolean;
  hasKitchenContainers: boolean;
  viewMode: FoodViewMode;
  lotFilter: LotFilter;
  filteredGroups: FoodIngredientGroup[];
  filteredLots: FoodLot[];
  selectedItemId?: string | null;
  busyGroupKey: string | null;
  busyLotId: string | null;
  fefoDraftQty: Record<string, string>;
  fefoDraftUnit: Record<string, string>;
  onChangeLotFilter: (filter: LotFilter) => void;
  onChangeFefoQty: (key: string, val: string) => void;
  onChangeFefoUnit: (key: string, val: string) => void;
  onFefoConsume: (group: FoodIngredientGroup) => void;
  onBootstrapKitchen: () => void;
  onSelectItem?: (item: Item | null) => void;
  onEditLot: (lot: FoodLot) => void;
  onWasteLot: (lot: FoodLot) => void;
  onOpenLightbox: (src: string, alt: string) => void;
  onPrecisionChange: (lot: FoodLot, next: PrecisionLevel) => void;
  onToggleOpened: (lot: FoodLot) => void;
  onConsumeEntireLot: (lot: FoodLot) => void;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
}

export const FoodStockTab: React.FC<FoodStockTabProps> = ({
  overview,
  isLoading,
  canWrite,
  hasKitchenContainers,
  viewMode,
  lotFilter,
  filteredGroups,
  filteredLots,
  selectedItemId,
  busyGroupKey,
  busyLotId,
  fefoDraftQty,
  fefoDraftUnit,
  onChangeLotFilter,
  onChangeFefoQty,
  onChangeFefoUnit,
  onFefoConsume,
  onBootstrapKitchen,
  onSelectItem,
  onEditLot,
  onWasteLot,
  onOpenLightbox,
  onPrecisionChange,
  onToggleOpened,
  onConsumeEntireLot,
  onAddToProcurement,
}) => {
  const { t } = useI18n();
  const lots = overview?.items ?? [];

  const renderLot = (lot: FoodLot) => (
    <FoodLotRow
      key={lot.id}
      lot={lot}
      isSelected={selectedItemId === lot.id}
      isBusy={busyLotId === lot.id}
      canWrite={canWrite}
      onSelectItem={onSelectItem}
      onEditLot={onEditLot}
      onWasteLot={onWasteLot}
      onOpenLightbox={onOpenLightbox}
      onPrecisionChange={onPrecisionChange}
      onToggleOpened={onToggleOpened}
      onConsumeEntireLot={onConsumeEntireLot}
      onAddToProcurement={onAddToProcurement}
    />
  );

  return (
    <>
      {overview && overview.attention_items.length > 0 && (
        <div
          data-testid="food-attention-section"
          className="p-3.5 rounded-xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/60 dark:bg-amber-950/25 space-y-2.5"
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold text-amber-900 dark:text-amber-200">
              <Sparkles className="w-4 h-4 text-amber-600 dark:text-amber-400" />
              <span>Bruk snart &amp; Trenger oppmerksomhet ({overview.attention_items.length})</span>
            </div>
          </div>
          <div className="space-y-2">
            {overview.attention_items.slice(0, 6).map((lot) => renderLot(lot))}
          </div>
        </div>
      )}

      {(!overview || lots.length === 0) && !isLoading ? (
        <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center space-y-3">
          <ChefHat className="w-10 h-10 mx-auto text-lime-500 stroke-1" />
          <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Ingen matvarer registrert ennå
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
            Matvarer lagres som vanlige ressurser i kjøkkenplasseringene dine (Kjøleskap, Fryser,
            Tørrvareskap) uten å forstyrre søket etter verktøy og eiendeler.
          </p>
          {canWrite && !hasKitchenContainers && (
            <button
              type="button"
              onClick={onBootstrapKitchen}
              data-testid="empty-bootstrap-kitchen-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-lime-600 hover:bg-lime-700 text-white"
            >
              <ChefHat className="w-4 h-4" />
              <span>Klargjør kjøkken + norske matmaler</span>
            </button>
          )}
        </div>
      ) : viewMode === 'ingredients' ? (
        <div className="space-y-3">
          {filteredGroups.map((group) => {
            const expBadge = group.earliest_expiry
              ? getExpiryBadge({
                  expiry_date: group.earliest_expiry,
                  days_remaining: group.days_remaining,
                  expiry_severity: group.worst_severity,
                  expiry_kind: 'BEST_BEFORE',
                })
              : null;
            const isGroupBusy = busyGroupKey === group.ingredient_key;
            return (
              <div
                key={group.ingredient_key}
                data-testid={`food-ingredient-group-${group.ingredient_key}`}
                className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-2xs"
              >
                <div className="p-3.5 bg-slate-50/70 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2.5">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-sm text-slate-900 dark:text-slate-100">
                        {group.display_name}
                      </span>
                      <span
                        data-testid={`food-group-total-${group.ingredient_key}`}
                        className="text-xs font-semibold px-2 py-0.5 rounded-full bg-lime-100 dark:bg-lime-950/70 text-lime-800 dark:text-lime-300 border border-lime-200 dark:border-lime-800"
                      >
                        {group.total_quantity ?? '?'} {group.canonical_unit || ''}
                        {group.has_mixed_units ? ' (blandet)' : ''}
                      </span>
                      <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                        {group.lot_count} lot{group.lot_count === 1 ? '' : 'er'}
                        {group.opened_count > 0 ? ` • ${group.opened_count} åpnet` : ''}
                      </span>
                      {expBadge && (
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${expBadge.cls}`}
                        >
                          Tidligste: {expBadge.text}
                        </span>
                      )}
                      {renderAllergenBadge(group.allergen_state, group.allergens, t.food)}
                    </div>
                  </div>

                  {canWrite && (
                    <div className="flex items-center gap-1.5 shrink-0">
                      <input
                        type="number"
                        step="any"
                        min="0.01"
                        aria-label={`Forbruk mengde ${group.display_name}`}
                        data-testid={`fefo-qty-${group.ingredient_key}`}
                        value={fefoDraftQty[group.ingredient_key] ?? '1'}
                        onChange={(e) => onChangeFefoQty(group.ingredient_key, e.target.value)}
                        className="w-16 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                      />
                      <input
                        type="text"
                        aria-label={`Forbruk enhet ${group.display_name}`}
                        data-testid={`fefo-unit-${group.ingredient_key}`}
                        value={fefoDraftUnit[group.ingredient_key] ?? group.canonical_unit ?? 'stk'}
                        onChange={(e) => onChangeFefoUnit(group.ingredient_key, e.target.value)}
                        className="w-14 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                      />
                      <button
                        type="button"
                        disabled={isGroupBusy}
                        onClick={() => onFefoConsume(group)}
                        data-testid={`fefo-consume-btn-${group.ingredient_key}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white"
                        title="Trekk fra eldste/åpnede lot først (FEFO)"
                      >
                        <PackageCheck className="w-3.5 h-3.5" />
                        <span>Trekk (FEFO)</span>
                      </button>
                    </div>
                  )}
                </div>

                <div className="p-2.5 space-y-2">{group.lots.map((lot) => renderLot(lot))}</div>
              </div>
            );
          })}
        </div>
      ) : viewMode === 'locations' ? (
        <div className="space-y-3">
          {(overview?.locations ?? []).map((loc) => (
            <div
              key={loc.container_id}
              className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden"
            >
              <div className="px-4 py-2.5 bg-slate-50/70 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold text-slate-800 dark:text-slate-100">
                  <MapPin className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />
                  <span>{loc.container_path}</span>
                  <span className="font-normal text-slate-500">({loc.item_count} varer)</span>
                </div>
                {loc.attention_count > 0 && (
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300">
                    {loc.attention_count} krever fokus
                  </span>
                )}
              </div>
              <div className="p-2.5 space-y-2">
                {loc.lots.length === 0 ? (
                  <p className="text-xs text-slate-400 px-2 py-1">Tom plassering.</p>
                ) : (
                  loc.lots.map((lot) => renderLot(lot))
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {(
              [
                { id: 'ALL', label: 'Alle' },
                { id: 'OPENED', label: 'Åpnet' },
                { id: 'EXPIRING', label: 'Snart utløp / Utløpt' },
                { id: 'UNCONFIRMED', label: 'Ubekreftet' },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => onChangeLotFilter(f.id)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-colors ${
                  lotFilter === f.id
                    ? 'bg-lime-600 text-white border-lime-600'
                    : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
          <div className="space-y-2">
            {filteredLots.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">
                Ingen matvarer matcher gjeldende filter.
              </div>
            ) : (
              filteredLots.map((lot) => renderLot(lot))
            )}
          </div>
        </div>
      )}
    </>
  );
};
