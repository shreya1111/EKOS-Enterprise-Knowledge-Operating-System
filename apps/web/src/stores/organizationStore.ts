import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { Organization } from '@ekos/types';

type OrganizationLike = Organization & { organization?: Organization; organizationId?: string };

interface OrganizationState {
  currentOrganization: Organization | null;
  organizations: Organization[];
  setCurrentOrganization: (organization: OrganizationLike | Organization) => void;
  setOrganizations: (organizations: Array<OrganizationLike | Organization>) => void;
  clearOrganization: () => void;
}

const normalizeOrganization = (value: OrganizationLike | Organization): Organization => {
  const base = 'organization' in value && value.organization ? value.organization : value;
  return {
    ...base,
    id: base.id,
  };
};

export const useOrganizationStore = create<OrganizationState>()(
  persist(
    (set) => ({
      currentOrganization: null,
      organizations: [],

      setCurrentOrganization: (organization) => {
        const normalized = normalizeOrganization(organization as OrganizationLike | Organization);
        const organizationId = ('organizationId' in organization && organization.organizationId) || normalized.id;
        localStorage.setItem('ekos_organization_id', organizationId);
        set({ currentOrganization: normalized });
      },

      setOrganizations: (organizations) => {
        const normalized = organizations.map((organization) => normalizeOrganization(organization as OrganizationLike | Organization));
        set({ organizations: normalized });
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
