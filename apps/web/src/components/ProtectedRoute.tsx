import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { Organization } from '@ekos/types';
import { useAuth } from '@/hooks/useAuth';
import { api } from '@/lib/api';
import { useOrganizationStore } from '@/stores/organizationStore';
import { Navigate, useMatch } from 'react-router-dom';
import { useAuthStore } from '@/stores/authStore';

interface ProtectedRouteProps {
  children: React.ReactNode;
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { isAuthenticated } = useAuthStore();

  const documents = useMatch('/documents/*');

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return documents ? <DocumentWorkspace>{children}</DocumentWorkspace> : <>{children}</>;
};

const DocumentWorkspace: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { organizationsQuery } = useAuth();
  const { currentOrganization, setOrganizations, setCurrentOrganization } = useOrganizationStore();
  const cache = useQueryClient();
  const [name, setName] = React.useState('My workspace');
  const create = useMutation({
    mutationFn: async () => {
      const response = await api.post<{ data: { organization: Organization } }>(
        '/organizations', { name: name.trim() }
      );
      return response.data.data.organization;
    },
    onSuccess: (organization) => {
      setOrganizations([organization]);
      setCurrentOrganization(organization);
      cache.setQueryData(['organizations'], [organization]);
    },
  });

  if (currentOrganization && localStorage.getItem('ekos_organization_id') === currentOrganization.id) {
    return <>{children}</>;
  }
  if (organizationsQuery.isError) {
    return <button className="p-6" onClick={() => organizationsQuery.refetch()}>Retry loading workspaces</button>;
  }
  if (!organizationsQuery.data || organizationsQuery.data.length > 0) {
    return <p className="p-6">Loading workspace...</p>;
  }
  return (
    <main className="mx-auto mt-16 max-w-md rounded-xl border bg-white p-8 shadow-sm">
      <h1 className="text-2xl font-bold">Set up your workspace</h1>
      <p className="my-4 text-gray-600">Your documents and search results belong to a workspace. Create one to continue.</p>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !create.isPending) create.mutate();
      }}>
        <label className="block font-medium">Workspace name
          <input className="mt-2 w-full rounded-lg border p-3" required maxLength={100}
            value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        {create.isError && <p role="alert" className="mt-3 text-red-700">Could not create workspace. Please try again.</p>}
        <button className="mt-5 w-full rounded-lg bg-blue-600 p-3 font-medium text-white disabled:opacity-50"
          disabled={!name.trim() || create.isPending}>
          {create.isPending ? 'Creating...' : 'Create workspace'}
        </button>
      </form>
      <a href="/dashboard" className="mt-4 block text-center text-blue-700">Back to dashboard</a>
    </main>
  );
};
