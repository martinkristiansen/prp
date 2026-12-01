import React, { useEffect, useRef, useState } from 'react';
import { Home, Layers, MoreVertical, RefreshCw, Sparkles } from 'lucide-react';

interface HeaderMoreMenuProps {
  canImportHA: boolean;
  canSeedCatalog: boolean;
  isRefreshing: boolean;
  isSeeding: boolean;
  onRefreshAll: () => void | Promise<void>;
  onOpenHAImport: () => void;
  onSeedCatalog: () => void | Promise<void>;
  onOpenItemTemplates?: () => void;
}

export const HeaderMoreMenu: React.FC<HeaderMoreMenuProps> = ({
  canImportHA,
  canSeedCatalog,
  isRefreshing,
  isSeeding,
  onRefreshAll,
  onOpenHAImport,
  onSeedCatalog,
  onOpenItemTemplates,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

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

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        data-testid="header-more-menu-toggle"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label="Mer-meny"
        title="Mer"
        className={`p-1.5 rounded-lg border transition-colors ${
          isOpen
            ? 'border-slate-300 dark:border-slate-600 bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white'
            : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white'
        }`}
      >
        <MoreVertical className="w-3.5 h-3.5" />
      </button>

      {isOpen && (
        <div
          role="menu"
          aria-label="Flere handlinger"
          data-testid="header-more-menu"
          className="absolute right-0 mt-1.5 w-64 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl py-1.5 z-50"
        >
          <button
            type="button"
            role="menuitem"
            data-testid="more-menu-refresh"
            disabled={isRefreshing}
            onClick={() => {
              setIsOpen(false);
              void onRefreshAll();
            }}
            className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 disabled:opacity-50 transition-colors"
          >
            <RefreshCw
              className={`w-4 h-4 mt-0.5 text-slate-600 dark:text-slate-300 shrink-0 ${
                isRefreshing ? 'animate-spin' : ''
              }`}
            />
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                Oppdater data
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Lager, oppgaver, poeng og aktivitet
              </div>
            </div>
          </button>

          <div
            role="separator"
            className="my-1 border-t border-slate-100 dark:border-slate-800"
          />

          <button
            type="button"
            role="menuitem"
            data-testid="more-menu-import-ha"
            disabled={!canImportHA}
            title={
              !canImportHA
                ? 'Krever OWNER-tilgang (space:import)'
                : 'Importer områder og enheter fra Home Assistant'
            }
            onClick={() => {
              if (!canImportHA) return;
              setIsOpen(false);
              onOpenHAImport();
            }}
            className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-sky-50/80 dark:hover:bg-sky-950/50 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
          >
            <Home className="w-4 h-4 mt-0.5 text-sky-600 dark:text-sky-400 shrink-0" />
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                Import HA
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Home Assistant områder og enheter
              </div>
            </div>
          </button>

          <button
            type="button"
            role="menuitem"
            data-testid="more-menu-seed-catalog"
            disabled={!canSeedCatalog || isSeeding}
            title={
              !canSeedCatalog
                ? 'Krever skrivetilgang (space:write)'
                : 'Legg inn standard husarbeid- og klesvaskmaler'
            }
            onClick={() => {
              if (!canSeedCatalog || isSeeding) return;
              setIsOpen(false);
              void onSeedCatalog();
            }}
            className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-indigo-50/80 dark:hover:bg-indigo-950/50 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
          >
            <Sparkles className="w-4 h-4 mt-0.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
            <div className="min-w-0">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                {isSeeding ? 'Seeder katalog...' : 'Seed standardkatalog'}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                Husarbeid-, KCS- og kjedemaler
              </div>
            </div>
          </button>

          {onOpenItemTemplates && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-item-templates"
              onClick={() => {
                setIsOpen(false);
                onOpenItemTemplates();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-indigo-50/80 dark:hover:bg-indigo-950/50 transition-colors"
            >
              <Layers className="w-4 h-4 mt-0.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  Gjenstandsmaler
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  Blueprints for rask registrering
                </div>
              </div>
            </button>
          )}
        </div>
      )}
    </div>
  );
};
