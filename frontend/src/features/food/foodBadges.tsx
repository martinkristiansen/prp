import { AlertTriangle, ShieldAlert, ShieldCheck } from 'lucide-react';
import type { AllergenState, FoodLot } from '../../types/domain';

export const COMMON_ALLERGEN_FILTERS = ['melk', 'egg', 'gluten', 'nøtter'] as const;

export function getPrecisionBadge(
  lot: Pick<FoodLot, 'precision_level' | 'quantity' | 'unit' | 'estimated_percent'>
) {
  switch (lot.precision_level) {
    case 'ESTIMATED':
      return {
        label:
          lot.estimated_percent != null
            ? `~${lot.estimated_percent} % igjen (Estimert)`
            : `${lot.quantity} ${lot.unit} (Estimert)`,
        cls: 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800',
      };
    case 'AVAILABLE_ONLY':
      return {
        label: 'Har på lager',
        cls: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800',
      };
    case 'UNCONFIRMED':
      return {
        label: 'Bør kontrolleres',
        cls: 'bg-amber-50 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800',
      };
    case 'CONFIRMED':
    default:
      return {
        label: `${lot.quantity} ${lot.unit}`,
        cls: 'bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-100 border-slate-200 dark:border-slate-700',
      };
  }
}

export function getExpiryBadge(
  lot: Pick<FoodLot, 'expiry_date' | 'days_remaining' | 'expiry_severity' | 'expiry_kind'>
) {
  if (!lot.expiry_date) return null;
  const days = lot.days_remaining;
  const prefix = lot.expiry_kind === 'USE_BY' ? 'Siste forbruk' : 'Best før';
  if (days !== null && days !== undefined && days < 0) {
    return {
      text: `Utløpt (${lot.expiry_date})`,
      cls: 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800',
    };
  }
  if (lot.expiry_severity === 'CRITICAL') {
    return {
      text: days === 0 ? `${prefix}: I dag` : `${prefix}: om ${days} d (${lot.expiry_date})`,
      cls: 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800',
    };
  }
  if (lot.expiry_severity === 'UPCOMING') {
    return {
      text: `${prefix}: om ${days} d (${lot.expiry_date})`,
      cls: 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-200 dark:border-amber-800',
    };
  }
  return {
    text: `${prefix}: ${lot.expiry_date}`,
    cls: 'bg-slate-50 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700',
  };
}

export function renderAllergenBadge(
  state: AllergenState,
  allergens: string[],
  labels: {
    unknownAllergens: string;
    verifiedNoneAllergens: string;
    declaredUnverifiedAllergens: string;
    verifiedContainsAllergens: string;
  }
) {
  if (state === 'VERIFIED_CONTAINS') {
    return (
      <span
        data-testid="allergen-badge-verified-contains"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-orange-50 dark:bg-orange-950/60 text-orange-800 dark:text-orange-300 border border-orange-200 dark:border-orange-800"
      >
        <AlertTriangle className="w-3 h-3" />
        {labels.verifiedContainsAllergens}: {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'DECLARED_UNVERIFIED') {
    return (
      <span
        data-testid="allergen-badge-unverified"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800"
      >
        <ShieldAlert className="w-3 h-3" />
        {labels.declaredUnverifiedAllergens}: {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'VERIFIED_NONE') {
    return (
      <span
        data-testid="allergen-badge-verified-none"
        className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800"
      >
        <ShieldCheck className="w-3 h-3" />
        {labels.verifiedNoneAllergens}
      </span>
    );
  }
  return (
    <span
      data-testid="allergen-badge-unknown"
      className="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-slate-50 dark:bg-slate-800/60 text-slate-500 dark:text-slate-400 border border-slate-200/80 dark:border-slate-700"
    >
      <ShieldAlert className="w-3 h-3 text-slate-400" />
      {labels.unknownAllergens}
    </span>
  );
}
