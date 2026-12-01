import React from 'react';
import {
  Package,
  Wrench,
  Cpu,
  Cable,
  BatteryCharging,
  Server,
  Lightbulb,
  HeartPulse,
  Archive,
  BookOpen,
  ShieldAlert,
  Camera,
  Utensils,
} from 'lucide-react';
import { Item } from '../types/domain';

export interface ItemIconDefinition {
  key: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  colorClass: string;
  bgClass: string;
}

export const ITEM_ICON_CATALOG: ItemIconDefinition[] = [
  {
    key: 'package',
    label: 'General / Package',
    icon: Package,
    colorClass: 'text-slate-600 dark:text-slate-300',
    bgClass: 'bg-slate-100 dark:bg-slate-800 border-slate-200 dark:border-slate-700',
  },
  {
    key: 'tools',
    label: 'Tools & Hardware',
    icon: Wrench,
    colorClass: 'text-amber-600 dark:text-amber-400',
    bgClass: 'bg-amber-50 dark:bg-amber-950/60 border-amber-200 dark:border-amber-800/70',
  },
  {
    key: 'electronics',
    label: 'Electronics & Sensors',
    icon: Cpu,
    colorClass: 'text-indigo-600 dark:text-indigo-400',
    bgClass: 'bg-indigo-50 dark:bg-indigo-950/60 border-indigo-200 dark:border-indigo-800/70',
  },
  {
    key: 'cable',
    label: 'Cables & Wiring',
    icon: Cable,
    colorClass: 'text-sky-600 dark:text-sky-400',
    bgClass: 'bg-sky-50 dark:bg-sky-950/60 border-sky-200 dark:border-sky-800/70',
  },
  {
    key: 'battery',
    label: 'Batteries & Power',
    icon: BatteryCharging,
    colorClass: 'text-emerald-600 dark:text-emerald-400',
    bgClass: 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-200 dark:border-emerald-800/70',
  },
  {
    key: 'server',
    label: 'Server, Compute & Network',
    icon: Server,
    colorClass: 'text-purple-600 dark:text-purple-400',
    bgClass: 'bg-purple-50 dark:bg-purple-950/60 border-purple-200 dark:border-purple-800/70',
  },
  {
    key: 'lighting',
    label: 'Lighting & Optics',
    icon: Lightbulb,
    colorClass: 'text-yellow-600 dark:text-yellow-400',
    bgClass: 'bg-yellow-50 dark:bg-yellow-950/60 border-yellow-200 dark:border-yellow-800/70',
  },
  {
    key: 'medical',
    label: 'Safety & First Aid',
    icon: HeartPulse,
    colorClass: 'text-rose-600 dark:text-rose-400',
    bgClass: 'bg-rose-50 dark:bg-rose-950/60 border-rose-200 dark:border-rose-800/70',
  },
  {
    key: 'media',
    label: 'Camera, Audio & Media',
    icon: Camera,
    colorClass: 'text-pink-600 dark:text-pink-400',
    bgClass: 'bg-pink-50 dark:bg-pink-950/60 border-pink-200 dark:border-pink-800/70',
  },
  {
    key: 'docs',
    label: 'Manuals & Binders',
    icon: BookOpen,
    colorClass: 'text-teal-600 dark:text-teal-400',
    bgClass: 'bg-teal-50 dark:bg-teal-950/60 border-teal-200 dark:border-teal-800/70',
  },
  {
    key: 'storage',
    label: 'Sub-box / Organizer',
    icon: Archive,
    colorClass: 'text-orange-600 dark:text-orange-400',
    bgClass: 'bg-orange-50 dark:bg-orange-950/60 border-orange-200 dark:border-orange-800/70',
  },
  {
    key: 'hazard',
    label: 'Chemicals & Consumables',
    icon: ShieldAlert,
    colorClass: 'text-red-600 dark:text-red-400',
    bgClass: 'bg-red-50 dark:bg-red-950/60 border-red-200 dark:border-red-800/70',
  },
  {
    key: 'food',
    label: 'Food & Kitchen',
    icon: Utensils,
    colorClass: 'text-lime-700 dark:text-lime-400',
    bgClass: 'bg-lime-50 dark:bg-lime-950/60 border-lime-200 dark:border-lime-800/70',
  },
];

