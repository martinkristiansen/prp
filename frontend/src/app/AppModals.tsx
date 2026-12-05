import React from 'react';
import { AddContainerModal } from '../components/AddContainerModal';
import { CreateSpaceModal } from '../components/CreateSpaceModal';
import { GlobalSearchModal } from '../components/GlobalSearchModal';
import { HAImportModal } from '../components/HAImportModal';
import { ItemTemplatesModal } from '../components/ItemTemplatesModal';
import { SpaceModulesModal } from '../features/spaces/SpaceModulesModal';
import type { Container, CreateContainerPayload, ItemSearchResult, SpaceModuleKey } from '../types/domain';

interface AppModalsProps {
  spaceId: string;
  allContainers: Container[];
  canWrite: boolean;
  canAdmin: boolean;
  isAddRootOpen: boolean;
  isHAImportOpen: boolean;
  isGlobalSearchOpen: boolean;
  isTemplatesOpen: boolean;
  isCreateSpaceOpen: boolean;
  isSpaceModulesOpen: boolean;
  onCloseAddRoot: () => void;
  onCloseHAImport: () => void;
  onCloseGlobalSearch: () => void;
  onCloseTemplates: () => void;
  onCloseCreateSpace: () => void;
  onCloseSpaceModules: () => void;
  onCreateRootContainer: (payload: CreateContainerPayload) => Promise<void>;
  onRefresh: () => void;
  onSelectSearchResult: (item: ItemSearchResult) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onTemplatesChanged: () => void;
  onCreateSpace: (name: string) => Promise<void>;
  onModulesChanged: (enabledModules: SpaceModuleKey[]) => void;
}

export const AppModals: React.FC<AppModalsProps> = ({
  spaceId,
  allContainers,
  canWrite,
  canAdmin,
  isAddRootOpen,
  isHAImportOpen,
  isGlobalSearchOpen,
  isTemplatesOpen,
  isCreateSpaceOpen,
  isSpaceModulesOpen,
  onCloseAddRoot,
  onCloseHAImport,
  onCloseGlobalSearch,
  onCloseTemplates,
  onCloseCreateSpace,
  onCloseSpaceModules,
  onCreateRootContainer,
  onRefresh,
  onSelectSearchResult,
  onShowToast,
  onTemplatesChanged,
  onCreateSpace,
  onModulesChanged,
}) => {
  return (
    <>
      <AddContainerModal
        isOpen={isAddRootOpen}
        onClose={onCloseAddRoot}
        onSubmit={onCreateRootContainer}
        parentId={null}
        parentName={null}
      />

      <HAImportModal
        isOpen={isHAImportOpen}
        onClose={onCloseHAImport}
        spaceId={spaceId}
        onSuccess={onRefresh}
      />

      <GlobalSearchModal
        isOpen={isGlobalSearchOpen}
        onClose={onCloseGlobalSearch}
        spaceId={spaceId}
        onSelectItem={onSelectSearchResult}
      />

      <ItemTemplatesModal
        isOpen={isTemplatesOpen}
        spaceId={spaceId}
        allContainers={allContainers}
        canWrite={canWrite}
        onClose={onCloseTemplates}
        onShowToast={onShowToast}
        onTemplatesChanged={onTemplatesChanged}
      />

      <CreateSpaceModal
        isOpen={isCreateSpaceOpen}
        onClose={onCloseCreateSpace}
        onCreateSpace={onCreateSpace}
      />

      <SpaceModulesModal
        isOpen={isSpaceModulesOpen}
        spaceId={spaceId}
        canAdmin={canAdmin}
        onClose={onCloseSpaceModules}
        onModulesChanged={onModulesChanged}
      />
    </>
  );
};
