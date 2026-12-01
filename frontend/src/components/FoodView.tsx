import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  Check,
  ChefHat,
  Edit3,
  Layers,
  MapPin,
  PackageCheck,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Utensils,
} from 'lucide-react';
import {
  AllergenState,
  Container,
  FoodIngredientGroup,
  FoodLot,
  FoodOverview,
  Item,
  ItemTemplate,
  PrecisionLevel,
  UpdateItemPayload,
} from '../types/domain';
import { createItem, updateItem } from '../api/containers';
import {
  bootstrapKitchenLocations,
  consumeFood,
  fetchFoodOverview,
  markFoodOpened,
  updateFoodPrecision,
} from '../api/food';
import { fetchItemTemplates } from '../api/templates';
import { EditItemModal } from './EditItemModal';
import { FoodWasteModal } from './FoodWasteModal';

interface FoodViewProps {
  spaceId: string;
  allContainers: Container[];
  canWrite: boolean;
  refreshTrigger?: number;
  selectedItemId?: string | null;
  onSelectItem?: (item: Item | null) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onFoodActivity?: () => void | Promise<void>;
  onAddToProcurement?: (item: Item) => void | Promise<void>;
  onOpenTemplatesModal?: () => void;
  onRefreshTree?: () => void | Promise<void>;
}

type FoodViewMode = 'ingredients' | 'locations' | 'lots';
type LotFilter = 'ALL' | 'OPENED' | 'EXPIRING' | 'UNCONFIRMED';

