import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { Organization } from '@ekos/types';

interface OrganizationState {
  currentOrganization: Organization | null;
  organizations: Organization[];
  setCurrentOrganization: (organization: Organization) => void;
  setOrganizations: (organizations: Organization[]) => void;
  clearOrganization: () => void;
}

export const useOrganizationStore = create<OrganizationState>()(
  persist(
    (set) => ({
      currentOrganization: null,
      organizations: [],

      setCurrentOrganization: (organization) => {
        localStorage.setItem('ekos_organization_id', organization.id);
        set({ currentOrganization: organization });
      },

      setOrganizations: (organizations) => {
        set({ organizations });
      },

      clearOrganization: () => {
        localStorage.removeItem('ekos_organization_id');
        set({ currentOrganization: null, organizations: [] });
      },
    }),
    {
      name: 'ekos-organization',
    }
  )
);
