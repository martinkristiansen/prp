import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CheckCircle2,
  CheckSquare,
  Clock,
  GitBranch,
  Package,
  Plus,
  ShieldCheck,
  Square,
  Wrench,
  X,
} from 'lucide-react';
import { MemberRewardBalance, TaskCompletePayload, TaskInstance } from '../types/domain';
import { useModalEscape } from '../utils/useModalEscape';

interface TaskCompletionModalProps {
  instance: TaskInstance | null;
  members?: MemberRewardBalance[];
  onClose: () => void;
  onSubmit: (instanceId: string, payload: TaskCompletePayload) => Promise<void>;
}

export const TaskCompletionModal: React.FC<TaskCompletionModalProps> = ({
  instance,
  members = [],
  onClose,
  onSubmit,
}) => {
  const [checkedSteps, setCheckedSteps] = useState<Record<number, boolean>>({});
  const [actualMinutes, setActualMinutes] = useState<string>('10');
  const [updateEstimate, setUpdateEstimate] = useState<boolean>(false);
  const [beneficiaryProfileId, setBeneficiaryProfileId] = useState<string>('');
  const [completionNotes, setCompletionNotes] = useState<string>('');
  const [appendStep, setAppendStep] = useState<string>('');
  const [appendPitfall, setAppendPitfall] = useState<string>('');
  const [appendEquipment, setAppendEquipment] = useState<string>('');
  const [markVerified, setMarkVerified] = useState<boolean>(false);
  const [selectedOptionalRules, setSelectedOptionalRules] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (instance) {
      setCheckedSteps({});
      setActualMinutes(String(instance.estimated_minutes || 10));
      setUpdateEstimate(false);
      setBeneficiaryProfileId(instance.assigned_profile_id || '');
      setCompletionNotes('');
      setAppendStep('');
      setAppendPitfall('');
      setAppendEquipment('');
      setMarkVerified(false);
      setSelectedOptionalRules([]);
      setError(null);
    }
  }, [instance]);

  useModalEscape(Boolean(instance), onClose, isSubmitting);

  if (!instance) return null;

  const steps = instance.knowledge_content?.steps || [];
  const pitfalls = instance.knowledge_content?.pitfalls || [];
  const equipmentNotes = instance.knowledge_content?.equipment_notes || [];
  const requirements = instance.resource_requirements || [];
  const optionalFollowUps = instance.optional_follow_ups || [];

  const toggleStep = (idx: number) => {
    setCheckedSteps((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const toggleOptionalRule = (ruleId: string) => {
    setSelectedOptionalRules((prev) =>
      prev.includes(ruleId) ? prev.filter((id) => id !== ruleId) : [...prev, ruleId]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const parsedMinutes = parseInt(actualMinutes, 10);
    if (actualMinutes.trim() && (Number.isNaN(parsedMinutes) || parsedMinutes < 1)) {
      setError('Faktisk tid må være minst 1 minutt.');
      return;
    }

    setIsSubmitting(true);
    try {
      const payload: TaskCompletePayload = {
        beneficiary_profile_id: beneficiaryProfileId || undefined,
        actual_minutes: Number.isNaN(parsedMinutes) ? undefined : parsedMinutes,
        update_estimate: updateEstimate,
        completion_notes: completionNotes.trim() || undefined,
        append_step: appendStep.trim() || undefined,
        append_pitfall: appendPitfall.trim() || undefined,
        append_equipment_note: appendEquipment.trim() || undefined,
        mark_verified: markVerified,
        triggered_optional_rules: selectedOptionalRules,
      };
      await onSubmit(instance.id, payload);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke fullføre oppgaven.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const basePts = instance.base_points ?? 10;
  const projectedPts = instance.is_chained_deadline_bonus_eligible
    ? Math.round(basePts * 1.2)
    : basePts;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-xs p-4">
      <div className="w-full max-w-2xl max-h-[90vh] flex flex-col bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-start justify-between gap-4 bg-slate-50/70 dark:bg-slate-900">
          <div>
            <div className="flex items-center gap-2 flex-wrap mb-1">
              {instance.category && (
                <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-blue-50 dark:bg-blue-950/70 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800">
                  {instance.category}
                </span>
              )}
              <span
                className={`px-2 py-0.5 text-[11px] font-semibold rounded-md border ${
                  instance.knowledge_status === 'VERIFIED'
                    ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800'
                    : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800'
                }`}
              >
                KCS: {instance.knowledge_status || 'DRAFT'}
              </span>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold rounded-md bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                <Award className="w-3 h-3" />
                {projectedPts} p
                {instance.is_chained_deadline_bonus_eligible && ' (+20% fristbonus!)'}
              </span>
            </div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {instance.task_title || 'Fullfør oppgave'}
            </h2>
            {instance.parent_task_title && (
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 flex items-center gap-1">
                <GitBranch className="w-3.5 h-3.5 text-indigo-500" />
                Oppfølging etter: {instance.parent_task_title}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            aria-label="Lukk"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <form onSubmit={handleSubmit} className="flex-1 overflow-y-auto p-5 space-y-5">
          {error && (
            <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/70 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
              {error}
            </div>
          )}

          {/* KCS Pitfalls Warning */}
          {pitfalls.length > 0 && (
            <div className="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/70 space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs font-bold text-amber-800 dark:text-amber-300">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>Fallgruver & Viktig å huske</span>
              </div>
              <ul className="list-disc list-inside text-xs text-amber-900 dark:text-amber-200 space-y-1">
                {pitfalls.map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Equipment Notes & Linked Inventory Resources */}
          {(equipmentNotes.length > 0 || requirements.length > 0) && (
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-2.5">
              <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-200">
                <Wrench className="w-3.5 h-3.5 text-slate-500" />
                <span>Utstyr & Forbruksmateriell</span>
              </div>
              {equipmentNotes.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {equipmentNotes.map((eq, i) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 rounded-md text-xs bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300"
                    >
                      {eq}
                    </span>
                  ))}
                </div>
              )}
              {requirements.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  {requirements.map((req) => (
                    <div
                      key={req.id}
                      className="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700"
                    >
                      <span className="flex items-center gap-1.5 font-medium text-slate-800 dark:text-slate-200">
                        <Package className="w-3.5 h-3.5 text-blue-500" />
                        {req.resource_name || req.resource_id} ({req.quantity_needed} {req.unit || 'pcs'})
                      </span>
                      <span className="text-[11px] text-slate-500 dark:text-slate-400">
                        Lager: {req.available_quantity ?? '?'} {req.unit || 'pcs'}
                        {req.is_consumable && (
                          <span className="ml-2 text-amber-600 dark:text-amber-400 font-semibold">
                            • Trekkes ved fullføring
                          </span>
                        )}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Interactive Checklist */}
          {steps.length > 0 && (
            <div className="space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-200">
                <BookOpen className="w-3.5 h-3.5 text-blue-500" />
                <span>Sjekkliste ({Object.values(checkedSteps).filter(Boolean).length}/{steps.length})</span>
              </div>
              <div className="space-y-1.5">
                {steps.map((step, idx) => {
                  const isDone = Boolean(checkedSteps[idx]);
                  return (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => toggleStep(idx)}
                      className={`w-full text-left flex items-start gap-2.5 p-2.5 rounded-lg border text-xs transition-colors ${
                        isDone
                          ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800/60 text-slate-500 dark:text-slate-400 line-through'
                          : 'bg-white dark:bg-slate-800/60 border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800'
                      }`}
                    >
                      {isDone ? (
                        <CheckSquare className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
                      ) : (
                        <Square className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                      )}
                      <span>{step}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Optional Follow-ups */}
          {optionalFollowUps.length > 0 && (
            <div className="space-y-2 p-3.5 rounded-xl bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800/60">
              <div className="flex items-center gap-1.5 text-xs font-bold text-indigo-800 dark:text-indigo-300">
                <GitBranch className="w-3.5 h-3.5" />
                <span>Valgfrie oppfølgingsoppgaver</span>
              </div>
              {optionalFollowUps.map((rule) => (
                <label
                  key={rule.id}
                  className="flex items-center gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={selectedOptionalRules.includes(rule.id)}
                    onChange={() => toggleOptionalRule(rule.id)}
                    className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>
                    Start oppfølging: <strong>{rule.target_task_title || rule.target_task_def_id}</strong>
                    {rule.delay_minutes > 0 ? ` (klar om ${rule.delay_minutes} min)` : ' (klar umiddelbart)'}
                  </span>
                </label>
              ))}
            </div>
          )}

          {/* Actual Time & Notes */}
          {members.some((m) => Boolean(m.profile_id)) && (
            <div>
              <label
                htmlFor="task-complete-beneficiary"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
              >
                Krediter poeng til (valgfritt)
              </label>
              <select
                id="task-complete-beneficiary"
                value={beneficiaryProfileId}
                onChange={(e) => setBeneficiaryProfileId(e.target.value)}
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              >
                <option value="">Standard (deg selv / tildelt profil)</option>
                {members
                  .filter((m): m is MemberRewardBalance & { profile_id: string } => Boolean(m.profile_id))
                  .map((m) => (
                    <option key={m.profile_id} value={m.profile_id}>
                      {m.display_name}
                      {m.is_linked === false ? ` (${m.profile_kind === 'GUEST' ? 'Gjest' : 'Passiv'})` : ''}
                    </option>
                  ))}
              </select>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1 border-t border-slate-100 dark:border-slate-800">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  Faktisk tidsbruk (minutter)
                </span>
              </label>
              <input
                type="number"
                min={1}
                value={actualMinutes}
                onChange={(e) => setActualMinutes(e.target.value)}
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
              <label className="mt-2 inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer">
                <input
                  type="checkbox"
                  checked={updateEstimate}
                  onChange={(e) => setUpdateEstimate(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600"
                />
                <span>Oppdater standard estimat på malen ({instance.estimated_minutes ?? 10} min)</span>
              </label>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Fullføringsnotat (valgfritt)
              </label>
              <textarea
                rows={2}
                value={completionNotes}
                onChange={(e) => setCompletionNotes(e.target.value)}
                placeholder="Hvordan gikk oppgaven? Eventuelle observasjoner..."
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
              />
            </div>
          </div>

          {/* Inline KCS Improvement */}
          <div className="p-3.5 rounded-xl bg-blue-50/50 dark:bg-blue-950/20 border border-blue-200/80 dark:border-blue-900/60 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-blue-900 dark:text-blue-200 flex items-center gap-1.5">
                <Plus className="w-3.5 h-3.5" />
                Forbedre kunnskapsbasen (KCS) i farten
              </span>
              {instance.knowledge_status !== 'VERIFIED' && (
                <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={markVerified}
                    onChange={(e) => setMarkVerified(e.target.checked)}
                    className="rounded border-emerald-400 text-emerald-600"
                  />
                  <ShieldCheck className="w-3.5 h-3.5" />
                  <span>Merk som VERIFIED</span>
                </label>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <input
                type="text"
                value={appendStep}
                onChange={(e) => setAppendStep(e.target.value)}
                placeholder="+ Nytt sjekkliste-steg..."
                className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
              />
              <input
                type="text"
                value={appendPitfall}
                onChange={(e) => setAppendPitfall(e.target.value)}
                placeholder="+ Ny fallgruve / advarsel..."
                className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
              />
              <input
                type="text"
                value={appendEquipment}
                onChange={(e) => setAppendEquipment(e.target.value)}
                placeholder="+ Nytt utstyrstips..."
                className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
              />
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white shadow-xs transition-colors"
            >
              <CheckCircle2 className="w-4 h-4" />
              {isSubmitting ? 'Lagrer...' : `Fullfør (+${projectedPts} p)`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
