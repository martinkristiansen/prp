import type { Locale } from '../../i18n/types';
import type { ActivityEvent, Item } from '../../types/domain';

export type ContainerNameResolver = (
  id: string | null | undefined,
  fallbackName?: string
) => string;

export function renderEventSummary(
  ev: ActivityEvent,
  resolveContainerName: ContainerNameResolver,
  selectedItem: Item | null,
  locale: Locale
) {
  const p = ev.payload || {};
  switch (ev.event_type) {
    case 'CONTAINER_CREATED': {
      const name = p.name || resolveContainerName(p.container_id);
      const parentName = p.parent_id
        ? resolveContainerName(p.parent_id, p.parent_name)
        : 'Top-Level Root';
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Created container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>{' '}
          in <span className="font-medium text-slate-600 dark:text-slate-300">{parentName}</span>
        </p>
      );
    }
    case 'CONTAINER_UPDATED': {
      const updates = p.updates || {};
      const name = updates.name || p.container_name || resolveContainerName(p.container_id);
      const changedKeys = Object.keys(updates);
      return (
        <div className="space-y-1">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Updated container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>
          </p>
          {changedKeys.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {Object.entries(updates).map(([k, v]) => (
                <span
                  key={k}
                  className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                >
                  {k}: {String(v ?? 'none')}
                </span>
              ))}
            </div>
          )}
        </div>
      );
    }
    case 'CONTAINER_MOVED': {
      const name =
        p.updates?.name || p.container_name || resolveContainerName(p.container_id);
      const fromName = p.old_parent_id
        ? resolveContainerName(p.old_parent_id, p.old_parent_name)
        : 'Root';
      const toName = p.new_parent_id
        ? resolveContainerName(p.new_parent_id, p.new_parent_name)
        : 'Root';
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Moved container <span className="font-semibold text-slate-900 dark:text-white">{name}</span>{' '}
          from <span className="font-medium">{fromName}</span> to{' '}
          <span className="font-medium text-blue-600 dark:text-blue-400">{toName}</span>
        </p>
      );
    }
    case 'ITEM_CREATED': {
      const itemName = p.name || `Item (${String(p.item_id || '').slice(0, 8)})`;
      const cName = resolveContainerName(p.container_id, p.container_name);
      return (
        <div className="space-y-0.5">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Added item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>{' '}
            ({p.quantity ?? 1} {p.unit || 'pcs'}) in{' '}
            <span className="font-medium text-slate-800 dark:text-slate-200">{cName}</span>
          </p>
        </div>
      );
    }
    case 'ITEM_UPDATED': {
      const updates = p.updates || {};
      const itemName =
        updates.name ||
        p.name ||
        (selectedItem && selectedItem.id === p.item_id ? selectedItem.name : null) ||
        `Item (${String(p.item_id || '').slice(0, 8)})`;
      return (
        <div className="space-y-1">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Edited item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>
            {p.container_name && (
              <>
                {' '}
                in <span className="font-medium">{p.container_name}</span>
              </>
            )}
          </p>
          {Object.keys(updates).length > 0 && (
            <div className="flex flex-wrap gap-1">
              {Object.entries(updates).map(([k, v]) => (
                <span
                  key={k}
                  className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                >
                  {k}: {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                </span>
              ))}
            </div>
          )}
        </div>
      );
    }
    case 'ITEM_MOVED': {
      const itemName =
        p.updates?.name ||
        p.name ||
        (selectedItem && selectedItem.id === p.item_id ? selectedItem.name : null) ||
        `Item (${String(p.item_id || '').slice(0, 8)})`;
      const fromName = resolveContainerName(p.old_container_id, p.old_container_name);
      const toName = resolveContainerName(p.new_container_id, p.new_container_name);
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Moved item <span className="font-semibold text-slate-900 dark:text-white">{itemName}</span>{' '}
          from <span className="font-medium">{fromName}</span> to{' '}
          <span className="font-medium text-blue-600 dark:text-blue-400">{toName}</span>
        </p>
      );
    }
    case 'TASK_DEFINITION_CREATED': {
      const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
      const cName = p.container_id ? resolveContainerName(p.container_id, p.container_name) : null;
      return (
        <div className="space-y-0.5">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Created task template{' '}
            <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
            {p.category && (
              <span className="text-slate-500 dark:text-slate-400"> ({p.category})</span>
            )}
          </p>
          {(p.asset_name || cName) && (
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              Linked to {p.asset_name || cName}
            </p>
          )}
        </div>
      );
    }
    case 'TASK_DEFINITION_UPDATED': {
      const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
      const updatedFields: string[] = Array.isArray(p.updated_fields) ? p.updated_fields : [];
      return (
        <div className="space-y-1">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Updated task <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          </p>
          {updatedFields.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {updatedFields.map((field) => (
                <span
                  key={field}
                  className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700"
                >
                  {field}
                </span>
              ))}
            </div>
          )}
        </div>
      );
    }
    case 'TASK_FOLLOWUP_RULE_CREATED': {
      const src = p.source_title || `Task (${String(p.source_task_def_id || '').slice(0, 8)})`;
      const tgt = p.target_title || `Task (${String(p.target_task_def_id || '').slice(0, 8)})`;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Chained <span className="font-semibold text-slate-900 dark:text-white">{src}</span> &rarr;{' '}
          <span className="font-semibold text-indigo-700 dark:text-indigo-300">{tgt}</span>
          {typeof p.delay_minutes === 'number' && p.delay_minutes > 0 && ` (+${p.delay_minutes}m)`}
        </p>
      );
    }
    case 'TASK_INSTANCE_CREATED':
    case 'TASK_INSTANCE_PROMOTED': {
      const title = p.title || `Task (${String(p.task_def_id || '').slice(0, 8)})`;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Task ready: <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          {p.asset_name && (
            <span className="text-slate-500 dark:text-slate-400"> ({p.asset_name})</span>
          )}
        </p>
      );
    }
    case 'TASK_INSTANCE_CLAIMED': {
      const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Claimed task <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
        </p>
      );
    }
    case 'TASK_INSTANCE_COMPLETED': {
      const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
      const pts = p.points_earned ?? 0;
      return (
        <div className="space-y-1">
          <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
            Completed <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          </p>
          <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
            <span className="font-semibold px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/70">
              +{pts} p{p.bonus_applied ? ' (+20% bonus)' : ''}
            </span>
            {p.actual_minutes != null && (
              <span className="font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                {p.actual_minutes}m
              </span>
            )}
            {p.asset_name && (
              <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                {p.asset_name}
              </span>
            )}
          </div>
        </div>
      );
    }
    case 'TASK_INSTANCE_SNOOZED': {
      const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Snoozed <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
        </p>
      );
    }
    case 'TASK_INSTANCE_SKIPPED': {
      const title = p.title || `Task (${String(p.instance_id || '').slice(0, 8)})`;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Skipped <span className="font-semibold text-slate-900 dark:text-white">{title}</span>
          {p.reason && <span className="text-slate-500 dark:text-slate-400"> — {p.reason}</span>}
        </p>
      );
    }
    case 'REWARD_REDEEMED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Redeemed <span className="font-semibold text-purple-700 dark:text-purple-300">-{p.points_redeemed ?? 0} p</span>
          {p.reason && <> for <span className="font-medium text-slate-900 dark:text-white">{p.reason}</span></>}
        </p>
      );
    }
    case 'TASK_CATALOG_SEEDED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Seeded <span className="font-semibold text-slate-900 dark:text-white">{p.created_definitions ?? 0}</span> task templates
          {p.created_initial_instances ? ` (${p.created_initial_instances} active)` : ''}
        </p>
      );
    }
    case 'PROCUREMENT_SUGGESTED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Restock suggested for <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>
          {p.item_quantity !== undefined && (
            <span className="text-slate-500 dark:text-slate-400"> (qty {p.item_quantity})</span>
          )}
        </p>
      );
    }
    case 'PROCUREMENT_ITEM_CREATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Added <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>{' '}
          ({p.quantity ?? 1} {p.unit || 'pcs'}) to shopping list
        </p>
      );
    }
    case 'PROCUREMENT_ITEM_UPDATED': {
      const statusVal = p.updates?.status;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Updated shopping item <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>
          {statusVal ? ` → ${statusVal}` : ''}
        </p>
      );
    }
    case 'PROCUREMENT_ITEM_RECEIVED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Received <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'item'}</span>{' '}
          ({p.quantity ?? 1} {p.unit || 'pcs'}) into inventory
        </p>
      );
    }
    case 'SHOPPING_TRIP_COMPLETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Completed shopping trip
          {p.store_name ? <> at <span className="font-semibold text-slate-900 dark:text-white">{p.store_name}</span></> : ''}:{' '}
          <span className="font-semibold text-emerald-700 dark:text-emerald-300">
            {p.purchased_count ?? 0} bought
          </span>
          {p.received_count ? ` (${p.received_count} received)` : ''}
          {p.total_actual_price ? ` · ${p.total_actual_price} ${p.currency || 'NOK'}` : ''}
        </p>
      );
    }
    case 'ITEM_TEMPLATE_CREATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Created item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
          {p.domain ? ` (${p.domain})` : ''}
        </p>
      );
    }
    case 'ITEM_TEMPLATE_UPDATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Updated item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
        </p>
      );
    }
    case 'ITEM_TEMPLATE_DELETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Deleted item template <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'template'}</span>
        </p>
      );
    }
    case 'ITEM_TEMPLATES_SEEDED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Seeded <span className="font-semibold text-slate-900 dark:text-white">{p.created_count ?? 0}</span> starter item templates
        </p>
      );
    }
    case 'FOOD_CONSUMED': {
      const lotCnt = Array.isArray(p.lots) ? p.lots.length : 1;
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Consumed food <span className="font-semibold text-slate-900 dark:text-white">{p.name || p.ingredient_key || 'item'}</span>{' '}
          ({lotCnt} lot{lotCnt === 1 ? '' : 's'} updated)
        </p>
      );
    }
    case 'FOOD_WASTED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Wasted <span className="font-semibold text-rose-700 dark:text-rose-300">{p.wasted_quantity ?? ''} {p.unit || ''}</span>{' '}
          of <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span>{' '}
          ({p.reason || 'EXPIRED'})
        </p>
      );
    }
    case 'FOOD_OPENED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Marked <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span> as{' '}
          {p.opened ? 'opened' : 'unopened'}
        </p>
      );
    }
    case 'FOOD_PRECISION_UPDATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Updated precision for <span className="font-semibold text-slate-900 dark:text-white">{p.name || 'food'}</span>{' '}
          to <span className="font-mono">{p.precision_level}</span>
        </p>
      );
    }
    case 'LIFECYCLE_ALERT_TASK_CREATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Created maintenance task for{' '}
          <span className="font-semibold text-slate-900 dark:text-white">{p.item_name || 'item'}</span>{' '}
          ({p.alert_type || 'ALERT'})
        </p>
      );
    }
    case 'RECIPE_CREATED':
    case 'RECIPE_UPDATED':
    case 'RECIPE_DELETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {ev.event_type === 'RECIPE_CREATED'
            ? 'Opprettet oppskrift'
            : ev.event_type === 'RECIPE_UPDATED'
            ? 'Oppdaterte oppskrift'
            : 'Slettet oppskrift'}{' '}
          <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'oppskrift'}</span>
        </p>
      );
    }
    case 'RECIPES_SEEDED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          La inn <span className="font-semibold text-slate-900 dark:text-white">{p.created_count ?? 0}</span>{' '}
          norske startoppskrifter
        </p>
      );
    }
    case 'RECIPE_COOKED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Laget <span className="font-semibold text-slate-900 dark:text-white">{p.title || 'oppskrift'}</span>{' '}
          ({p.servings ?? 4} porsj · {p.lots_affected ?? 0} lotter trukket)
        </p>
      );
    }
    case 'RECIPE_TASK_LINKED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Opprettet/koblet matoppgave i Oppgaver &amp; KCS
        </p>
      );
    }
    case 'MEAL_PLAN_ENTRY_CREATED':
    case 'MEAL_PLAN_ENTRY_UPDATED':
    case 'MEAL_PLAN_ENTRY_DELETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          Måltidsplan ({p.planned_date || ''}):{' '}
          <span className="font-semibold text-slate-900 dark:text-white">
            {p.custom_title || p.status || 'Oppdatert'}
          </span>
        </p>
      );
    }
    case 'MEDIA_UPLOADED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'La til bilde på' : 'Uploaded photo for'}{' '}
          <span className="font-semibold text-slate-900 dark:text-white">
            {p.target_type || 'item'}
          </span>
          {p.original_filename ? ` (${p.original_filename})` : ''}
        </p>
      );
    }
    case 'MEDIA_DELETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Slettet bildevedlegg' : 'Removed photo attachment'}
        </p>
      );
    }
    case 'DATA_QUALITY_QUEST_COMPLETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Fullførte oppdrag' : 'Completed quest'}{' '}
          <span className="font-semibold text-slate-900 dark:text-white">
            {p.quest_key}
          </span>{' '}
          (+{p.points_awarded ?? 0} p)
        </p>
      );
    }
    case 'MEMBER_PROFILE_CREATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'La til husstandsprofil' : 'Added household profile'}{' '}
          {p.profile_kind ? `(${p.profile_kind})` : ''}
        </p>
      );
    }
    case 'MEMBER_PROFILE_UPDATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Oppdaterte husstandsprofil' : 'Updated household profile'}
        </p>
      );
    }
    case 'MEMBER_PROFILE_ARCHIVED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Arkiverte husstandsprofil' : 'Archived household profile'}
        </p>
      );
    }
    case 'MEMBER_PROFILE_RESTORED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Gjenopprettet husstandsprofil' : 'Restored household profile'}
        </p>
      );
    }
    case 'MEMBER_PROFILE_ERASED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Slettet profildata permanent' : 'Permanently erased profile data'}
        </p>
      );
    }
    case 'MEMBER_PROFILE_LINKED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Koblet profil til tilgang' : 'Linked profile to membership'}
        </p>
      );
    }
    case 'MEMBER_PROFILE_UNLINKED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Koblet profil fra tilgang' : 'Unlinked profile from membership'}
        </p>
      );
    }
    case 'SPACE_MEMBERSHIP_GRANTED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Ga tilgang til rommet' : 'Granted Space access'}
          {p.role_name ? ` (${p.role_name})` : ''}
        </p>
      );
    }
    case 'SPACE_MEMBERSHIP_ROLE_CHANGED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Endret tilgangsrolle' : 'Changed membership role'}
          {p.old_role && p.new_role ? `: ${p.old_role} → ${p.new_role}` : ''}
        </p>
      );
    }
    case 'SPACE_MEMBERSHIP_REVOKED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Trakk tilbake tilgang til rommet' : 'Revoked Space access'}
        </p>
      );
    }
    case 'SPACE_MEMBERSHIP_REACTIVATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Reaktiverte tilgang til rommet' : 'Reactivated Space access'}
        </p>
      );
    }
    case 'USER_ACCOUNT_STATUS_CHANGED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Endret kontostatus' : 'Changed account status'}
          {p.new_status ? ` (${p.new_status})` : ''}
        </p>
      );
    }
    case 'USER_ACCOUNT_DELETED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Slettet brukerkonto' : 'Deleted user account'}
        </p>
      );
    }
    case 'SPACE_OWNERSHIP_INITIALIZED':
    case 'SPACE_OWNERSHIP_TRANSFERRED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {ev.event_type === 'SPACE_OWNERSHIP_INITIALIZED'
            ? locale === 'no'
              ? 'Initialiserte eierskap for rommet'
              : 'Initialized Space ownership'
            : locale === 'no'
            ? 'Overførte eierskap for rommet'
            : 'Transferred Space ownership'}
        </p>
      );
    }
    case 'SPACE_MODULE_UPDATED': {
      return (
        <p className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
          {locale === 'no' ? 'Oppdaterte modul' : 'Updated module'}{' '}
          <span className="font-semibold text-slate-900 dark:text-white">
            {p.module_key || ''}
          </span>{' '}
          ({p.enabled ? (locale === 'no' ? 'aktivert' : 'enabled') : locale === 'no' ? 'deaktivert' : 'disabled'})
        </p>
      );
    }
    default: {
      const readable = ev.event_type.replace(/_/g, ' ').toLowerCase();
      return (
        <p className="text-xs text-slate-600 dark:text-slate-300 capitalize">
          {readable}
        </p>
      );
    }
  }
};
