export type KnowledgeStatus = 'DRAFT' | 'VERIFIED';
export type AssignmentMode = 'DIRECT' | 'ROUND_ROBIN' | 'BOUNTY_POOL';
export type RecurrenceMode = 'FIXED' | 'FLOATING' | 'TRIGGER';
export type FollowUpAssignmentMode = 'INHERIT_PREVIOUS' | 'BOUNTY_POOL' | 'USE_TARGET_DEFAULT';
export type TaskInstanceStatus = 'SCHEDULED' | 'OPEN' | 'IN_PROGRESS' | 'SNOOZED' | 'DONE' | 'SKIPPED';

export interface KnowledgeContent {
  steps: string[];
  pitfalls: string[];
  equipment_notes: string[];
}

export interface TaskResourceRequirement {
  id: string;
  space_id: string;
  task_def_id: string;
  resource_id?: string | null;
  template_id?: string | null;
  template_name?: string | null;
  ingredient_key?: string | null;
  quantity_needed: number | string;
  is_consumable: boolean;
  resource_name?: string | null;
  available_quantity?: number | string | null;
  unit?: string | null;
  status?: string | null;
  is_low_stock?: boolean;
  container_id?: string | null;
  container_name?: string | null;
}

export interface RecurrenceRule {
  id: string;
  space_id: string;
  task_def_id: string;
  mode: RecurrenceMode;
  rrule_string?: string | null;
  interval_days?: number | null;
  trigger_condition?: string | null;
  grace_period_days: number;
  is_active: boolean;
}

export interface TaskFollowUpRule {
  id: string;
  space_id: string;
  source_task_def_id: string;
  target_task_def_id: string;
  target_task_title?: string | null;
  trigger_status: string;
  delay_minutes: number;
  due_window_minutes?: number | null;
  assignment_mode: FollowUpAssignmentMode;
  is_optional: boolean;
  sort_order: number;
  created_at: string;
}

export interface TaskDefinition {
  id: string;
  space_id: string;
  title: string;
  summary?: string | null;
  asset_id?: string | null;
  asset_name?: string | null;
  asset_container_id?: string | null;
  container_id?: string | null;
  container_name?: string | null;
  container_path?: string | null;
  category?: string | null;
  estimated_minutes: number;
  difficulty_weight: number;
  base_points: number;
  knowledge_status: KnowledgeStatus;
  knowledge_content: KnowledgeContent;
  default_assignment_mode: AssignmentMode;
  default_assignee_id?: string | null;
  default_assignee_profile_id?: string | null;
  last_assigned_member_id?: string | null;
  last_assigned_profile_id?: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  recurrence_rule?: RecurrenceRule | null;
  resource_requirements: TaskResourceRequirement[];
  follow_up_rules: TaskFollowUpRule[];
  immediate_instance?: TaskInstance | null;
  has_low_stock_resources?: boolean;
  low_stock_resource_count?: number;
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
}

export interface TaskInstance {
  id: string;
  space_id: string;
  task_def_id: string;
  assigned_to?: string | null;
  assigned_profile_id?: string | null;
  assigned_display_name?: string | null;
  assigned_to_email?: string | null;
  status: TaskInstanceStatus;
  parent_instance_id?: string | null;
  chain_root_id?: string | null;
  available_at: string;
  due_at?: string | null;
  completed_at?: string | null;
  actual_minutes?: number | null;
  completion_notes?: string | null;
  created_at: string;
  task_title?: string | null;
  task_summary?: string | null;
  category?: string | null;
  estimated_minutes?: number | null;
  difficulty_weight?: number | null;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus | null;
  knowledge_content?: KnowledgeContent | null;
  asset_id?: string | null;
  asset_name?: string | null;
  asset_container_id?: string | null;
  container_id?: string | null;
  container_name?: string | null;
  container_path?: string | null;
  parent_task_title?: string | null;
  is_chained_deadline_bonus_eligible: boolean;
  resource_requirements: TaskResourceRequirement[];
  optional_follow_ups: TaskFollowUpRule[];
  has_low_stock_resources?: boolean;
  low_stock_resource_count?: number;
  primary_media_id?: string | null;
  thumbnail_url?: string | null;
  image_url?: string | null;
  primary_media_origin?: 'ACTUAL_PHOTO' | 'REPRESENTATIVE' | null;
}

