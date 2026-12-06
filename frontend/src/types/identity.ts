export type SpaceModuleKey = 'inventory' | 'tasks' | 'procurement' | 'food' | 'integrations';

export interface SpaceModuleState {
  module_key: SpaceModuleKey;
  enabled: boolean;
  config_json: Record<string, any>;
  updated_at?: string | null;
}

export interface SpaceModulesListOut {
  space_id: string;
  modules: SpaceModuleState[];
  enabled_modules: SpaceModuleKey[];
}

export interface CurrentUser {
  actor_id: string;
  membership_id?: string | null;
  user_account_id?: string | null;
  profile_id?: string | null;
  display_name?: string | null;
  email?: string | null;
  subject_id?: string | null;
  role: string;
  space_id: string;
  capabilities: string[];
  enabled_modules?: SpaceModuleKey[];
}

export interface SpaceSummary {
  id: string;
  name: string;
  role: string;
  container_count: number;
  item_count: number;
  is_empty: boolean;
  enabled_modules?: SpaceModuleKey[];
  created_at?: string | null;
}