const ICON_BY_KEY: Record<string, ItemIconDefinition> = Object.fromEntries(
  ITEM_ICON_CATALOG.map((def) => [def.key, def])
);

const KEYWORD_RULES: { iconKey: string; keywords: string[] }[] = [
  {
    iconKey: 'battery',
    keywords: ['battery', 'batteri', 'lader', 'charger', 'powerbank', 'psu', 'ups', '18650', 'lithium', 'sikring', 'fuse'],
  },
  {
    iconKey: 'cable',
    keywords: ['cable', 'kabel', 'ledning', 'skjøteledning', 'cord', 'wire', 'hdmi', 'ethernet', 'usb', 'patch', 'adapter'],
  },
  {
    iconKey: 'server',
    keywords: ['server', 'switch', 'router', 'nas', 'raspberry', 'nuc', 'thinkpad', 'laptop', 'pc', 'disk', 'ssd', 'hdd', 'network', 'nettverk'],
  },
  {
    iconKey: 'electronics',
    keywords: ['electronics', 'elektronikk', 'electro', 'multimeter', 'fluke', 'sensor', 'arduino', 'esp32', 'zigbee', 'zwave', 'lodde', 'solder', 'oscilloscope'],
  },
  {
    iconKey: 'tools',
    keywords: ['tool', 'tools', 'verktøy', 'drill', 'skrutrekker', 'tang', 'hammer', 'sag', 'vinkelsliper', 'wrench', 'dewalt', 'makita', 'bosch', 'milwaukee'],
  },
  {
    iconKey: 'lighting',
    keywords: ['light', 'lys', 'lykt', 'hodelykt', 'lommelykt', 'led', 'lampe', 'bulb', 'flashlight'],
  },
  {
    iconKey: 'medical',
    keywords: ['medical', 'førstehjelp', 'first-aid', 'plaster', 'hms', 'verneutstyr', 'safety'],
  },
  {
    iconKey: 'media',
    keywords: ['camera', 'kamera', 'lens', 'objektiv', 'mic', 'mikrofon', 'audio', 'headset'],
  },
  {
    iconKey: 'docs',
    keywords: ['manual', 'bok', 'book', 'datasheet', 'perm', 'dokument'],
  },
  {
    iconKey: 'food',
    keywords: ['melk', 'egg', 'ost', 'kjøtt', 'fisk', 'grønnsak', 'frukt', 'brød', 'ris', 'pasta', 'smør', 'mat', 'meieri'],
  },
];

/**
 * Resolves the best-fitting visual icon for an item (`FR-04 Phase A` / `PRP-CAP-023A`).
 * 1. Explicit `item_metadata.icon` override if valid.
 * 2. FOOD domain default icon (`food`).
 * 3. Automatic match based on item tags or name keywords.
 * 4. Default `package` icon fallback.
 */
export function resolveItemIcon(
  item: Pick<Item, 'name' | 'tags' | 'item_metadata' | 'domain'>
): ItemIconDefinition {
  const explicitKey =
    typeof item.item_metadata?.icon === 'string'
      ? item.item_metadata.icon.trim().toLowerCase()
      : '';
  if (explicitKey && ICON_BY_KEY[explicitKey]) {
    return ICON_BY_KEY[explicitKey];
  }

  if (item.domain === 'FOOD' && ICON_BY_KEY.food) {
    return ICON_BY_KEY.food;
  }

  const searchTokens = [
    ...(item.tags || []).map((t) => t.toLowerCase()),
    (item.name || '').toLowerCase(),
    typeof item.item_metadata?.category === 'string'
      ? item.item_metadata.category.toLowerCase()
      : '',
  ].join(' ');

  for (const rule of KEYWORD_RULES) {
    if (rule.keywords.some((kw) => searchTokens.includes(kw))) {
      return ICON_BY_KEY[rule.iconKey];
    }
  }

  return ICON_BY_KEY.package;
}

/**
 * Extracts a safe external documentation/manual/KCS URL (`http://` or `https://` only)
 * from an item's metadata (`FR-05 Phase A` / `PRP-CAP-024A`).
 */
