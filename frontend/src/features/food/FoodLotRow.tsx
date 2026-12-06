import React from 'react';
import { Calendar, Check, Edit3, MapPin, ShoppingCart, Trash2 } from 'lucide-react';
import { useI18n } from '../../i18n/I18nContext';
import type { FoodLot, Item, PrecisionLevel } from '../../types/domain';
import { getExpiryBadge, getPrecisionBadge, renderAllergenBadge } from './foodBadges';

interface FoodLotRowProps {
  lot: FoodLot;
  isSelected: boolean;
  isBusy: boolean;
  canWrite: boolean;
  onSelectItem?: (item: Item | null) => void;
  onEditLot: (lot: FoodLot) => void;
  onWasteLot: (lot: FoodLot) => void;
  onOpenLightbox: (src: string, alt: string) => void;
  onPrecisionChange: (lot: FoodLot, next: PrecisionLevel) => void;
  onToggleOpened: (lot: FoodLot) => void;
  onConsumeEntireLot: (lot: FoodLot) => void;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
}

export const FoodLotRow: React.FC<FoodLotRowProps> = ({
  lot,
  isSelected,
  isBusy,
  canWrite,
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
  const precBadge = getPrecisionBadge(lot);
  const expBadge = getExpiryBadge(lot);

  return (
    <div
      data-testid={`food-lot-row-${lot.id}`}
      onClick={() => onSelectItem?.(isSelected ? null : (lot as unknown as Item))}
      onDoubleClick={() => {
        if (canWrite) onEditLot(lot);
      }}
      title="Enkeltklikk for aktivitetslogg • Dobbeltklikk for å redigere"
      className={`p-3.5 rounded-xl border transition-all cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
        isSelected
          ? 'bg-lime-50/70 dark:bg-lime-950/30 border-lime-400 dark:border-lime-700 ring-1 ring-lime-400/50'
          : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-lime-300 dark:hover:border-lime-700'
      }`}
    >
      <div className="flex items-start gap-3 min-w-0">
        {lot.thumbnail_url && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onOpenLightbox(lot.image_url || lot.thumbnail_url!, lot.name);
            }}
            onDoubleClick={(e) => e.stopPropagation()}
            title={
              lot.primary_media_origin === 'REPRESENTATIVE'
                ? `${t.media.representativeBadge} · ${t.media.lightboxTitle}`
                : t.media.lightboxTitle
            }
            className="relative shrink-0 rounded-lg overflow-hidden border border-slate-200 dark:border-slate-700 hover:ring-2 hover:ring-blue-500 transition-all"
          >
            <img
              src={lot.thumbnail_url}
              alt={lot.name}
              data-testid={`food-lot-thumbnail-${lot.id}`}
              className="w-10 h-10 object-cover"
            />
            {lot.primary_media_origin === 'REPRESENTATIVE' && (
              <span className="absolute bottom-0 right-0 px-1 bg-amber-500/90 text-white text-[8px] font-bold leading-tight rounded-tl">
                {t.media.representativeShortBadge}
              </span>
            )}
          </button>
        )}
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-semibold text-sm text-slate-900 dark:text-slate-100">
              {lot.name}
            </span>
            <span
              data-testid={`food-lot-qty-${lot.id}`}
              className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${precBadge.cls}`}
            >
              {precBadge.label}
            </span>
            {lot.opened && (
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                Åpnet{lot.opened_at ? ` (${lot.opened_at})` : ''}
              </span>
            )}
            {expBadge && (
              <span
                className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full border ${expBadge.cls}`}
              >
                <Calendar className="w-3 h-3" />
                {expBadge.text}
              </span>
            )}
            {renderAllergenBadge(lot.allergen_state, lot.allergens, t.food)}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1">
              <MapPin className="w-3 h-3 text-slate-400" />
              {lot.container_path}
            </span>
            <span className="text-slate-400 dark:text-slate-500 hidden md:inline">
              {t.common.doubleClickToEdit}
            </span>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
        {canWrite && (
          <>
            {lot.precision_level !== 'CONFIRMED' && (
              <button
                type="button"
                disabled={isBusy}
                onClick={() => onPrecisionChange(lot, 'CONFIRMED')}
                data-testid={`food-confirm-stock-btn-${lot.id}`}
                className="inline-flex items-center gap-1 px-2.5 py-1 min-h-[36px] sm:min-h-0 text-xs font-semibold rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/60 transition-colors disabled:opacity-50"
              >
                <Check className="w-3.5 h-3.5" />
                <span>{t.mobile.confirmStock}</span>
              </button>
            )}
            <select
              aria-label={`Presisjon for ${lot.name}`}
              data-testid={`food-precision-select-${lot.id}`}
              value={lot.precision_level}
              disabled={isBusy}
              onChange={(e) => onPrecisionChange(lot, e.target.value as PrecisionLevel)}
              onDoubleClick={(e) => e.stopPropagation()}
              className="px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
            >
              <option value="CONFIRMED">Bekreftet</option>
              <option value="ESTIMATED">Estimert (%)</option>
              <option value="AVAILABLE_ONLY">Har på lager</option>
              <option value="UNCONFIRMED">Ubekreftet</option>
            </select>

            <button
              type="button"
              disabled={isBusy}
              onClick={() => onToggleOpened(lot)}
              data-testid={`food-open-btn-${lot.id}`}
              className={`px-2.5 py-1 text-xs font-medium rounded-lg border transition-colors ${
                lot.opened
                  ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800'
                  : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
              }`}
            >
              {lot.opened ? t.food.openedBtn : t.food.openBtn}
            </button>

            <button
              type="button"
              disabled={isBusy}
              onClick={() => onConsumeEntireLot(lot)}
              data-testid={`food-consume-lot-btn-${lot.id}`}
              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors"
              title={t.food.usedBtn}
            >
              <Check className="w-3.5 h-3.5" />
              {t.food.usedBtn}
            </button>

            <button
              type="button"
              disabled={isBusy}
              onClick={() => onWasteLot(lot)}
              data-testid={`food-waste-btn-${lot.id}`}
              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-rose-50 dark:hover:bg-rose-950/50 hover:text-rose-700 dark:hover:text-rose-300 transition-colors"
              title={t.food.wasteBtn}
            >
              <Trash2 className="w-3.5 h-3.5" />
              {t.food.wasteBtn}
            </button>
          </>
        )}

        {onAddToProcurement && (
          <button
            type="button"
            onClick={() => void onAddToProcurement(lot as unknown as Item)}
            data-testid={`food-add-procurement-${lot.id}`}
            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300 transition-colors"
            title={t.inventory.addToShoppingList}
          >
            <ShoppingCart className="w-3.5 h-3.5" />
          </button>
        )}

        {canWrite && (
          <button
            type="button"
            onClick={() => onEditLot(lot)}
            onDoubleClick={(e) => e.stopPropagation()}
            data-testid={`food-edit-btn-${lot.id}`}
            aria-label={`Edit ${lot.name}`}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
          >
            <Edit3 className="w-3.5 h-3.5 text-slate-500" />
            <span>{t.common.edit}</span>
          </button>
        )}
      </div>
    </div>
  );
};
