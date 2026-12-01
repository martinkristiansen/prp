import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  BookOpen,
  CheckSquare,
  Edit3,
  Package,
  Plus,
  Repeat,
  Save,
  Trash2,
  Wrench,
  X,
} from 'lucide-react';
import {
  AssignmentMode,
  Container,
  ItemSearchResult,
  ItemTemplate,
  KnowledgeStatus,
  MemberRewardBalance,
  RecurrenceMode,
  TaskDefinition,
  TaskDefinitionCreatePayload,
  TaskDefinitionUpdatePayload,
  TaskResourceRequirementInputPayload,
} from '../types/domain';
import { fetchItemTemplates } from '../api/templates';
import { buildContainerBreadcrumb } from '../utils/hierarchy';
import { useModalEscape } from '../utils/useModalEscape';

interface TaskDefinitionModalProps {
  isOpen: boolean;
  mode: 'create' | 'edit';
  spaceId?: string;
  initialTitle?: string;
  initialContainerId?: string | null;
  initialAssetId?: string | null;
  definition?: TaskDefinition | null;
  categories: string[];
  containers: Container[];
  items: ItemSearchResult[];
  members: MemberRewardBalance[];
  onClose: () => void;
  onSubmitCreate: (payload: TaskDefinitionCreatePayload) => Promise<void>;
  onSubmitUpdate: (taskDefId: string, payload: TaskDefinitionUpdatePayload) => Promise<void>;
}