export function extractSafeDocumentationUrl(
  metadata: Record<string, any> | undefined | null
): { url: string; label: string } | null {
  if (!metadata || typeof metadata !== 'object') return null;

  const candidateKeys: { key: string; defaultLabel: string }[] = [
    { key: 'doc_url', defaultLabel: 'Manual / Doc' },
    { key: 'manual_url', defaultLabel: 'Manual' },
    { key: 'kcs_url', defaultLabel: 'KCS Article' },
    { key: 'datasheet_url', defaultLabel: 'Datasheet' },
    { key: 'url', defaultLabel: 'Link' },
  ];

  for (const { key, defaultLabel } of candidateKeys) {
    const raw = metadata[key];
    if (typeof raw === 'string' && raw.trim()) {
      const trimmed = raw.trim();
      if (/^https?:\/\/[^\s]+$/i.test(trimmed)) {
        const customTitle =
          typeof metadata.doc_title === 'string' && metadata.doc_title.trim()
            ? metadata.doc_title.trim()
            : defaultLabel;
        return { url: trimmed, label: customTitle };
      }
    }
  }

  return null;
}

// ---------------------------------------------------------------------------
// Lifecycle Status Definitions (PRP-CAP-014)
// ---------------------------------------------------------------------------

export interface StatusOption {
  value: string;
  label: string;
  group: 'active' | 'inactive';
  badgeClass: string;
}

export const ITEM_STATUS_OPTIONS: StatusOption[] = [
  // Active / In-Possession Statuses
  {
    value: 'AVAILABLE',
    label: 'AVAILABLE — In stock & ready',
    group: 'active',
    badgeClass:
      'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
  },
  {
    value: 'IN_USE',
    label: 'IN_USE — Currently deployed',
    group: 'active',
    badgeClass:
      'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800/70',
  },
  {
    value: 'STORED',
    label: 'STORED — Long-term storage',
    group: 'active',
    badgeClass:
      'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
  },
  {
    value: 'RESERVED',
    label: 'RESERVED — Allocated to project',
    group: 'active',
    badgeClass:
      'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
  },
  {
    value: 'BORROWED',
    label: 'BORROWED — Lent out / borrowed',
    group: 'active',
    badgeClass:
      'bg-purple-50 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-200 dark:border-purple-800/70',
  },
  {
    value: 'MAINTENANCE',
    label: 'MAINTENANCE — Repair / calibration',
    group: 'active',
    badgeClass:
      'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800/70',
  },
  // Inactive / Depleted / Historical Statuses
  {
    value: 'CONSUMED',
    label: 'CONSUMED — Used up / depleted',
    group: 'inactive',
    badgeClass:
      'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-300 dark:border-slate-700',
  },
  {
    value: 'DAMAGED',
    label: 'DAMAGED — Broken / defective',
    group: 'inactive',
    badgeClass:
      'bg-orange-50 dark:bg-orange-950/60 text-orange-700 dark:text-orange-300 border-orange-200 dark:border-orange-800/70',
  },
  {
    value: 'LOST',
    label: 'LOST — Missing / unaccounted',
    group: 'inactive',
    badgeClass:
      'bg-red-50 dark:bg-red-950/60 text-red-700 dark:text-red-300 border-red-200 dark:border-red-800/70',
  },
  {
    value: 'DISPOSED',
    label: 'DISPOSED — Discarded / recycled',
    group: 'inactive',
    badgeClass:
      'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-slate-700 line-through',
  },
  {
    value: 'ARCHIVED',
    label: 'ARCHIVED — Historical record',
    group: 'inactive',
    badgeClass:
      'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-slate-700',
  },
];

export const INACTIVE_ITEM_STATUSES = new Set<string>([
  'CONSUMED',
  'DAMAGED',
  'LOST',
  'DISPOSED',
  'ARCHIVED',
]);

export function isInactiveItemStatus(status: string | undefined | null): boolean {
  return INACTIVE_ITEM_STATUSES.has((status || '').toUpperCase());
}

export function getStatusBadgeStyle(status: string): string {
  const upper = (status || '').toUpperCase();
  const found = ITEM_STATUS_OPTIONS.find((s) => s.value === upper);
  if (found) return found.badgeClass;
  return 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700';
}
