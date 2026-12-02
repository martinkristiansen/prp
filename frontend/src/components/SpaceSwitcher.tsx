import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, ChevronRight, Database } from 'lucide-react';
import { SpaceSummary } from '../types/domain';
import { useI18n } from '../i18n/I18nContext';

interface SpaceSwitcherProps {
  spaceId: string;
  spaces: SpaceSummary[];
  onSelectSpace: (nextSpaceId: string) => void;
}

export const SpaceSwitcher: React.FC<SpaceSwitcherProps> = ({
  spaceId,
  spaces,
  onSelectSpace,
}) => {
  const { t } = useI18n();
  const [isOpen, setIsOpen] = useState(false);
  const [showManualId, setShowManualId] = useState(false);
  const [manualId, setManualId] = useState(spaceId);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setManualId(spaceId);
  }, [spaceId]);

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setIsOpen(false);
      }
    };

    const handleMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    document.addEventListener('mousedown', handleMouseDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.removeEventListener('mousedown', handleMouseDown);
    };
  }, [isOpen]);

  const activeSpace = spaces.find((s) => s.id === spaceId);
  const displayLabel = activeSpace
    ? activeSpace.name
    : spaceId.length > 10
    ? `${spaceId.slice(0, 8)}…`
    : spaceId;

  const handleManualSwitch = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = manualId.trim();
    if (!cleaned) return;
    onSelectSpace(cleaned);
    setIsOpen(false);
  };

  return (
    <div ref={containerRef} data-testid="space-switcher" className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        data-testid="space-switcher-button"
        aria-haspopup="dialog"
        aria-expanded={isOpen}
        title={`${t.spaces.switchSpace} (${spaceId})`}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 text-xs font-medium whitespace-nowrap shrink-0 transition-colors"
      >
        <Database className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
        <span className="max-w-[110px] xl:max-w-[160px] truncate">{displayLabel}</span>
        <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
      </button>

      {isOpen && (
        <div
          data-testid="space-switcher-menu"
          role="dialog"
          aria-label={t.spaces.switchSpace}
          className="absolute right-0 mt-1.5 w-80 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-3 space-y-3 z-50"
        >
          <div className="space-y-1.5">
            <div className="text-xs font-semibold text-slate-500 dark:text-slate-400 px-1">
              {t.spaces.yourSpaces}
            </div>
            <div className="max-h-48 overflow-y-auto space-y-1">
              {spaces.map((sp) => {
                const isSelected = sp.id === spaceId;
                return (
                  <button
                    key={sp.id}
                    type="button"
                    data-testid={`space-option-${sp.id}`}
                    onClick={() => {
                      onSelectSpace(sp.id);
                      setIsOpen(false);
                    }}
                    className={`w-full px-2.5 py-2 rounded-lg text-left flex items-center justify-between gap-2 transition-colors ${
                      isSelected
                        ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/70 text-slate-700 dark:text-slate-200 border border-transparent'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold truncate flex items-center gap-1.5">
                        <span className="truncate">{sp.name}</span>
                        {sp.is_empty && (
                          <span className="text-xs font-medium px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                            {t.spaces.emptyBadge}
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500 dark:text-slate-400">
                        {sp.container_count} {t.spaces.containersCount} &middot; {sp.item_count} {t.spaces.itemsCount}
                      </div>
                    </div>
                    {isSelected && <Check className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0" />}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              data-testid="space-manual-id-toggle"
              onClick={() => setShowManualId((prev) => !prev)}
              className="flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 transition-colors"
            >
              {showManualId ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              <span>{t.spaces.advancedSpaceId}</span>
            </button>

            {showManualId && (
              <form onSubmit={handleManualSwitch} className="mt-2 flex items-center gap-1.5">
                <input
                  type="text"
                  value={manualId}
                  onChange={(e) => setManualId(e.target.value)}
                  data-testid="space-manual-id-input"
                  placeholder={t.spaces.enterSpaceIdPlaceholder}
                  className="flex-1 px-2 py-1 text-xs font-mono rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
                />
                <button
                  type="submit"
                  className="px-2.5 py-1 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                >
                  {t.spaces.applyId}
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
