import React from 'react';
import { Boxes, Home, ListChecks, ShoppingCart, Utensils } from 'lucide-react';
import type { AppModule } from '../components/TodayView';
import { useI18n } from '../i18n/I18nContext';
import type { SpaceModuleKey } from '../types/identity';

interface MobileBottomNavProps {
  activeModule: AppModule;
  enabledModules: SpaceModuleKey[];
  foodAttentionCount: number;
  activeProcurementCount: number;
  onSelectModule: (mod: AppModule) => void;
}

export const MobileBottomNav: React.FC<MobileBottomNavProps> = ({
  activeModule,
  enabledModules,
  foodAttentionCount,
  activeProcurementCount,
  onSelectModule,
}) => {
  const { t } = useI18n();
  const hasModule = (key: SpaceModuleKey) => enabledModules.includes(key);

  const mobileTabClass = (isActive: boolean) =>
    `relative flex-1 flex flex-col items-center justify-center gap-0.5 py-2 transition-colors ${
      isActive
        ? 'text-blue-600 dark:text-blue-400 bg-blue-50/50 dark:bg-blue-950/30'
        : 'text-slate-500 dark:text-slate-400'
    }`;

  return (
    <nav
      aria-label={t.nav.mobileNavLabel}
      data-testid="mobile-bottom-nav"
      className="lg:hidden shrink-0 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 flex items-stretch text-[11px] font-semibold z-20"
    >
      <button
        type="button"
        data-testid="mobile-tab-today"
        onClick={() => onSelectModule('today')}
        className={mobileTabClass(activeModule === 'today')}
      >
        <Home className="w-4 h-4" />
        <span>{t.nav.todayShort}</span>
      </button>

      {hasModule('inventory') && (
        <button
          type="button"
          data-testid="mobile-tab-inventory"
          onClick={() => onSelectModule('inventory')}
          className={mobileTabClass(activeModule === 'inventory')}
        >
          <Boxes className="w-4 h-4" />
          <span>{t.nav.inventoryShort}</span>
        </button>
      )}

      {hasModule('food') && (
        <button
          type="button"
          data-testid="mobile-tab-food"
          onClick={() => onSelectModule('food')}
          className={mobileTabClass(activeModule === 'food')}
        >
          <div className="relative">
            <Utensils className="w-4 h-4" />
            {foodAttentionCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[10px] font-bold rounded-full bg-amber-600 text-white">
                {foodAttentionCount}
              </span>
            )}
          </div>
          <span>{t.nav.foodShort}</span>
        </button>
      )}

      {hasModule('tasks') && (
        <button
          type="button"
          data-testid="mobile-tab-tasks"
          onClick={() => onSelectModule('tasks')}
          className={mobileTabClass(activeModule === 'tasks')}
        >
          <ListChecks className="w-4 h-4" />
          <span>{t.nav.tasksShort}</span>
        </button>
      )}

      {hasModule('procurement') && (
        <button
          type="button"
          data-testid="mobile-tab-procurement"
          onClick={() => onSelectModule('procurement')}
          className={mobileTabClass(activeModule === 'procurement')}
        >
          <div className="relative">
            <ShoppingCart className="w-4 h-4" />
            {activeProcurementCount > 0 && (
              <span className="absolute -top-1.5 -right-2.5 px-1 min-w-[16px] text-center text-[10px] font-bold rounded-full bg-blue-600 text-white">
                {activeProcurementCount}
              </span>
            )}
          </div>
          <span>{t.nav.procurementShort}</span>
        </button>
      )}
    </nav>
  );
};
