import React, { useEffect, useRef, useState } from 'react';
import { FolderPlus, Globe, Home, Layers, MoreVertical, RefreshCw, Sliders, Sparkles, Users } from 'lucide-react';
import { useI18n } from '../i18n/I18nContext';
import type { SpaceModuleKey } from '../types/identity';

interface HeaderMoreMenuProps {
  canImportHA: boolean;
  canSeedCatalog: boolean;
  isRefreshing: boolean;
  isSeeding: boolean;
  enabledModules?: SpaceModuleKey[];
  onRefreshAll: () => void | Promise<void>;
  onOpenCreateSpace?: () => void;
  onOpenSpaceModules?: () => void;
  onOpenPeople?: () => void;
  onOpenHAImport: () => void;
  onSeedCatalog: () => void | Promise<void>;
  onOpenItemTemplates?: () => void;
}

export const HeaderMoreMenu: React.FC<HeaderMoreMenuProps> = ({
  canImportHA,
  canSeedCatalog,
  isRefreshing,
  isSeeding,
  enabledModules,
  onRefreshAll,
  onOpenCreateSpace,
  onOpenSpaceModules,
  onOpenPeople,
  onOpenHAImport,
  onSeedCatalog,
  onOpenItemTemplates,
}) => {
  const { locale, setLocale, t } = useI18n();
  const isModuleEnabled = (key: SpaceModuleKey) =>
    !enabledModules || enabledModules.includes(key);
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
        aria-label={t.nav.more}
        title={t.nav.more}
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
          aria-label={t.moreMenu.title}
          data-testid="header-more-menu"
          className="absolute right-0 mt-1.5 w-68 min-w-[17rem] rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl py-1.5 z-50"
        >
          {/* Language Switcher (NO / EN) */}
          <div className="px-3 py-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-200">
              <Globe className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" />
              <span>{t.moreMenu.languageLabel}</span>
            </div>
            <div
              data-testid="locale-toggle"
              className="inline-flex items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs"
            >
              <button
                type="button"
                data-testid="locale-btn-no"
                onClick={() => setLocale('no')}
                className={`px-2 py-0.5 rounded-md font-semibold transition-colors ${
                  locale === 'no'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                NO
              </button>
              <button
                type="button"
                data-testid="locale-btn-en"
                onClick={() => setLocale('en')}
                className={`px-2 py-0.5 rounded-md font-semibold transition-colors ${
                  locale === 'en'
                    ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                EN
              </button>
            </div>
          </div>

          <div
            role="separator"
            className="my-1 border-t border-slate-100 dark:border-slate-800"
          />

          {onOpenCreateSpace && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-new-space"
              disabled={!canSeedCatalog}
              title={!canSeedCatalog ? t.moreMenu.requiresWrite : t.moreMenu.newEmptySpaceDesc}
              onClick={() => {
                if (!canSeedCatalog) return;
                setIsOpen(false);
                onOpenCreateSpace();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
            >
              <FolderPlus className="w-4 h-4 mt-0.5 text-blue-600 dark:text-blue-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {t.moreMenu.newEmptySpace}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {t.moreMenu.newEmptySpaceDesc}
                </div>
              </div>
            </button>
          )}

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
                {t.moreMenu.refreshData}
              </div>
              <div className="text-xs text-slate-500 dark:text-slate-400">
                {t.moreMenu.refreshDataDesc}
              </div>
            </div>
          </button>

          <div
            role="separator"
            className="my-1 border-t border-slate-100 dark:border-slate-800"
          />

          {onOpenPeople && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-people"
              onClick={() => {
                setIsOpen(false);
                onOpenPeople();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 transition-colors"
            >
              <Users className="w-4 h-4 mt-0.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {locale === 'no' ? 'Husstand & personer' : 'Household & People'}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {locale === 'no' ? 'Profiler uten konto og gjester' : 'Passive profiles & guests'}
                </div>
              </div>
            </button>
          )}

          {onOpenSpaceModules && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-space-modules"
              onClick={() => {
                setIsOpen(false);
                onOpenSpaceModules();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 transition-colors"
            >
              <Sliders className="w-4 h-4 mt-0.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {t.moreMenu.spaceModules}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {t.moreMenu.spaceModulesDesc}
                </div>
              </div>
            </button>
          )}

          {isModuleEnabled('integrations') && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-import-ha"
              disabled={!canImportHA}
              title={!canImportHA ? t.moreMenu.requiresOwner : t.moreMenu.importHADesc}
              onClick={() => {
                if (!canImportHA) return;
                setIsOpen(false);
                onOpenHAImport();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
            >
              <Home className="w-4 h-4 mt-0.5 text-sky-600 dark:text-sky-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {t.moreMenu.importHA}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {t.moreMenu.importHADesc}
                </div>
              </div>
            </button>
          )}

          {isModuleEnabled('tasks') && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-seed-catalog"
              disabled={!canSeedCatalog || isSeeding}
              title={!canSeedCatalog ? t.moreMenu.requiresWrite : t.moreMenu.seedCatalogDesc}
              onClick={() => {
                if (!canSeedCatalog || isSeeding) return;
                setIsOpen(false);
                void onSeedCatalog();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
            >
              <Sparkles className="w-4 h-4 mt-0.5 text-indigo-600 dark:text-indigo-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {isSeeding ? t.moreMenu.seedingCatalog : t.moreMenu.seedCatalog}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {t.moreMenu.seedCatalogDesc}
                </div>
              </div>
            </button>
          )}

          {onOpenItemTemplates && (isModuleEnabled('inventory') || isModuleEnabled('food')) && (
            <button
              type="button"
              role="menuitem"
              data-testid="more-menu-item-templates"
              onClick={() => {
                setIsOpen(false);
                onOpenItemTemplates();
              }}
              className="w-full px-3 py-2 text-left flex items-start gap-2.5 hover:bg-slate-50 dark:hover:bg-slate-800/80 transition-colors"
            >
              <Layers className="w-4 h-4 mt-0.5 text-blue-600 dark:text-blue-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">
                  {t.moreMenu.itemTemplates}
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {t.moreMenu.itemTemplatesDesc}
                </div>
              </div>
            </button>
          )}
        </div>
      )}
    </div>
  );
};