export interface TaskContextFilter {
  containerId?: string;
  assetId?: string;
  includeSubcontainers?: boolean;
  label: string;
}

export interface TaskCompletePayload {
  member_id?: string;
  beneficiary_profile_id?: string | null;
  actual_minutes?: number;
  completion_notes?: string;
  update_estimate?: boolean;
  append_step?: string;
  append_pitfall?: string;
  append_equipment_note?: string;
  mark_verified?: boolean;
  triggered_optional_rules?: string[];
}

export interface RecurrenceRuleInputPayload {
  mode: RecurrenceMode;
  rrule_string?: string | null;
  interval_days?: number | null;
  trigger_condition?: string | null;
  grace_period_days?: number;
  is_active?: boolean;
}

export interface TaskResourceRequirementInputPayload {
  resource_id?: string | null;
  template_id?: string | null;
  ingredient_key?: string | null;
  unit?: string | null;
  quantity_needed: number;
  is_consumable: boolean;
}

export interface TaskDefinitionCreatePayload {
  title: string;
  summary?: string | null;
  asset_id?: string | null;
  container_id?: string | null;
  category?: string | null;
  estimated_minutes?: number;
  difficulty_weight?: number;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus;
  knowledge_content?: KnowledgeContent;
  default_assignment_mode?: AssignmentMode;
  default_assignee_id?: string | null;
  default_assignee_profile_id?: string | null;
  create_immediate_instance?: boolean;
  recurrence_rule?: RecurrenceRuleInputPayload | null;
  resource_requirements?: TaskResourceRequirementInputPayload[];
}

export interface TaskDefinitionUpdatePayload {
  title?: string;
  summary?: string | null;
  asset_id?: string | null;
  container_id?: string | null;
  category?: string | null;
  estimated_minutes?: number;
  difficulty_weight?: number;
  base_points?: number | null;
  knowledge_status?: KnowledgeStatus;
  knowledge_content?: KnowledgeContent;
  default_assignment_mode?: AssignmentMode;
  default_assignee_id?: string | null;
  default_assignee_profile_id?: string | null;
  is_archived?: boolean;
  recurrence_rule?: RecurrenceRuleInputPayload | null;
  resource_requirements?: TaskResourceRequirementInputPayload[];
}

export interface TaskCompleteResponse {
  instance: TaskInstance;
  points_earned: number;
  bonus_applied: boolean;
  next_recurrence_instance?: TaskInstance | null;
  spawned_follow_ups: TaskInstance[];
  deducted_resources: Array<{
    item_id: string;
    item_name: string;
    deducted: string;
    new_quantity: string;
    status: string;
  }>;
}

export interface RewardLedgerEntry {
  id: string;
  space_id: string;
  member_id?: string | null;
  member_profile_id?: string | null;
  member_display_name?: string | null;
  instance_id?: string | null;
  points_delta: number;
  reason_code?: string | null;
  reason: string;
  created_at: string;
}

export interface MemberRewardBalance {
  member_id?: string | null;
  profile_id?: string | null;
  display_name: string;
  profile_kind?: string;
  is_linked?: boolean;
  role_name?: string | null;
  balance: number;
}

export interface RewardSummary {
  space_id: string;
  members: MemberRewardBalance[];
  recent_ledger: RewardLedgerEntry[];
}

export type QuestStatus = 'IN_PROGRESS' | 'CLAIMABLE' | 'CLAIMED';

export interface DataQualityQuest {
  quest_key: string;
  track: string;
  milestone_target: number;
  current_count: number;
  progress_percent: number;
  points_reward: number;
  status: QuestStatus;
  target_module: 'inventory' | 'food' | 'tasks';
}

export interface QuestsOverview {
  quests: DataQualityQuest[];
  claimable_count: number;
  claimed_count: number;
}

export interface QuestClaimResponse {
  quest_key: string;
  points_awarded: number;
  new_balance: number;
  overview: QuestsOverview;
}