function getPrecisionBadge(lot: Pick<FoodLot, 'precision_level' | 'quantity' | 'unit' | 'estimated_percent'>) {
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

function getExpiryBadge(lot: Pick<FoodLot, 'expiry_date' | 'days_remaining' | 'expiry_severity' | 'expiry_kind'>) {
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

function renderAllergenBadge(state: AllergenState, allergens: string[]) {
  if (state === 'VERIFIED_CONTAINS') {
    return (
      <span
        data-testid="allergen-badge-verified-contains"
        className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-orange-50 dark:bg-orange-950/60 text-orange-800 dark:text-orange-300 border border-orange-200 dark:border-orange-800"
      >
        <AlertTriangle className="w-2.5 h-2.5" />
        Allergener: {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'DECLARED_UNVERIFIED') {
    return (
      <span
        data-testid="allergen-badge-unverified"
        className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800"
      >
        <ShieldAlert className="w-2.5 h-2.5" />
        Allergener (uverifisert): {allergens.join(', ')}
      </span>
    );
  }
  if (state === 'VERIFIED_NONE') {
    return (
      <span
        data-testid="allergen-badge-verified-none"
        className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800"
      >
        <ShieldCheck className="w-2.5 h-2.5" />
        Bekreftet uten kjente allergener
      </span>
    );
  }
  return (
    <span
      data-testid="allergen-badge-unknown"
      className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700"
    >
      <ShieldAlert className="w-2.5 h-2.5 text-slate-400" />
      Ukjent allergeninnhold
    </span>
  );
}

export const FoodView: React.FC<FoodViewProps> = ({
  spaceId,
  allContainers,
  canWrite,
  refreshTrigger = 0,
  selectedItemId,
  onSelectItem,
  onShowToast,
  onFoodActivity,
  onAddToProcurement,
  onOpenTemplatesModal,
  onRefreshTree,
}) => {
  const [overview, setOverview] = useState<FoodOverview | null>(null);
  const [foodTemplates, setFoodTemplates] = useState<ItemTemplate[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<FoodViewMode>('ingredients');
  const [lotFilter, setLotFilter] = useState<LotFilter>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');

  // Quick Capture State (UX-1)
  const [quickName, setQuickName] = useState<string>('');
  const [quickContainerId, setQuickContainerId] = useState<string>('');
  const [quickTemplateId, setQuickTemplateId] = useState<string>('');
  const [showQuickDetails, setShowQuickDetails] = useState<boolean>(false);
  const [quickQty, setQuickQty] = useState<string>('1');
  const [quickUnit, setQuickUnit] = useState<string>('stk');
  const [quickExpiryDate, setQuickExpiryDate] = useState<string>('');
  const [quickExpiryKind, setQuickExpiryKind] = useState<'BEST_BEFORE' | 'USE_BY'>('BEST_BEFORE');
  const [quickPrecision, setQuickPrecision] = useState<PrecisionLevel>('CONFIRMED');
  const [quickEstimatedPct, setQuickEstimatedPct] = useState<string>('100');
  const [quickOpened, setQuickOpened] = useState<boolean>(false);
  const [quickAllergens, setQuickAllergens] = useState<string>('');
  const [isQuickSubmitting, setIsQuickSubmitting] = useState<boolean>(false);

  // Per-ingredient FEFO consumption drafts
  const [fefoDraftQty, setFefoDraftQty] = useState<Record<string, string>>({});
  const [fefoDraftUnit, setFefoDraftUnit] = useState<Record<string, string>>({});
  const [busyGroupKey, setBusyGroupKey] = useState<string | null>(null);
  const [busyLotId, setBusyLotId] = useState<string | null>(null);

  // Modals (UX-2)
  const [editingLot, setEditingLot] = useState<FoodLot | null>(null);
  const [wasteLot, setWasteLot] = useState<FoodLot | null>(null);

  const quickInputRef = useRef<HTMLInputElement | null>(null);
  const quickSubmitRef = useRef<boolean>(false);

  const loadFoodData = useCallback(async () => {
    if (!spaceId.trim()) return;
    setIsLoading(true);
    try {
      const [ov, tpls] = await Promise.all([
        fetchFoodOverview(spaceId),
        fetchItemTemplates(spaceId, { domain: 'FOOD' }).catch(() => []),
      ]);
      setOverview(ov);
      setFoodTemplates(tpls);
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke hente matbeholdning', 'error');
    } finally {
      setIsLoading(false);
    }
  }, [spaceId, onShowToast]);

  useEffect(() => {
    void loadFoodData();
  }, [loadFoodData, refreshTrigger]);

  // Preferred kitchen containers ordered nicely
  const kitchenContainers = useMemo(() => {
    const foodLocNames = new Set([
      'kjøleskap',
      'fryser',
      'tørrvareskap',
      'matbod',
      'spiskammers',
      'kjøkken',
      'fridge',
      'freezer',
      'pantry',
      'kitchen',
    ]);
    const preferred = allContainers.filter((c) => foodLocNames.has(c.name.trim().toLowerCase()));
    return preferred.length > 0 ? preferred : allContainers;
  }, [allContainers]);

  // Pick smart default container (prefer Kjøleskap)
  useEffect(() => {
    if (kitchenContainers.length === 0) return;
    const stillValid = kitchenContainers.some((c) => c.id === quickContainerId);
    if (!stillValid) {
      const fridge = kitchenContainers.find((c) => c.name.trim().toLowerCase() === 'kjøleskap');
      setQuickContainerId((fridge || kitchenContainers[0]).id);
    }
  }, [kitchenContainers, quickContainerId]);

  const handleBootstrapKitchen = async () => {
    if (!canWrite || isBootstrapping) return;
    setIsBootstrapping(true);
    try {
      const res = await bootstrapKitchenLocations(spaceId, true);
      onShowToast(
        `Kjøkken klargjort (${res.locations.length} plasseringer, ${res.templates_seeded} nye matmaler).`,
        'success'
      );
      await onRefreshTree?.();
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke klargjøre kjøkken', 'error');
    } finally {
      setIsBootstrapping(false);
    }
  };

  const applyFoodTemplate = (tplId: string) => {
    setQuickTemplateId(tplId);
    if (!tplId) return;
    const tpl = foodTemplates.find((t) => t.id === tplId);
    if (!tpl) return;
    if (!quickName.trim()) {
      setQuickName(tpl.name);
    }
    setQuickQty(String(tpl.default_quantity ?? 1));
    setQuickUnit(tpl.default_unit || 'stk');
    const meta = tpl.default_metadata || {};
    if (Array.isArray(meta.allergens)) {
      setQuickAllergens(meta.allergens.join(', '));
    }
    if (tpl.preferred_container_id && kitchenContainers.some((c) => c.id === tpl.preferred_container_id)) {
      setQuickContainerId(tpl.preferred_container_id);
    }
  };

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canWrite || quickSubmitRef.current) return;
    const trimmedName = quickName.trim();
    if (!trimmedName) {
      quickInputRef.current?.focus();
      return;
    }
    if (!quickContainerId) {
      onShowToast('Velg eller klargjør en kjøkkenplassering først.', 'error');
      return;
    }

    const tpl = quickTemplateId ? foodTemplates.find((t) => t.id === quickTemplateId) : undefined;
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
      await loadFoodData();
      await onFoodActivity?.();
      requestAnimationFrame(() => quickInputRef.current?.focus());
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke registrere matvare', 'error');
    } finally {
      quickSubmitRef.current = false;
      setIsQuickSubmitting(false);
    }
  };

  const handleFefoConsume = async (group: FoodIngredientGroup) => {
    if (!canWrite || busyGroupKey === group.ingredient_key) return;
    const rawQty = fefoDraftQty[group.ingredient_key] ?? '1';
    const qtyNum = Number(rawQty);
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      onShowToast('Oppgi mengde > 0 for forbruk.', 'error');
      return;
    }
    const unitVal =
      fefoDraftUnit[group.ingredient_key]?.trim() ||
      group.canonical_unit ||
      group.lots[0]?.unit ||
      'stk';

    setBusyGroupKey(group.ingredient_key);
    try {
      const res = await consumeFood(spaceId, {
        template_id: group.template_id || undefined,
        ingredient_key: group.ingredient_key,
        quantity: qtyNum,
        unit: unitVal,
      });
      onShowToast(
        `Forbrukte ${qtyNum} ${unitVal} ${group.display_name} (${res.lots_updated.length} lot oppdatert).`,
        'success'
      );
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke registrere forbruk', 'error');
    } finally {
      setBusyGroupKey(null);
    }
  };

  const handleConsumeEntireLot = async (lot: FoodLot) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await consumeFood(spaceId, { item_id: lot.id, consume_all: true });
      onShowToast(`Markerte "${lot.name}" som brukt opp.`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere matvare', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handleToggleOpened = async (lot: FoodLot) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await markFoodOpened(spaceId, lot.id, { opened: !lot.opened });
      onShowToast(
        !lot.opened ? `Markerte "${lot.name}" som åpnet.` : `Markerte "${lot.name}" som uåpnet.`,
        'success'
      );
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere åpnet-status', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handlePrecisionChange = async (lot: FoodLot, nextPrecision: PrecisionLevel) => {
    if (!canWrite || busyLotId === lot.id) return;
    setBusyLotId(lot.id);
    try {
      await updateFoodPrecision(spaceId, lot.id, {
        precision_level: nextPrecision,
        estimated_percent: nextPrecision === 'ESTIMATED' ? lot.estimated_percent ?? 50 : undefined,
      });
      onShowToast(`Oppdaterte beholdningspresisjon for "${lot.name}".`, 'success');
      await loadFoodData();
      await onFoodActivity?.();
    } catch (err: any) {
      onShowToast(err.message || 'Kunne ikke oppdatere presisjonsnivå', 'error');
    } finally {
      setBusyLotId(null);
    }
  };

  const handleSaveEditedLot = async (payload: UpdateItemPayload) => {
    if (!editingLot) return;
    await updateItem(spaceId, editingLot.id, payload);
    onShowToast(`Oppdaterte "${payload.name || editingLot.name}".`, 'success');
    await loadFoodData();
    await onFoodActivity?.();
  };

  const lots = overview?.items ?? [];
  const filteredLots = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return lots.filter((lot) => {
      if (lotFilter === 'OPENED' && !lot.opened) return false;
      if (lotFilter === 'EXPIRING' && !['OVERDUE', 'CRITICAL', 'UPCOMING'].includes(lot.expiry_severity || ''))
        return false;
      if (lotFilter === 'UNCONFIRMED' && lot.precision_level !== 'UNCONFIRMED') return false;
      if (!q) return true;
      return (
        lot.name.toLowerCase().includes(q) ||
        lot.ingredient_key.toLowerCase().includes(q) ||
        lot.container_name.toLowerCase().includes(q) ||
        lot.tags.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [lots, lotFilter, searchQuery]);

  const filteredGroups = useMemo(() => {
    const groups = overview?.ingredient_groups ?? [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return groups;
    return groups.filter(
      (g) =>
        g.display_name.toLowerCase().includes(q) ||
        g.ingredient_key.toLowerCase().includes(q) ||
        g.lots.some((l) => l.container_name.toLowerCase().includes(q))
    );
  }, [overview?.ingredient_groups, searchQuery]);

  const renderLotRow = (lot: FoodLot) => {
    const isSelected = selectedItemId === lot.id;
    const isBusy = busyLotId === lot.id;
    const precBadge = getPrecisionBadge(lot);
    const expBadge = getExpiryBadge(lot);

    return (
      <div
        key={lot.id}
        data-testid={`food-lot-row-${lot.id}`}
        onClick={() => onSelectItem?.(isSelected ? null : (lot as unknown as Item))}
        onDoubleClick={() => {
          if (canWrite) setEditingLot(lot);
        }}
        title="Enkeltklikk for aktivitetslogg • Dobbeltklikk for å redigere"
        className={`p-3.5 rounded-xl border transition-all cursor-pointer select-none flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
          isSelected
            ? 'bg-lime-50/70 dark:bg-lime-950/30 border-lime-400 dark:border-lime-700 ring-1 ring-lime-400/50'
            : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-lime-300 dark:hover:border-lime-700'
        }`}
      >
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
                className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full border ${expBadge.cls}`}
              >
                <Calendar className="w-2.5 h-2.5" />
                {expBadge.text}
              </span>
            )}
            {renderAllergenBadge(lot.allergen_state, lot.allergens)}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1">
              <MapPin className="w-3 h-3 text-lime-600 dark:text-lime-400" />
              {lot.container_path}
            </span>
            <span className="text-slate-400 dark:text-slate-500 hidden md:inline">
              Dobbeltklikk for å redigere
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0" onClick={(e) => e.stopPropagation()}>
          {canWrite && (
            <>
              <select
                aria-label={`Presisjon for ${lot.name}`}
                data-testid={`food-precision-select-${lot.id}`}
                value={lot.precision_level}
                disabled={isBusy}
                onChange={(e) => void handlePrecisionChange(lot, e.target.value as PrecisionLevel)}
                onDoubleClick={(e) => e.stopPropagation()}
                className="px-2 py-1 text-[11px] rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
              >
                <option value="CONFIRMED">Bekreftet</option>
                <option value="ESTIMATED">Estimert (%)</option>
                <option value="AVAILABLE_ONLY">Har på lager</option>
                <option value="UNCONFIRMED">Ubekreftet</option>
              </select>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleToggleOpened(lot)}
                data-testid={`food-open-btn-${lot.id}`}
                className={`px-2 py-1 text-[11px] font-semibold rounded-lg border transition-colors ${
                  lot.opened
                    ? 'bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800'
                    : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700'
                }`}
              >
                {lot.opened ? 'Åpnet' : 'Åpne'}
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleConsumeEntireLot(lot)}
                data-testid={`food-consume-lot-btn-${lot.id}`}
                className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/60"
                title="Marker hele lotten som brukt opp"
              >
                <Check className="w-3 h-3" />
                Brukt
              </button>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => setWasteLot(lot)}
                data-testid={`food-waste-btn-${lot.id}`}
                className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-900/60"
                title="Registrer matsvinn"
              >
                <Trash2 className="w-3 h-3" />
                Matsvinn
              </button>
            </>
          )}

          {onAddToProcurement && (
            <button
              type="button"
              onClick={() => void onAddToProcurement(lot as unknown as Item)}
              data-testid={`food-add-procurement-${lot.id}`}
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400"
              title="Legg på handleliste"
            >
              <ShoppingCart className="w-3.5 h-3.5" />
            </button>
          )}

          {canWrite && (
            <button
              type="button"
              onClick={() => setEditingLot(lot)}
              onDoubleClick={(e) => e.stopPropagation()}
              data-testid={`food-edit-btn-${lot.id}`}
              aria-label={`Edit ${lot.name}`}
              className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
            >
              <Edit3 className="w-3 h-3" />
              <span>Edit</span>
            </button>
          )}
        </div>
      </div>
    );
  };

  const hasKitchenContainers = allContainers.some((c) =>
    ['kjøleskap', 'fryser', 'tørrvareskap', 'kjøkken'].includes(c.name.trim().toLowerCase())
  );

  return (
    <div data-testid="food-view" className="h-full flex flex-col overflow-hidden">
      {/* Header + Quick Capture (UX-1) */}
      <div className="p-4 sm:p-5 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 space-y-3.5 shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Utensils className="w-5 h-5 text-lime-600 dark:text-lime-400" />
              Mat &amp; Holdbarhet
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Multi-lot FEFO-beholdning, fleksible presisjonsnivåer, holdbarhetsvarsler og matsvinn
            </p>
          </div>

          <div className="flex items-center gap-2">
            {canWrite && !hasKitchenContainers && (
              <button
                type="button"
                disabled={isBootstrapping}
                onClick={handleBootstrapKitchen}
                data-testid="bootstrap-kitchen-btn"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-lime-600 hover:bg-lime-700 disabled:opacity-50 text-white shadow-2xs transition-colors"
              >
                <ChefHat className="w-3.5 h-3.5" />
                <span>{isBootstrapping ? 'Klargjør...' : 'Klargjør kjøkken + matmaler'}</span>
              </button>
            )}
            {onOpenTemplatesModal && (
              <button
                type="button"
                onClick={onOpenTemplatesModal}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
              >
                <Layers className="w-3.5 h-3.5 text-indigo-500" />
                <span>Matmaler</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => void loadFoodData()}
              className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              title="Oppdater matbeholdning"
            >
              <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* Summary Counters */}
        {overview && (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
            <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
              <div className="text-[11px] text-slate-500 dark:text-slate-400">Aktive lotter</div>
              <div className="font-bold text-slate-900 dark:text-slate-100">
                {overview.summary.total_lots} ({overview.summary.ingredient_count} varer)
              </div>
            </div>
            <div className="px-3 py-2 rounded-lg bg-rose-50/70 dark:bg-rose-950/30 border border-rose-200/80 dark:border-rose-900/60">
              <div className="text-[11px] text-rose-600 dark:text-rose-400">Bruk snart / Utløpt</div>
              <div className="font-bold text-rose-800 dark:text-rose-200">
                {overview.summary.overdue_count + overview.summary.critical_count}
              </div>
            </div>
            <div className="px-3 py-2 rounded-lg bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200/80 dark:border-amber-900/60">
              <div className="text-[11px] text-amber-700 dark:text-amber-400">Åpnet</div>
              <div className="font-bold text-amber-900 dark:text-amber-200">
                {overview.summary.opened_count}
              </div>
            </div>
            <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
              <div className="text-[11px] text-slate-500 dark:text-slate-400">Ubekreftet</div>
              <div className="font-bold text-slate-900 dark:text-slate-100">
                {overview.summary.unconfirmed_count}
              </div>
            </div>
            <div className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
              <div className="text-[11px] text-slate-500 dark:text-slate-400">Forbruk / Svinn (30d)</div>
              <div className="font-bold text-slate-900 dark:text-slate-100">
                {overview.summary.consumed_events_30d} / {overview.summary.waste_events_30d}
              </div>
            </div>
          </div>
        )}

        {/* Quick Capture Bar (P1 / UX-1) */}
        {canWrite && (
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
                  placeholder="Hurtigregistrering: Skriv matvare (f.eks. Melk) og trykk Enter..."
                  className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-lime-500/30 focus:border-lime-500"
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
                  <option value="">Ingen plassering</option>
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
                  aria-label="Matmal"
                  data-testid="food-quick-template-select"
                  value={quickTemplateId}
                  onChange={(e) => applyFoodTemplate(e.target.value)}
                  className="px-2.5 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100"
                >
                  <option value="">Velg matmal (valgfri)...</option>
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
                <SlidersHorizontal className="w-3.5 h-3.5 text-indigo-500" />
                <span>+ Detaljer</span>
              </button>

              <button
                type="submit"
                disabled={!quickName.trim() || isQuickSubmitting}
                data-testid="food-quick-submit-btn"
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-xl bg-lime-600 hover:bg-lime-700 disabled:opacity-50 text-white shadow-xs"
              >
                <Plus className="w-4 h-4" />
                <span>Legg til</span>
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
        )}

        {/* View Mode Switcher + Search */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-100 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              data-testid="food-view-mode-ingredients"
              onClick={() => setViewMode('ingredients')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                viewMode === 'ingredients'
                  ? 'bg-lime-600 text-white shadow-2xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              Ingredienser (Multi-lot)
            </button>
            <button
              type="button"
              data-testid="food-view-mode-locations"
              onClick={() => setViewMode('locations')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                viewMode === 'locations'
                  ? 'bg-lime-600 text-white shadow-2xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              Plasseringer
            </button>
            <button
              type="button"
              data-testid="food-view-mode-lots"
              onClick={() => setViewMode('lots')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                viewMode === 'lots'
                  ? 'bg-lime-600 text-white shadow-2xs'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
              }`}
            >
              Alle lotter (FEFO)
            </button>
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Søk i matbeholdning..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-800 dark:text-slate-100"
            />
          </div>
        </div>
      </div>

      {/* Main Scroll Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-5">
        {/* Attention Panel: Expiring Soon, Opened & Unconfirmed */}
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
              {overview.attention_items.slice(0, 6).map((lot) => renderLotRow(lot))}
            </div>
          </div>
        )}

        {/* Empty State */}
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
                onClick={handleBootstrapKitchen}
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
                        {renderAllergenBadge(group.allergen_state, group.allergens)}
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
                          onChange={(e) =>
                            setFefoDraftQty((prev) => ({
                              ...prev,
                              [group.ingredient_key]: e.target.value,
                            }))
                          }
                          className="w-16 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                        />
                        <input
                          type="text"
                          aria-label={`Forbruk enhet ${group.display_name}`}
                          data-testid={`fefo-unit-${group.ingredient_key}`}
                          value={
                            fefoDraftUnit[group.ingredient_key] ??
                            group.canonical_unit ??
                            'stk'
                          }
                          onChange={(e) =>
                            setFefoDraftUnit((prev) => ({
                              ...prev,
                              [group.ingredient_key]: e.target.value,
                            }))
                          }
                          className="w-14 px-2 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                        />
                        <button
                          type="button"
                          disabled={isGroupBusy}
                          onClick={() => void handleFefoConsume(group)}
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

                  <div className="p-2.5 space-y-2">
                    {group.lots.map((lot) => renderLotRow(lot))}
                  </div>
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
                    loc.lots.map((lot) => renderLotRow(lot))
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
                  onClick={() => setLotFilter(f.id)}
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
                filteredLots.map((lot) => renderLotRow(lot))
              )}
            </div>
          </div>
        )}
      </div>

      {/* Modals (UX-2 / UX-3 parity) */}
      <EditItemModal
        isOpen={Boolean(editingLot)}
        onClose={() => setEditingLot(null)}
        onSubmit={handleSaveEditedLot}
        item={editingLot as unknown as Item | null}
        spaceId={spaceId}
        onShowToast={onShowToast}
        onTemplateCreated={onFoodActivity}
      />

      <FoodWasteModal
        isOpen={Boolean(wasteLot)}
        lot={wasteLot}
        spaceId={spaceId}
        onClose={() => setWasteLot(null)}
        onSuccess={async () => {
          await loadFoodData();
          await onFoodActivity?.();
        }}
        onShowToast={onShowToast}
      />
    </div>
  );
};
