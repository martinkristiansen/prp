import { Armchair, Box, Briefcase, Folder, MapPin } from 'lucide-react';
import type { ContainerType } from '../../types/domain';

export function getContainerTypeBadge(type: ContainerType) {
  const upperType = (type || '').toUpperCase();
  switch (upperType) {
    case 'LOCATION':
      return {
        icon: <MapPin className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />,
        bg: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
        label: 'Location',
      };
    case 'FURNITURE':
      return {
        icon: <Armchair className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />,
        bg: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
        label: 'Furniture',
      };
    case 'CONTAINER':
    case 'BOX':
      return {
        icon: <Box className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />,
        bg: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
        label: 'Container',
      };
    case 'BAG':
      return {
        icon: <Briefcase className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />,
        bg: 'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
        label: 'Bag',
      };
    default:
      return {
        icon: <Folder className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400" />,
        bg: 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700',
        label: type,
      };
  }
}

const SUMMARY_METADATA_KEYS = ['brand', 'model', 'serial_number', 'dimensions', 'weight'] as const;

export function getSummaryMetadataValues(meta?: Record<string, any> | null): string[] {
  if (!meta || typeof meta !== 'object') return [];
  const out: string[] = [];
  for (const key of SUMMARY_METADATA_KEYS) {
    const val = meta[key];
    if (val !== undefined && val !== null && String(val).trim()) {
      out.push(String(val).trim());
    }
    if (out.length >= 3) break;
  }
  return out;
}
