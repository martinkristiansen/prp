import React from 'react';
import {
  Activity,
  Boxes,
  Home,
  ListChecks,
  Moon,
  Search,
  ShoppingCart,
  Sun,
  Trophy,
  UserCheck,
  Utensils,
} from 'lucide-react';
import type { AppModule } from '../components/TodayView';
import { HeaderMoreMenu } from '../components/HeaderMoreMenu';
import { SpaceSwitcher } from '../components/SpaceSwitcher';
import { useI18n } from '../i18n/I18nContext';
import type { CurrentUser, RewardSummary, SpaceModuleKey, SpaceSummary } from '../types/domain';

interface AppHeaderProps {
  activeModule: AppModule;
  enabledModules: SpaceModuleKey[];
  foodAttentionCount: number;
  activeProcurementCount: number;
  spaceId: string;
  spaces: SpaceSummary[];
  currentUser: CurrentUser | null;
  rewardSummary: RewardSummary | null;
  currentUserBalance: number;
  isRewardsLoading: boolean;
  isTreeLoading: boolean;
  isSeedingCatalog: boolean;
  isRewardsOpen: boolean;
  isActivityOpen: boolean;
  isDarkMode: boolean;
  canWrite: boolean;
  canImportHA: boolean;
  onSelectModule: (mod: AppModule) => void;
  onOpenGlobalSearch: () => void;
  onSelectSpace: (spaceId: string) => void;
  onToggleRewards: () => void;
  onToggleActivity: () => void;
  onToggleDarkMode: () => void;
  onRefreshAll: () => void;
  onOpenCreateSpace: () => void;
  onOpenSpaceModules: () => void;
  onOpenPeople: () => void;
  onOpenHAImport: () => void;
  onSeedCatalog: () => void;
  onOpenItemTemplates: () => void;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  activeModule,
  enabledModules,
  foodAttentionCount,
  activeProcurementCount,
  spaceId,
  spaces,
  currentUser,
  rewardSummary,
  currentUserBalance,
  isRewardsLoading,
  isTreeLoading,
  isSeedingCatalog,
  isRewardsOpen,
  isActivityOpen,
  isDarkMode,
  canWrite,
  canImportHA,
  onSelectModule,
  onOpenGlobalSearch,
  onSelectSpace,
  onToggleRewards,
  onToggleActivity,
  onToggleDarkMode,
  onRefreshAll,
  onOpenCreateSpace,
  onOpenSpaceModules,
  onOpenPeople,
  onOpenHAImport,
  onSeedCatalog,
  onOpenItemTemplates,
}) => {
  const { t } = useI18n();
  const hasModule = (key: SpaceModuleKey) => enabledModules.includes(key);
  const canSearchItems = hasModule('inventory') || hasModule('food');

  const navTabClass = (isActive: boolean) =>
    `inline-flex items-center gap-1.5 px-2 xl:px-2.5 py-1 rounded-md font-semibold whitespace-nowrap transition-colors ${
      isActive
        ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
        : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
    }`;

  return (
    <header className="h-14 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-3 xl:px-4 2xl:px-6 flex items-center justify-between gap-2 xl:gap-3 shrink-0 shadow-sm z-10 transition-colors">
      <div className="flex items-center gap-2 2xl:gap-3 min-w-0">
        <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm shrink-0">
          <Boxes className="w-5 h-5" />
        </div>
        <div className="hidden 2xl:block shrink-0">
          <h1 className="text-sm font-bold text-slate-900 dark:text-slate-100 leading-tight whitespace-nowrap">
            {t.common.appName}
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap">
            {t.common.appSubtitle}
          </p>
        </div>

        {/* Primary Module Switcher (filtered by active Space modules) */}
        <div
          data-testid="module-switcher"
          className="hidden lg:flex ml-1 2xl:ml-3 items-center p-0.5 rounded-lg bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs max-w-full overflow-x-auto"
        >
          <button
            type="button"
            data-testid="module-tab-today"
            onClick={() => onSelectModule('today')}
            className={navTabClass(activeModule === 'today')}
          >
            <Home className="w-3.5 h-3.5 shrink-0" />
            <span className="xl:hidden">{t.nav.todayShort}</span>
            <span className="hidden xl:inline">{t.nav.today}</span>
          </button>

          {hasModule('inventory') && (
            <button
              type="button"
              data-testid="module-tab-inventory"
              onClick={() => onSelectModule('inventory')}
              className={navTabClass(activeModule === 'inventory')}
            >
              <Boxes className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.inventoryShort}</span>
              <span className="hidden xl:inline">{t.nav.inventory}</span>
            </button>
          )}

          {hasModule('food') && (
            <button
              type="button"
              data-testid="module-tab-food"
              onClick={() => onSelectModule('food')}
              className={navTabClass(activeModule === 'food')}
            >
              <Utensils className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.foodShort}</span>
              <span className="hidden xl:inline">{t.nav.food}</span>
              {foodAttentionCount > 0 && (
                <span
                  data-testid="food-badge-count"
                  className="text-xs font-semibold px-1.5 rounded-full bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300"
                >
                  {foodAttentionCount}
                </span>
              )}
            </button>
          )}

          {hasModule('tasks') && (
            <button
              type="button"
              data-testid="module-tab-tasks"
              onClick={() => onSelectModule('tasks')}
              className={navTabClass(activeModule === 'tasks')}
            >
              <ListChecks className="w-3.5 h-3.5 shrink-0" />
              <span className="xl:hidden">{t.nav.tasksShort}</span>
              <span className="hidden xl:inline">{t.nav.tasks}</span>
            </button>
          )}

          {hasModule('procurement') && (
            <button
              type="button"
              data-testid="module-tab-procurement"
              onClick={() => onSelectModule('procurement')}
              className={navTabClass(activeModule === 'procurement')}
            >
              <ShoppingCart className="w-3.5 h-3.5 shrink-0" />
              <span>{t.nav.procurement}</span>
              {activeProcurementCount > 0 && (
                <span
                  data-testid="procurement-badge-count"
                  className="text-xs font-semibold px-1.5 rounded-full bg-blue-100 dark:bg-blue-950/80 text-blue-700 dark:text-blue-300"
                >
                  {activeProcurementCount}
                </span>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Right Header Controls */}
      <div
        data-testid="header-right-controls"
        className="flex items-center gap-1.5 xl:gap-2 2xl:gap-2.5 text-xs shrink-0"
      >
        {canSearchItems && (
          <button
            onClick={onOpenGlobalSearch}
            className="flex items-center gap-1.5 px-2 xl:px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 text-xs whitespace-nowrap shrink-0 transition-colors group"
            title={t.nav.searchShortcutTitle}
          >
            <Search className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 dark:group-hover:text-slate-300 shrink-0" />
            <span className="hidden 2xl:inline">{t.nav.searchItems}</span>
            <kbd className="hidden xl:inline-flex items-center text-[11px] font-mono px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
              Ctrl K
            </kbd>
          </button>
        )}

        <SpaceSwitcher spaceId={spaceId} spaces={spaces} onSelectSpace={onSelectSpace} />

        <div
          data-testid="current-user-badge"
          title={currentUser ? `${currentUser.display_name || currentUser.email} (${currentUser.role})` : t.common.loading}
          className="flex items-center gap-1.5 px-2 xl:px-2.5 py-1.5 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-700 dark:text-slate-200 font-medium whitespace-nowrap shrink-0"
        >
          <UserCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
          <span className="hidden sm:inline max-w-[95px] xl:max-w-[150px] 2xl:max-w-[200px] truncate">
            {currentUser?.display_name || currentUser?.email || '…'}
          </span>
        </div>

        {hasModule('tasks') && (
          <button
            type="button"
            onClick={onToggleRewards}
            data-testid="rewards-panel-toggle"
            aria-pressed={isRewardsOpen}
            aria-expanded={isRewardsOpen}
            aria-label={isRewardsOpen ? t.nav.hideRewards : t.nav.showRewards}
            title={isRewardsOpen ? t.nav.hideRewards : t.nav.showRewards}
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-semibold whitespace-nowrap shrink-0 transition-colors ${
              isRewardsOpen
                ? 'border-blue-300 dark:border-blue-700 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <Trophy className="w-3.5 h-3.5 text-amber-500 dark:text-amber-400 shrink-0" />
            <span>{isRewardsLoading && !rewardSummary ? '… p' : `${currentUserBalance} p`}</span>
          </button>
        )}

        <button
          type="button"
          onClick={onToggleActivity}
          data-testid="activity-feed-toggle"
          aria-pressed={isActivityOpen}
          aria-expanded={isActivityOpen}
          aria-label={isActivityOpen ? t.nav.hideActivity : t.nav.showActivity}
          title={isActivityOpen ? t.nav.hideActivity : t.nav.showActivity}
          className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border font-medium whitespace-nowrap shrink-0 transition-colors ${
            isActivityOpen
              ? 'border-blue-200 dark:border-blue-800/80 bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
              : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
          }`}
        >
          <Activity className="w-3.5 h-3.5 shrink-0" />
          <span className="hidden xl:inline">{t.nav.activity}</span>
        </button>

        <button
          type="button"
          onClick={onToggleDarkMode}
          data-testid="theme-toggle"
          aria-label={isDarkMode ? t.nav.switchToLight : t.nav.switchToDark}
          title={isDarkMode ? t.nav.switchToLight : t.nav.switchToDark}
          className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white shrink-0 transition-colors"
        >
          {isDarkMode ? (
            <Sun className="w-3.5 h-3.5 text-amber-400" />
          ) : (
            <Moon className="w-3.5 h-3.5" />
          )}
        </button>

        <HeaderMoreMenu
          canImportHA={canImportHA}
          canSeedCatalog={canWrite}
          isRefreshing={isTreeLoading || isRewardsLoading}
          isSeeding={isSeedingCatalog}
          enabledModules={enabledModules}
          onRefreshAll={onRefreshAll}
          onOpenCreateSpace={onOpenCreateSpace}
          onOpenSpaceModules={onOpenSpaceModules}
          onOpenPeople={onOpenPeople}
          onOpenHAImport={onOpenHAImport}
          onSeedCatalog={onSeedCatalog}
          onOpenItemTemplates={onOpenItemTemplates}
        />
      </div>
    </header>
  );
};