const DEFAULT_CATEGORIES = [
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

const RRULE_PRESETS: Array<{ label: string; rrule: string }> = [
  { label: 'Hver dag (DAILY)', rrule: 'FREQ=DAILY' },
  { label: 'Hver søndag (WEEKLY;BYDAY=SU)', rrule: 'FREQ=WEEKLY;BYDAY=SU' },
  { label: 'Hver mandag (WEEKLY;BYDAY=MO)', rrule: 'FREQ=WEEKLY;BYDAY=MO' },
  { label: 'Hver onsdag (WEEKLY;BYDAY=WE)', rrule: 'FREQ=WEEKLY;BYDAY=WE' },
  { label: 'Månedlig (MONTHLY)', rrule: 'FREQ=MONTHLY' },
  { label: 'Kvartalsvis (MONTHLY;INTERVAL=3)', rrule: 'FREQ=MONTHLY;INTERVAL=3' },
  { label: 'Halvårlig (MONTHLY;INTERVAL=6)', rrule: 'FREQ=MONTHLY;INTERVAL=6' },
  { label: 'Årlig i oktober (YEARLY;BYMONTH=10)', rrule: 'FREQ=YEARLY;BYMONTH=10' },
];

type RecurrenceSelection = 'NONE' | RecurrenceMode;

function computeBasePoints(minutes: number, difficulty: number): number {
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

const KcsListSection: React.FC<KcsListSectionProps> = ({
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

export const TaskDefinitionModal: React.FC<TaskDefinitionModalProps> = ({
  isOpen,
  mode,
  spaceId,
  initialTitle = '',
  initialContainerId = null,
  initialAssetId = null,
  definition = null,
  categories,
  containers,
  items,
  members,
  onClose,
  onSubmitCreate,
  onSubmitUpdate,
}) => {
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('');
  const [summary, setSummary] = useState('');
  const [estimatedMinutes, setEstimatedMinutes] = useState<string>('10');
  const [difficultyWeight, setDifficultyWeight] = useState<number>(1);
  const [customPoints, setCustomPoints] = useState<string>('');
  const [knowledgeStatus, setKnowledgeStatus] = useState<KnowledgeStatus>('DRAFT');
  const [assignmentMode, setAssignmentMode] = useState<AssignmentMode>('BOUNTY_POOL');
  const [defaultAssigneeId, setDefaultAssigneeId] = useState<string>('');
  const [createImmediate, setCreateImmediate] = useState<boolean>(true);

  // KCS lists + unsubmitted input drafts
  const [steps, setSteps] = useState<string[]>([]);
  const [draftStep, setDraftStep] = useState('');
  const [pitfalls, setPitfalls] = useState<string[]>([]);
  const [draftPitfall, setDraftPitfall] = useState('');
  const [equipmentNotes, setEquipmentNotes] = useState<string[]>([]);
  const [draftEquipment, setDraftEquipment] = useState('');

  // Recurrence rule
  const [recurrenceMode, setRecurrenceMode] = useState<RecurrenceSelection>('NONE');
  const [intervalDays, setIntervalDays] = useState<string>('7');
  const [rruleString, setRruleString] = useState<string>('FREQ=WEEKLY;BYDAY=SU');
  const [triggerCondition, setTriggerCondition] = useState<string>('');
  const [gracePeriodDays, setGracePeriodDays] = useState<string>('2');

  // Inventory links
  const [containerId, setContainerId] = useState<string>('');
  const [assetId, setAssetId] = useState<string>('');
  const [templates, setTemplates] = useState<ItemTemplate[]>([]);
  const [resourceReqs, setResourceReqs] = useState<TaskResourceRequirementInputPayload[]>([]);
  const [newResourceTarget, setNewResourceTarget] = useState<string>('');
  const [newResourceQty, setNewResourceQty] = useState<string>('1');
  const [newResourceUnit, setNewResourceUnit] = useState<string>('');
  const [newResourceConsumable, setNewResourceConsumable] = useState<boolean>(true);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const submittingRef = useRef(false);

  // Initialize form whenever opened or target changes
  useEffect(() => {
    if (!isOpen) {
      submittingRef.current = false;
      setIsSubmitting(false);
      setError(null);
      return;
    }

    if (mode === 'edit' && definition) {
      setTitle(definition.title || '');
      setCategory(definition.category || '');
      setSummary(definition.summary || '');
      setEstimatedMinutes(String(definition.estimated_minutes || 10));
      setDifficultyWeight(definition.difficulty_weight || 1);
      const formulaPts = computeBasePoints(
        definition.estimated_minutes || 10,
        definition.difficulty_weight || 1
      );
      setCustomPoints(definition.base_points !== formulaPts ? String(definition.base_points) : '');
      setKnowledgeStatus(definition.knowledge_status || 'DRAFT');
      setAssignmentMode(definition.default_assignment_mode || 'BOUNTY_POOL');
      setDefaultAssigneeId(definition.default_assignee_id || '');
      setSteps([...(definition.knowledge_content?.steps || [])]);
      setPitfalls([...(definition.knowledge_content?.pitfalls || [])]);
      setEquipmentNotes([...(definition.knowledge_content?.equipment_notes || [])]);
      setDraftStep('');
      setDraftPitfall('');
      setDraftEquipment('');

      if (definition.recurrence_rule && definition.recurrence_rule.is_active) {
        setRecurrenceMode(definition.recurrence_rule.mode);
        setIntervalDays(String(definition.recurrence_rule.interval_days || 7));
        setRruleString(definition.recurrence_rule.rrule_string || 'FREQ=WEEKLY;BYDAY=SU');
        setTriggerCondition(definition.recurrence_rule.trigger_condition || '');
        setGracePeriodDays(String(definition.recurrence_rule.grace_period_days ?? 2));
      } else {
        setRecurrenceMode('NONE');
        setIntervalDays('7');
        setRruleString('FREQ=WEEKLY;BYDAY=SU');
        setTriggerCondition('');
        setGracePeriodDays('2');
      }

      setContainerId(definition.container_id || '');
      setAssetId(definition.asset_id || '');
      setResourceReqs(
        (definition.resource_requirements || []).map((req) => ({
          resource_id: req.resource_id || null,
          template_id: req.template_id || null,
          ingredient_key: req.ingredient_key || null,
          unit: req.unit || null,
          quantity_needed: Number(req.quantity_needed) || 1,
          is_consumable: req.is_consumable,
        }))
      );
    } else {
      setTitle(initialTitle);
      setCategory('');
      setSummary('');
      setEstimatedMinutes('10');
      setDifficultyWeight(1);
      setCustomPoints('');
      setKnowledgeStatus('DRAFT');
      setAssignmentMode('BOUNTY_POOL');
      setDefaultAssigneeId('');
      setCreateImmediate(true);
      setSteps([]);
      setPitfalls([]);
      setEquipmentNotes([]);
      setDraftStep('');
      setDraftPitfall('');
      setDraftEquipment('');
      setRecurrenceMode('NONE');
      setIntervalDays('7');
      setRruleString('FREQ=WEEKLY;BYDAY=SU');
      setTriggerCondition('');
      setGracePeriodDays('2');
      setContainerId(initialContainerId || '');
      setAssetId(initialAssetId || '');
      setResourceReqs([]);
    }

    setNewResourceTarget('');
    setNewResourceQty('1');
    setNewResourceUnit('');
    setNewResourceConsumable(true);
    setError(null);
    submittingRef.current = false;

    if (spaceId) {
      fetchItemTemplates(spaceId)
        .then((list) => setTemplates(list))
        .catch(() => {});
    }

    const frame = requestAnimationFrame(() => {
      titleInputRef.current?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [isOpen, mode, definition, initialTitle, initialContainerId, initialAssetId]);

  // UX-3: Escape closes modal
  useModalEscape(isOpen, onClose, isSubmitting);

  const categorySuggestions = useMemo(() => {
    const combined = new Set([...DEFAULT_CATEGORIES, ...categories]);
    return Array.from(combined).sort();
  }, [categories]);

  const containerOptions = useMemo(() => {
    return containers
      .map((c) => ({
        id: c.id,
        label: buildContainerBreadcrumb(c.id, containers),
      }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [containers]);

  const itemNameById = useMemo(() => {
    return new Map(items.map((item) => [item.id, item]));
  }, [items]);

  const templateById = useMemo(() => {
    return new Map(templates.map((tpl) => [tpl.id, tpl]));
  }, [templates]);

  if (!isOpen) return null;
  if (mode === 'edit' && !definition) return null;

  const parsedMins = Math.max(1, parseInt(estimatedMinutes || '10', 10) || 10);
  const autoCalculatedPoints = computeBasePoints(parsedMins, difficultyWeight);
  const effectivePointsPreview =
    customPoints.trim() !== '' && !Number.isNaN(Number(customPoints))
      ? Math.max(0, parseInt(customPoints, 10))
      : autoCalculatedPoints;

  const handleAddResourceRequirement = () => {
    if (!newResourceTarget) return;
    const qty = Number(newResourceQty);
    if (!Number.isFinite(qty) || qty < 0) {
      setError('Mengde forbruksmateriell må være 0 eller høyere.');
      return;
    }
    const isTpl = newResourceTarget.startsWith('tpl:');
    const targetId = newResourceTarget.replace(/^(tpl:|item:)/, '');
    const tpl = isTpl ? templateById.get(targetId) : undefined;
    const itemMatch = !isTpl ? itemNameById.get(targetId) : undefined;
    const unitVal = newResourceUnit.trim() || tpl?.default_unit || itemMatch?.unit || null;

    const entry: TaskResourceRequirementInputPayload = isTpl
      ? {
          template_id: targetId,
          unit: unitVal,
          quantity_needed: qty,
          is_consumable: newResourceConsumable,
        }
      : {
          resource_id: targetId,
          unit: unitVal,
          quantity_needed: qty,
          is_consumable: newResourceConsumable,
        };

    setResourceReqs((prev) => {
      const existingIdx = prev.findIndex((r) =>
        isTpl ? r.template_id === targetId : r.resource_id === targetId
      );
      if (existingIdx >= 0) {
        const next = [...prev];
        next[existingIdx] = entry;
        return next;
      }
      return [...prev, entry];
    });
    setNewResourceTarget('');
    setNewResourceQty('1');
    setNewResourceUnit('');
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submittingRef.current) return;

    const cleanedTitle = title.trim();
    if (!cleanedTitle) {
      setError('Oppgavetittel er påkrevd.');
      titleInputRef.current?.focus();
      return;
    }

    const minsNum = parseInt(estimatedMinutes, 10);
    if (Number.isNaN(minsNum) || minsNum < 1) {
      setError('Estimert tid må være minst 1 minutt.');
      return;
    }

    let basePointsVal: number | null = null;
    if (customPoints.trim() !== '') {
      const parsedPts = parseInt(customPoints, 10);
      if (Number.isNaN(parsedPts) || parsedPts < 0) {
        setError('Basispoeng kan ikke være negativt.');
        return;
      }
      basePointsVal = parsedPts;
    }

    // Flush any pending typed text in list drafts automatically on save
    const finalSteps = [...steps, ...(draftStep.trim() ? [draftStep.trim()] : [])]
      .map((s) => s.trim())
      .filter(Boolean);
    const finalPitfalls = [...pitfalls, ...(draftPitfall.trim() ? [draftPitfall.trim()] : [])]
      .map((s) => s.trim())
      .filter(Boolean);
    const finalEquipment = [...equipmentNotes, ...(draftEquipment.trim() ? [draftEquipment.trim()] : [])]
      .map((s) => s.trim())
      .filter(Boolean);

    let recurrencePayload: TaskDefinitionCreatePayload['recurrence_rule'] = null;
    if (recurrenceMode === 'FLOATING') {
      const days = parseInt(intervalDays, 10);
      if (Number.isNaN(days) || days < 1) {
        setError('Antall dager for FLOATING-gjentakelse må være minst 1.');
        return;
      }
      recurrencePayload = {
        mode: 'FLOATING',
        interval_days: days,
        grace_period_days: Math.max(0, parseInt(gracePeriodDays || '2', 10) || 0),
        is_active: true,
      };
    } else if (recurrenceMode === 'FIXED') {
      if (!rruleString.trim()) {
        setError('RRULE-streng er påkrevd når modus er FIXED.');
        return;
      }
      recurrencePayload = {
        mode: 'FIXED',
        rrule_string: rruleString.trim(),
        grace_period_days: Math.max(0, parseInt(gracePeriodDays || '2', 10) || 0),
        is_active: true,
      };
    } else if (recurrenceMode === 'TRIGGER') {
      recurrencePayload = {
        mode: 'TRIGGER',
        trigger_condition: triggerCondition.trim() || 'Ved behov',
        grace_period_days: Math.max(0, parseInt(gracePeriodDays || '2', 10) || 0),
        is_active: true,
      };
    }

    const commonPayload = {
      title: cleanedTitle,
      summary: summary.trim() || null,
      category: category.trim() || null,
      estimated_minutes: minsNum,
      difficulty_weight: difficultyWeight,
      base_points: basePointsVal,
      knowledge_status: knowledgeStatus,
      knowledge_content: {
        steps: finalSteps,
        pitfalls: finalPitfalls,
        equipment_notes: finalEquipment,
      },
      default_assignment_mode: assignmentMode,
      default_assignee_id: assignmentMode === 'DIRECT' && defaultAssigneeId ? defaultAssigneeId : null,
      container_id: containerId || null,
      asset_id: assetId || null,
      recurrence_rule: recurrencePayload,
      resource_requirements: resourceReqs,
    };

    submittingRef.current = true;
    setIsSubmitting(true);
    setError(null);

    try {
      if (mode === 'edit' && definition) {
        await onSubmitUpdate(definition.id, commonPayload);
      } else {
        await onSubmitCreate({
          ...commonPayload,
          create_immediate_instance: createImmediate,
        });
      }
      onClose();
    } catch (err: any) {
      setError(err.message || 'Kunne ikke lagre oppgavemal.');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="task-def-modal-title"
      data-testid="task-definition-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 dark:bg-slate-950/75 backdrop-blur-xs p-3 sm:p-4 overflow-y-auto"
    >
      <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[92vh] flex flex-col overflow-hidden border border-slate-200 dark:border-slate-800 animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900 shrink-0">
          <div className="flex items-center gap-2">
            {mode === 'edit' ? (
              <Edit3 className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            ) : (
              <Plus className="w-5 h-5 text-blue-600 dark:text-blue-400" />
            )}
            <div>
              <h3 id="task-def-modal-title" className="font-bold text-slate-800 dark:text-slate-100 text-sm sm:text-base">
                {mode === 'edit' ? 'Rediger oppgavemal & KCS-detaljer' : 'Ny oppgave med detaljer'}
              </h3>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Legg til sjekkliste, fallgruver, gjentakelse og utstyr/forbruk fra lager
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Lukk dialog"
            className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-5 space-y-5 overflow-y-auto flex-1">
          {error && (
            <div
              role="alert"
              className="p-3 text-xs bg-red-50 dark:bg-red-950/60 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-800 rounded-lg flex items-center gap-2"
            >
              <AlertCircle className="w-4 h-4 shrink-0 text-red-600 dark:text-red-400" />
              <span>{error}</span>
            </div>
          )}

          {/* Core Identity & Timing */}
          <div className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="sm:col-span-2">
                <label
                  htmlFor="task-def-title"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Oppgavetittel *
                </label>
                <input
                  id="task-def-title"
                  ref={titleInputRef}
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="F.eks. Rense støvfilter på varmepumpe"
                  className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
              </div>

              <div>
                <label
                  htmlFor="task-def-category"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Kategori
                </label>
                <input
                  id="task-def-category"
                  type="text"
                  list="prp-task-category-list"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  placeholder="Klesvask, Kjøkken..."
                  className="w-full px-3 py-2 text-sm bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                />
                <datalist id="prp-task-category-list">
                  {categorySuggestions.map((cat) => (
                    <option key={cat} value={cat} />
                  ))}
                </datalist>
              </div>
            </div>

            <div>
              <label
                htmlFor="task-def-summary"
                className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
              >
                Kort beskrivelse / mål (valgfri)
              </label>
              <textarea
                id="task-def-summary"
                rows={2}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Hvorfor og når oppgaven gjøres, eller hva som skal oppnås..."
                className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 placeholder-slate-400 border border-slate-300 dark:border-slate-700 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label
                  htmlFor="task-def-minutes"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Estimert tid (min)
                </label>
                <input
                  id="task-def-minutes"
                  type="number"
                  min={1}
                  required
                  value={estimatedMinutes}
                  onChange={(e) => setEstimatedMinutes(e.target.value)}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                />
              </div>

              <div>
                <label
                  htmlFor="task-def-difficulty"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Tyngde (1–5)
                </label>
                <select
                  id="task-def-difficulty"
                  value={difficultyWeight}
                  onChange={(e) => setDifficultyWeight(Number(e.target.value))}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value={1}>1 — Lett</option>
                  <option value={2}>2 — Enkel</option>
                  <option value={3}>3 — Middels</option>
                  <option value={4}>4 — Tung</option>
                  <option value={5}>5 — Svært krevende</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="task-def-points"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Poeng (Auto: {autoCalculatedPoints}p)
                </label>
                <input
                  id="task-def-points"
                  type="number"
                  min={0}
                  value={customPoints}
                  onChange={(e) => setCustomPoints(e.target.value)}
                  placeholder={`${effectivePointsPreview}`}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                />
              </div>

              <div>
                <label
                  htmlFor="task-def-kcs-status"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  KCS-status
                </label>
                <select
                  id="task-def-kcs-status"
                  value={knowledgeStatus}
                  onChange={(e) => setKnowledgeStatus(e.target.value as KnowledgeStatus)}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value="DRAFT">DRAFT (Kladd)</option>
                  <option value="VERIFIED">VERIFIED (Verifisert)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="task-def-assign-mode"
                  className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                >
                  Standard tildeling
                </label>
                <select
                  id="task-def-assign-mode"
                  value={assignmentMode}
                  onChange={(e) => setAssignmentMode(e.target.value as AssignmentMode)}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value="BOUNTY_POOL">BOUNTY_POOL (Åpen tavle)</option>
                  <option value="ROUND_ROBIN">ROUND_ROBIN (Roterer i husstanden)</option>
                  <option value="DIRECT">DIRECT (Fast ansvarlig)</option>
                </select>
              </div>

              {assignmentMode === 'DIRECT' && (
                <div>
                  <label
                    htmlFor="task-def-assignee"
                    className="block text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase tracking-wider mb-1"
                  >
                    Ansvarlig husstandsmedlem
                  </label>
                  <select
                    id="task-def-assignee"
                    value={defaultAssigneeId}
                    onChange={(e) => setDefaultAssigneeId(e.target.value)}
                    className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                  >
                    <option value="">Velg medlem...</option>
                    {members.map((m) => (
                      <option key={m.member_id} value={m.member_id}>
                        {m.email}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {mode === 'create' && (
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300 pt-1">
                <input
                  type="checkbox"
                  checked={createImmediate}
                  onChange={(e) => setCreateImmediate(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                Legg også til aktiv oppgave under «Klar nå» med én gang
              </label>
            )}
          </div>

          {/* KCS Knowledge Lists */}
          <div className="space-y-3 border-t border-slate-200 dark:border-slate-800 pt-4">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200">
              <BookOpen className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              Kunnskapsbase (KCS) — Sjekkliste, fallgruver & utstyr
            </div>

            <KcsListSection
              title="Sjekkliste-steg"
              icon={<CheckSquare className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />}
              items={steps}
              draftValue={draftStep}
              placeholder="Legg til nytt steg og trykk Enter eller Legg til..."
              reorderable={true}
              onChangeItems={setSteps}
              onChangeDraft={setDraftStep}
            />

            <KcsListSection
              title="Fallgruver & advarsler"
              icon={<AlertTriangle className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />}
              items={pitfalls}
              draftValue={draftPitfall}
              placeholder="F.eks. Ikke bruk tøymykner på treningsklær..."
              accentBorderClass="border-amber-200 dark:border-amber-900/70 bg-amber-50/40 dark:bg-amber-950/20"
              onChangeItems={setPitfalls}
              onChangeDraft={setDraftPitfall}
            />

            <KcsListSection
              title="Utstyr & hjelpemidler (notater)"
              icon={<Wrench className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />}
              items={equipmentNotes}
              draftValue={draftEquipment}
              placeholder="F.eks. Mikrofiberklut, slukkrok, tørkeballer..."
              onChangeItems={setEquipmentNotes}
              onChangeDraft={setDraftEquipment}
            />
          </div>

          {/* Recurrence Engine Settings */}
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
                  onChange={(e) => setRecurrenceMode(e.target.value as RecurrenceSelection)}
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
                    onChange={(e) => setIntervalDays(e.target.value)}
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
                    onChange={(e) => setTriggerCondition(e.target.value)}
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
                    onChange={(e) => setGracePeriodDays(e.target.value)}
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
                      if (e.target.value) setRruleString(e.target.value);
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
                    onChange={(e) => setRruleString(e.target.value)}
                    placeholder="FREQ=WEEKLY;BYDAY=SU"
                    className="w-full px-2.5 py-1.5 text-xs font-mono bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-lg"
                  />
                </div>
              </div>
            )}
          </div>

          {/* Inventory Integration (Containers, Assets & Consumables) */}
          <div className="space-y-3 border-t border-slate-200 dark:border-slate-800 pt-4">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200">
              <Package className="w-4 h-4 text-sky-600 dark:text-sky-400" />
              Kobling til Lager & Eiendeler
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="task-def-container"
                  className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
                >
                  Rom / Plassering (Container)
                </label>
                <select
                  id="task-def-container"
                  value={containerId}
                  onChange={(e) => setContainerId(e.target.value)}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value="">Ingen valgt plassering</option>
                  {containerOptions.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="task-def-asset"
                  className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1"
                >
                  Knyttet utstyr / gjenstand (Asset)
                </label>
                <select
                  id="task-def-asset"
                  value={assetId}
                  onChange={(e) => setAssetId(e.target.value)}
                  className="w-full px-3 py-2 text-xs bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 rounded-lg"
                >
                  <option value="">Ingen spesifikk eiendel</option>
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>
                      {it.name} ({it.container_name})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Consumables / Resource Requirements */}
            <div className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-800/40 space-y-2">
              <div className="text-xs font-bold text-slate-700 dark:text-slate-200">
                Tilknyttede ressurser / forbruksmateriell ({resourceReqs.length})
              </div>

              {resourceReqs.length > 0 && (
                <div className="space-y-1.5">
                  {resourceReqs.map((req, idx) => {
                    const matched = req.resource_id ? itemNameById.get(req.resource_id) : undefined;
                    const matchedTpl = req.template_id ? templateById.get(req.template_id) : undefined;
                    const label =
                      matched?.name ||
                      matchedTpl?.name ||
                      req.ingredient_key ||
                      req.resource_id ||
                      req.template_id ||
                      'Ressurs';
                    const unitLabel = req.unit || matched?.unit || matchedTpl?.default_unit || 'stk';
                    const reqKey = req.resource_id || req.template_id || req.ingredient_key || String(idx);
                    return (
                      <div
                        key={reqKey}
                        className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs"
                      >
                        <div className="min-w-0 truncate">
                          <span className="font-semibold text-slate-800 dark:text-slate-100">
                            {label}
                          </span>{' '}
                          {req.template_id && (
                            <span className="text-[10px] font-semibold px-1 py-0.5 rounded bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 mr-1">
                              FEFO/Mal
                            </span>
                          )}
                          <span className="text-slate-500">
                            • {req.quantity_needed} {unitLabel}
                          </span>{' '}
                          <span
                            className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${
                              req.is_consumable
                                ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                                : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                            }`}
                          >
                            {req.is_consumable ? 'Auto-trekk forbruk' : 'Gjenbruk / Verktøy'}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setResourceReqs((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="p-1 text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/50 rounded"
                          title="Fjern ressurskobling"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={newResourceTarget}
                  onChange={(e) => {
                    const val = e.target.value;
                    setNewResourceTarget(val);
                    if (val.startsWith('tpl:')) {
                      const t = templateById.get(val.slice(4));
                      if (t) setNewResourceUnit(t.default_unit || '');
                    } else if (val.startsWith('item:')) {
                      const it = itemNameById.get(val.slice(5));
                      if (it) setNewResourceUnit(it.unit || '');
                    }
                  }}
                  className="flex-1 min-w-[160px] px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100"
                >
                  <option value="">Velg vare eller mal (FEFO)...</option>
                  {templates.length > 0 && (
                    <optgroup label="Gjenbrukbare maler (FEFO på tvers av lotter)">
                      {templates.map((tpl) => (
                        <option key={`tpl-${tpl.id}`} value={`tpl:${tpl.id}`}>
                          [Mal] {tpl.name} ({tpl.default_unit})
                        </option>
                      ))}
                    </optgroup>
                  )}
                  <optgroup label="Spesifikke varer fra lager">
                    {items.map((it) => (
                      <option key={it.id} value={`item:${it.id}`}>
                        {it.name} ({it.quantity} {it.unit} i {it.container_name})
                      </option>
                    ))}
                  </optgroup>
                </select>
                <input
                  type="number"
                  step="any"
                  min={0}
                  value={newResourceQty}
                  onChange={(e) => setNewResourceQty(e.target.value)}
                  placeholder="Antall"
                  className="w-20 px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                />
                <input
                  type="text"
                  value={newResourceUnit}
                  onChange={(e) => setNewResourceUnit(e.target.value)}
                  placeholder="Enhet"
                  className="w-16 px-2 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
                />
                <label className="inline-flex items-center gap-1 text-[11px] text-slate-600 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={newResourceConsumable}
                    onChange={(e) => setNewResourceConsumable(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600"
                  />
                  Forbruk
                </label>
                <button
                  type="button"
                  disabled={!newResourceTarget}
                  onClick={handleAddResourceRequirement}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-40 text-slate-700 dark:text-slate-200"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Koble
                </button>
              </div>
            </div>
          </div>

          {/* Footer Actions */}
          <div className="pt-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-end gap-2 shrink-0">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
            >
              Avbryt
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              data-testid="task-definition-submit-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white shadow-xs transition-colors"
            >
              <Save className="w-3.5 h-3.5" />
              {isSubmitting
                ? 'Lagrer...'
                : mode === 'edit'
                ? 'Lagre endringer'
                : 'Opprett oppgave'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
