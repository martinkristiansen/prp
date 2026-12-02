import React from 'react';

export interface SegmentedTabItem<T extends string> {
  id: T;
  label: string;
  count?: number;
  icon?: React.ReactNode;
  testId?: string;
}

interface SegmentedTabsProps<T extends string> {
  items: SegmentedTabItem<T>[];
  activeId: T;
  onChange: (id: T) => void;
}

export function SegmentedTabs<T extends string>({
  items,
  activeId,
  onChange,
}: SegmentedTabsProps<T>) {
  return (
    <div className="inline-flex flex-wrap items-center p-1 rounded-xl bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs">
      {items.map((item) => {
        const isActive = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            data-testid={item.testId}
            onClick={() => onChange(item.id)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg font-semibold transition-colors ${
              isActive
                ? 'bg-white dark:bg-slate-900 text-blue-600 dark:text-blue-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            {item.icon}
            <span>{item.label}</span>
            {item.count !== undefined && (
              <span
                className={`text-xs ${
                  isActive
                    ? 'text-blue-500 dark:text-blue-400'
                    : 'text-slate-400 dark:text-slate-500'
                }`}
              >
                ({item.count})
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
