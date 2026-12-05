import {
  Activity,
  ArrowRightLeft,
  Award,
  Camera,
  CheckCircle2,
  Clock,
  Edit3,
  GitBranch,
  Home,
  Layers,
  ListChecks,
  Package,
  PackageCheck,
  PlusCircle,
  ShieldCheck,
  ShoppingCart,
  SkipForward,
  Sparkles,
  UserCheck,
} from 'lucide-react';

export function parseUtcDate(iso: string): Date {
  const trimmed = (iso || '').trim();
  // Database stores UTC timestamps; if an ISO string lacks 'Z' or a +/-HH:MM offset, treat it as UTC
  const hasTimezone = /Z$|[+-]\d{2}:?\d{2}$/i.test(trimmed);
  return new Date(hasTimezone ? trimmed : `${trimmed}Z`);
}

export function formatEventTimestamp(iso: string): string {
  try {
    const date = parseUtcDate(iso);
    const now = new Date();
    const diffSec = Math.max(0, Math.floor((now.getTime() - date.getTime()) / 1000));
    if (diffSec < 60) return 'Just now';
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return date.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export function getEventVisuals(eventType: string) {
  switch (eventType) {
    case 'CONTAINER_CREATED':
      return {
        icon: <PlusCircle className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Container Created',
      };
    case 'CONTAINER_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Container Updated',
      };
    case 'CONTAINER_MOVED':
      return {
        icon: <ArrowRightLeft className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Container Moved',
      };
    case 'ITEM_CREATED':
      return {
        icon: <Package className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Item Added',
      };
    case 'ITEM_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Item Edited',
      };
    case 'ITEM_MOVED':
      return {
        icon: <ArrowRightLeft className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        badgeBg:
          'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Item Moved',
      };
    case 'HA_IMPORT_COMPLETED':
      return {
        icon: <Home className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label: 'HA Import',
      };
    case 'SPACE_OWNERSHIP_INITIALIZED':
    case 'SPACE_OWNERSHIP_TRANSFERRED':
      return {
        icon: <ShieldCheck className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: 'Space Access',
      };
    case 'TASK_DEFINITION_CREATED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Task Template Created',
      };
    case 'TASK_DEFINITION_UPDATED':
      return {
        icon: <Edit3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Task Template Updated',
      };
    case 'TASK_FOLLOWUP_RULE_CREATED':
      return {
        icon: <GitBranch className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Follow-up Chain Linked',
      };
    case 'TASK_INSTANCE_CREATED':
    case 'TASK_INSTANCE_PROMOTED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: 'Task Ready',
      };
    case 'TASK_INSTANCE_CLAIMED':
      return {
        icon: <UserCheck className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label: 'Task Claimed',
      };
    case 'TASK_INSTANCE_COMPLETED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Task Completed',
      };
    case 'TASK_INSTANCE_SNOOZED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Task Snoozed',
      };
    case 'TASK_INSTANCE_SKIPPED':
      return {
        icon: <SkipForward className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: 'Task Skipped',
      };
    case 'REWARD_REDEEMED':
      return {
        icon: <Award className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        badgeBg:
          'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Reward Redeemed',
      };
    case 'TASK_CATALOG_SEEDED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Task Catalog Seeded',
      };
    case 'PROCUREMENT_SUGGESTED':
      return {
        icon: <Sparkles className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Restock Suggested',
      };
    case 'PROCUREMENT_ITEM_CREATED':
    case 'PROCUREMENT_ITEM_UPDATED':
      return {
        icon: <ShoppingCart className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />,
        badgeBg:
          'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
        label: eventType === 'PROCUREMENT_ITEM_CREATED' ? 'Shopping Item Added' : 'Shopping Item Updated',
      };
    case 'PROCUREMENT_ITEM_RECEIVED':
    case 'SHOPPING_TRIP_COMPLETED':
      return {
        icon: <PackageCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: eventType === 'SHOPPING_TRIP_COMPLETED' ? 'Shopping Trip Done' : 'Stock Received',
      };
    case 'ITEM_TEMPLATE_CREATED':
    case 'ITEM_TEMPLATE_UPDATED':
    case 'ITEM_TEMPLATE_DELETED':
    case 'ITEM_TEMPLATES_SEEDED':
      return {
        icon: <Layers className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label:
          eventType === 'ITEM_TEMPLATE_CREATED'
            ? 'Template Created'
            : eventType === 'ITEM_TEMPLATE_UPDATED'
            ? 'Template Updated'
            : eventType === 'ITEM_TEMPLATE_DELETED'
            ? 'Template Deleted'
            : 'Templates Seeded',
      };
    case 'FOOD_CONSUMED':
    case 'FOOD_OPENED':
    case 'FOOD_PRECISION_UPDATED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />,
        badgeBg:
          'bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 border-lime-200 dark:border-lime-800/70',
        label:
          eventType === 'FOOD_CONSUMED'
            ? 'Food Consumed'
            : eventType === 'FOOD_OPENED'
            ? 'Food Opened'
            : 'Food Precision',
      };
    case 'FOOD_WASTED':
      return {
        icon: <Activity className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />,
        badgeBg:
          'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800/70',
        label: 'Food Wasted',
      };
    case 'LIFECYCLE_ALERT_TASK_CREATED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Alert Task Created',
      };
    case 'RECIPE_CREATED':
    case 'RECIPE_UPDATED':
    case 'RECIPE_DELETED':
    case 'RECIPES_SEEDED':
      return {
        icon: <Layers className="w-3.5 h-3.5 text-lime-600 dark:text-lime-400" />,
        badgeBg:
          'bg-lime-50 dark:bg-lime-950/60 text-lime-700 dark:text-lime-300 border-lime-200 dark:border-lime-800/70',
        label:
          eventType === 'RECIPE_CREATED'
            ? 'Oppskrift opprettet'
            : eventType === 'RECIPE_UPDATED'
            ? 'Oppskrift oppdatert'
            : eventType === 'RECIPE_DELETED'
            ? 'Oppskrift slettet'
            : 'Oppskrifter seedet',
      };
    case 'RECIPE_COOKED':
      return {
        icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        badgeBg:
          'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Mat tilberedt',
      };
    case 'RECIPE_TASK_LINKED':
      return {
        icon: <ListChecks className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />,
        badgeBg:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-200 dark:border-indigo-800/70',
        label: 'Oppskrift koblet til oppgave',
      };
    case 'MEAL_PLAN_ENTRY_CREATED':
    case 'MEAL_PLAN_ENTRY_UPDATED':
    case 'MEAL_PLAN_ENTRY_DELETED':
      return {
        icon: <Clock className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />,
        badgeBg:
          'bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border-teal-200 dark:border-teal-800/70',
        label:
          eventType === 'MEAL_PLAN_ENTRY_CREATED'
            ? 'Måltid planlagt'
            : eventType === 'MEAL_PLAN_ENTRY_UPDATED'
            ? 'Måltid oppdatert'
            : 'Måltid fjernet',
      };
    case 'MEDIA_UPLOADED':
    case 'MEDIA_DELETED':
      return {
        icon: <Camera className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        badgeBg:
          'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: eventType === 'MEDIA_UPLOADED' ? 'Photo Uploaded' : 'Photo Deleted',
      };
    case 'DATA_QUALITY_QUEST_COMPLETED':
      return {
        icon: <Award className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        badgeBg:
          'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Data Quality Quest',
      };
    default:
      return {
        icon: <Activity className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />,
        badgeBg:
          'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: eventType.replace(/_/g, ' '),
      };
  }
}

