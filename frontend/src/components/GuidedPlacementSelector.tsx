import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Eye, Search, Sparkles, Ban } from 'lucide-react';
import { PlacementTargetOption } from '../utils/placement';

interface GuidedPlacementSelectorProps {
  options: PlacementTargetOption[];
  selectedTargetId: string | null;
  hasSelection: boolean;
  onSelect: (targetId: string | null) => void;
  autoFocusSearch?: boolean;
  label?: string;
}

export const GuidedPlacementSelector: React.FC<GuidedPlacementSelectorProps> = ({
  options,
  selectedTargetId,
  hasSelection,
  onSelect,
  autoFocusSearch = true,
  label = 'Plasser i *',
}) => {
  const [query, setQuery] = useState('');
  const [showAll, setShowAll] = useState(false);
  const searchRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!autoFocusSearch) return;
    const timer = window.setTimeout(() => {
      searchRef.current?.focus();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [autoFocusSearch]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return options.filter((opt) => {
      if (!showAll && !opt.compatible) return false;
      if (!q) return true;
      return (
        opt.name.toLowerCase().includes(q) ||
        opt.breadcrumb.toLowerCase().includes(q) ||
        opt.containerType.toLowerCase().includes(q)
      );
    });
  }, [options, query, showAll]);

  const incompatibleCount = useMemo(
    () => options.filter((o) => !o.compatible).length,
    [options]
  );

  const recommended = filtered.filter((o) => o.compatible && o.isRecommended);
  const otherCompatible = filtered.filter((o) => o.compatible && !o.isRecommended);
  const incompatible = filtered.filter((o) => !o.compatible);

  const renderRow = (opt: PlacementTargetOption) => {
    const key = opt.containerId ?? '__ROOT__';
    const isSelected = hasSelection && selectedTargetId === opt.containerId;

    if (!opt.compatible) {
      return (
        <div
          key={key}
          role="option"
          aria-disabled="true"
          aria-selected="false"
          title={opt.incompatibilityReason || 'Passer ikke'}
          data-testid={`incompatible-target-${opt.containerId ?? 'root'}`}
          className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-100/70 dark:bg-slate-800/40 opacity-35 cursor-not-allowed flex items-center justify-between gap-2 text-xs select-none"
        >
          <div className="min-w-0">
            <div className="font-medium text-slate-700 dark:text-slate-300 truncate">
              {opt.breadcrumb}
            </div>
            <div className="text-[11px] text-rose-700 dark:text-rose-400 truncate">
              {opt.incompatibilityReason || 'Passer ikke'}
            </div>
          </div>
          <span className="inline-flex items-center gap-1 shrink-0 text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800">
            <Ban className="w-2.5 h-2.5" />
            {opt.isCurrent ? 'Nåværende' : 'Passer ikke'}
          </span>
        </div>
      );
    }

    return (
      <button
        key={key}
        type="button"
        role="option"
        aria-selected={isSelected}
        data-testid={`placement-target-${opt.containerId ?? 'root'}`}
        onClick={() => onSelect(opt.containerId)}
        className={`w-full text-left px-3 py-2 rounded-lg border transition-all flex items-center justify-between gap-2 text-xs ${
          isSelected
            ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950/70 ring-2 ring-indigo-500/20 text-indigo-950 dark:text-indigo-100'
            : 'border-slate-200 dark:border-slate-700/80 bg-white dark:bg-slate-800/70 hover:border-indigo-300 dark:hover:border-indigo-600 text-slate-800 dark:text-slate-100'
        }`}
      >
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="font-semibold truncate">{opt.breadcrumb}</span>
            <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
              {opt.containerType}
            </span>
          </div>
          {opt.recommendationReason && (
            <div className="text-[11px] text-indigo-600 dark:text-indigo-400 mt-0.5 flex items-center gap-1">
              <Sparkles className="w-3 h-3 shrink-0" />
              <span className="truncate">{opt.recommendationReason}</span>
            </div>
          )}
        </div>
        {isSelected && (
          <span className="w-5 h-5 rounded-full bg-indigo-600 text-white flex items-center justify-center shrink-0">
            <Check className="w-3 h-3" />
          </span>
        )}
      </button>
    );
  };

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider">
          {label}
        </span>

        {incompatibleCount > 0 && (
          <button
            type="button"
            onClick={() => setShowAll((prev) => !prev)}
            aria-pressed={showAll}
            data-testid="toggle-show-all-targets"
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition-colors ${
              showAll
                ? 'border-indigo-300 dark:border-indigo-700 bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300'
                : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700'
            }`}
          >
            <Eye className="w-3 h-3" />
            <span>{showAll ? 'Skjul ugyldige' : `Vis alt (+${incompatibleCount})`}</span>
          </button>
        )}
      </div>

      {/* Filter input */}
      <div className="relative">
        <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-slate-400 dark:text-slate-500" />
        <input
          ref={searchRef}
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          data-testid="placement-search-input"
          placeholder="Filtrer plasseringer..."
          className="w-full pl-8 pr-3 py-1.5 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
        />
      </div>

      {/* Scrollable target list */}
      <div
        role="listbox"
        aria-label="Mulige plasseringer"
        className="max-h-60 overflow-y-auto space-y-3 pr-0.5"
      >
        {filtered.length === 0 ? (
          <div className="p-4 text-center text-xs text-slate-500 dark:text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-lg">
            Ingen plasseringer matcher søket.
          </div>
        ) : (
          <>
            {recommended.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 px-0.5">
                  Foreslåtte plasseringer
                </div>
                {recommended.map(renderRow)}
              </div>
            )}

            {otherCompatible.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 px-0.5">
                  {recommended.length > 0 ? 'Andre gyldige plasseringer' : 'Gyldige plasseringer'}
                </div>
                {otherCompatible.map(renderRow)}
              </div>
            )}

            {showAll && incompatible.length > 0 && (
              <div className="space-y-1.5 pt-1 border-t border-slate-200/70 dark:border-slate-800">
                <div className="text-[10px] font-bold uppercase tracking-wider text-rose-600 dark:text-rose-400 px-0.5">
                  Passer ikke / Ugyldige mål
                </div>
                {incompatible.map(renderRow)}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
