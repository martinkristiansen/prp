import React from 'react';
import { Repeat } from 'lucide-react';
import type { RecurrenceMode } from '../../types/domain';

export type RecurrenceSelection = 'NONE' | RecurrenceMode;

export const RRULE_PRESETS: Array<{ label: string; rrule: string }> = [
  { label: 'Hver dag', rrule: 'FREQ=DAILY;INTERVAL=1' },
  { label: 'Hver søndag', rrule: 'FREQ=WEEKLY;BYDAY=SU' },
  { label: 'Hver mandag', rrule: 'FREQ=WEEKLY;BYDAY=MO' },
  { label: 'Annenhver uke (søndag)', rrule: 'FREQ=WEEKLY;INTERVAL=2;BYDAY=SU' },
  { label: '1. hver måned', rrule: 'FREQ=MONTHLY;BYMONTHDAY=1' },
];

interface TaskDefRecurrenceSectionProps {
  recurrenceMode: RecurrenceSelection;
  intervalDays: string;
  triggerCondition: string;
  gracePeriodDays: string;
  rruleString: string;
  onChangeRecurrenceMode: (val: RecurrenceSelection) => void;
  onChangeIntervalDays: (val: string) => void;
  onChangeTriggerCondition: (val: string) => void;
  onChangeGracePeriodDays: (val: string) => void;
  onChangeRruleString: (val: string) => void;
}

export const TaskDefRecurrenceSection: React.FC<TaskDefRecurrenceSectionProps> = ({
  recurrenceMode,
  intervalDays,
  triggerCondition,
  gracePeriodDays,
  rruleString,
  onChangeRecurrenceMode,
  onChangeIntervalDays,
  onChangeTriggerCondition,
  onChangeGracePeriodDays,
  onChangeRruleString,
}) => {
  return (
    <div className="space-y-3 border-t border-slate-200 dark:border-slate-800 pt-4">
      <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200">
        <Repeat className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
        Gjentakelse (Recurrence Engine)
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
            Rytme-modus
          </label>
          <select
            value={recurrenceMode}
            onChange={(e) => onChangeRecurrenceMode(e.target.value as RecurrenceSelection)}
            className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
          >
            <option value="NONE">Ingen automatisk gjentakelse</option>
            <option value="FLOATING">FLOATING — Dynamisk fra fullføring</option>
            <option value="FIXED">FIXED — Fast kalender (RRULE)</option>
            <option value="TRIGGER">TRIGGER — Ved behov / Kjedet</option>
          </select>
        </div>

        {recurrenceMode === 'FLOATING' && (
          <div>
            <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Intervall (antall dager etter fullføring)
            </label>
            <input
              type="number"
              min={1}
              value={intervalDays}
              onChange={(e) => onChangeIntervalDays(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
            />
          </div>
        )}

        {recurrenceMode === 'TRIGGER' && (
          <div>
            <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Utløserbetingelse
            </label>
            <input
              type="text"
              value={triggerCondition}
              onChange={(e) => onChangeTriggerCondition(e.target.value)}
              placeholder="F.eks. Ved behov / Kjedet"
              className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
            />
          </div>
        )}

        {recurrenceMode !== 'NONE' && (
          <div>
            <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Fristmargin (grace_period_days)
            </label>
            <input
              type="number"
              min={0}
              value={gracePeriodDays}
              onChange={(e) => onChangeGracePeriodDays(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
            />
          </div>
        )}
      </div>

      {recurrenceMode === 'FIXED' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700">
          <div>
            <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Hurtigvalg
            </label>
            <select
              value={RRULE_PRESETS.some((p) => p.rrule === rruleString) ? rruleString : ''}
              onChange={(e) => {
                if (e.target.value) onChangeRruleString(e.target.value);
              }}
              className="w-full px-2.5 py-1.5 text-xs bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg"
            >
              <option value="">Egendefinert RRULE...</option>
              {RRULE_PRESETS.map((preset) => (
                <option key={preset.rrule} value={preset.rrule}>
                  {preset.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
              RFC 5545 RRULE-streng
            </label>
            <input
              type="text"
              value={rruleString}
              onChange={(e) => onChangeRruleString(e.target.value)}
              placeholder="FREQ=WEEKLY;BYDAY=SU"
              className="w-full px-2.5 py-1.5 text-xs font-mono bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg"
            />
          </div>
        </div>
      )}
    </div>
  );
};
