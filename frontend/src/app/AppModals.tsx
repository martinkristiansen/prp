import React from 'react';
import { AddContainerModal } from '../components/AddContainerModal';
import { CreateSpaceModal } from '../components/CreateSpaceModal';
import { GlobalSearchModal } from '../components/GlobalSearchModal';
import { HAImportModal } from '../components/HAImportModal';
import { ItemTemplatesModal } from '../components/ItemTemplatesModal';
import { SpaceModulesModal } from '../features/spaces/SpaceModulesModal';
import { PeopleManagementModal } from '../features/people';
import type {
  Container,
  CreateContainerPayload,
  CurrentUser,
  ItemSearchResult,
  PendingImageSelection,
  SpaceModuleKey,
} from '../types/domain';

interface AppModalsProps {
  spaceId: string;
  currentUser: CurrentUser | null;
  allContainers: Container[];
  canWrite: boolean;
  canAdmin: boolean;
  isAddRootOpen: boolean;
  isHAImportOpen: boolean;
  isGlobalSearchOpen: boolean;
  isTemplatesOpen: boolean;
  isCreateSpaceOpen: boolean;
  isSpaceModulesOpen: boolean;
  isPeopleModalOpen: boolean;
  onCloseAddRoot: () => void;
  onCloseHAImport: () => void;
  onCloseGlobalSearch: () => void;
  onCloseTemplates: () => void;
  onCloseCreateSpace: () => void;
  onCloseSpaceModules: () => void;
  onClosePeopleModal: () => void;
  onCreateRootContainer: (
    payload: CreateContainerPayload,
    pendingSelection?: PendingImageSelection | null
  ) => Promise<void>;
  onRefresh: () => void;
  onSelectSearchResult: (item: ItemSearchResult) => void;
  onShowToast: (message: string, type?: 'success' | 'error') => void;
  onTemplatesChanged: () => void;
  onCreateSpace: (name: string) => Promise<void>;
  onModulesChanged: (enabledModules: SpaceModuleKey[]) => void;
  onPeopleChanged: () => void;
}

export const AppModals: React.FC<AppModalsProps> = ({
  spaceId,
  currentUser,
  allContainers,
  canWrite,
  canAdmin,
  isAddRootOpen,
  isHAImportOpen,
  isGlobalSearchOpen,
  isTemplatesOpen,
  isCreateSpaceOpen,
  isSpaceModulesOpen,
  isPeopleModalOpen,
  onCloseAddRoot,
  onCloseHAImport,
  onCloseGlobalSearch,
  onCloseTemplates,
  onCloseCreateSpace,
  onCloseSpaceModules,
  onClosePeopleModal,
  onCreateRootContainer,
  onRefresh,
  onSelectSearchResult,
  onShowToast,
  onTemplatesChanged,
  onCreateSpace,
  onModulesChanged,
  onPeopleChanged,
}) => {
  return (
    <>
      <AddContainerModal
        isOpen={isAddRootOpen}
        onClose={onCloseAddRoot}
        onSubmit={onCreateRootContainer}
        spaceId={spaceId}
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

      <PeopleManagementModal
        isOpen={isPeopleModalOpen}
        spaceId={spaceId}
        currentUser={currentUser}
        canWrite={canWrite}
        canAdmin={canAdmin}
        onClose={onClosePeopleModal}
        onShowToast={onShowToast}
        onPeopleChanged={onPeopleChanged}
      />
    </>
  );
};
