import React from 'react';
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react';

export const DEFAULT_CATEGORIES = [
  'Klesvask',
  'Kjøkken',
  'Bad & VVS',
  'Vaskerom',
  'Teknisk',
  'Inneklima',
  'Soverom',
  'Sikkerhet',
  'Utendørs',
  'Hverdag',
];

export const RRULE_PRESETS: Array<{ label: string; rrule: string }> = [
  { label: 'Hver dag (DAILY)', rrule: 'FREQ=DAILY' },
  { label: 'Hver søndag (WEEKLY;BYDAY=SU)', rrule: 'FREQ=WEEKLY;BYDAY=SU' },
  { label: 'Hver mandag (WEEKLY;BYDAY=MO)', rrule: 'FREQ=WEEKLY;BYDAY=MO' },
  { label: 'Hver onsdag (WEEKLY;BYDAY=WE)', rrule: 'FREQ=WEEKLY;BYDAY=WE' },
  { label: 'Månedlig (MONTHLY)', rrule: 'FREQ=MONTHLY' },
  { label: 'Kvartalsvis (MONTHLY;INTERVAL=3)', rrule: 'FREQ=MONTHLY;INTERVAL=3' },
  { label: 'Halvårlig (MONTHLY;INTERVAL=6)', rrule: 'FREQ=MONTHLY;INTERVAL=6' },
  { label: 'Årlig i oktober (YEARLY;BYMONTH=10)', rrule: 'FREQ=YEARLY;BYMONTH=10' },
];

export function computeBasePoints(minutes: number, difficulty: number): number {
  return Math.round(minutes * (1 + (difficulty - 1) * 0.25));
}

interface KcsListSectionProps {
  title: string;
  icon: React.ReactNode;
  items: string[];
  draftValue: string;
  placeholder: string;
  accentBorderClass?: string;
  reorderable?: boolean;
  onChangeItems: (next: string[]) => void;
  onChangeDraft: (val: string) => void;
}

export const KcsListSection: React.FC<KcsListSectionProps> = ({
  title,
  icon,
  items,
  draftValue,
  placeholder,
  accentBorderClass = 'border-slate-200 dark:border-slate-700',
  reorderable = false,
  onChangeItems,
  onChangeDraft,
}) => {
  const handleAddDraft = () => {
    const cleaned = draftValue.trim();
    if (!cleaned) return;
    onChangeItems([...items, cleaned]);
    onChangeDraft('');
  };

  const handleUpdateAt = (idx: number, val: string) => {
    const next = [...items];
    next[idx] = val;
    onChangeItems(next);
  };

  const handleMove = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= items.length) return;
    const next = [...items];
    const [moved] = next.splice(idx, 1);
    next.splice(target, 0, moved);
    onChangeItems(next);
  };

  const handleRemoveAt = (idx: number) => {
    onChangeItems(items.filter((_, i) => i !== idx));
  };

  return (
    <div className={`p-3 rounded-xl border bg-slate-50/70 dark:bg-slate-800/40 space-y-2 ${accentBorderClass}`}>
      <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-200">
        {icon}
        <span>{title}</span>
        <span className="text-[11px] font-normal text-slate-400">({items.length})</span>
      </div>

      {items.length > 0 && (
        <div className="space-y-1.5">
          {items.map((entry, idx) => (
            <div key={idx} className="flex items-center gap-1.5">
              {reorderable && (
                <span className="text-[11px] font-mono text-slate-400 w-5 text-right shrink-0">
                  {idx + 1}.
                </span>
              )}
              <input
                type="text"
                value={entry}
                onChange={(e) => handleUpdateAt(idx, e.target.value)}
                className="flex-1 px-2.5 py-1 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              />
              {reorderable && (
                <>
                  <button
                    type="button"
                    disabled={idx === 0}
                    onClick={() => handleMove(idx, -1)}
                    title="Flytt opp"
                    className="p-1 rounded border border-slate-200 dark:border-slate-700 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30"
                  >
                    <ArrowUp className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    disabled={idx === items.length - 1}
                    onClick={() => handleMove(idx, 1)}
                    title="Flytt ned"
                    className="p-1 rounded border border-slate-200 dark:border-slate-700 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-30"
                  >
                    <ArrowDown className="w-3 h-3" />
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => handleRemoveAt(idx)}
                title="Fjern"
                className="p-1 rounded border border-slate-200 dark:border-slate-700 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/50"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex gap-1.5">
        <input
          type="text"
          value={draftValue}
          onChange={(e) => onChangeDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              handleAddDraft();
            }
          }}
          placeholder={placeholder}
          className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
        />
        <button
          type="button"
          onClick={handleAddDraft}
          disabled={!draftValue.trim()}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40 text-slate-700 dark:text-slate-200 transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Legg til
        </button>
      </div>
    </div>
  );
};

