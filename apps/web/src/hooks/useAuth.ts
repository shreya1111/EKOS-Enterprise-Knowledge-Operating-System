import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '@/lib/api';
import { useAuthStore } from '@/stores/authStore';
import { useOrganizationStore } from '@/stores/organizationStore';
import { LoginRequest, RegisterRequest, ApiResponse, User, Organization } from '@ekos/types';

export function useAuth() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { setAuth, clearAuth, user, isAuthenticated } = useAuthStore();
  const { clearOrganization, setCurrentOrganization, setOrganizations, currentOrganization } =
    useOrganizationStore();

  const loginMutation = useMutation({
    mutationFn: async (data: LoginRequest) => {
      const response = await api.post<ApiResponse<{ user: User; accessToken: string }>>(
        '/auth/login',
        data
      );
      return response.data;
    },
    onSuccess: async (data) => {
      if (data.data) {
        setAuth(data.data.user, data.data.accessToken);

        try {
          const response = await api.get<
            ApiResponse<{
              organizations: Array<
                | Organization
                | { organization?: Organization; id?: string; name?: string; organizationId?: string }
              >;
            }>
          >('/organizations');
          const rawOrganizations = response.data.data?.organizations ?? [];
          const organizations = rawOrganizations
            .map((entry) => {
              const org = 'organization' in entry && entry.organization ? entry.organization : entry;
              return {
                ...org,
                id: (org as { organizationId?: string; id?: string }).organizationId || org.id,
              } as Organization;
            })
            .filter((org): org is Organization => Boolean(org?.id && org?.name));

          setOrganizations(organizations);

          if (organizations.length > 0) {
            setCurrentOrganization(organizations[0]);
          }
        } catch (error) {
          console.warn('Failed to load organizations after login', error);
        }

        navigate('/dashboard');
      }
    },
  });

  const registerMutation = useMutation({
    mutationFn: async (data: RegisterRequest) => {
      const response = await api.post<ApiResponse<{ user: User; accessToken: string }>>(
        '/auth/register',
        data
      );
      return response.data;
    },
    onSuccess: async (data) => {
      if (data.data) {
        setAuth(data.data.user, data.data.accessToken);

        try {
          const response = await api.get<
            ApiResponse<{
              organizations: Array<
                | Organization
                | { organization?: Organization; id?: string; name?: string; organizationId?: string }
              >;
            }>
          >('/organizations');
          const rawOrganizations = response.data.data?.organizations ?? [];
          const organizations = rawOrganizations
            .map((entry) => {
              const org = 'organization' in entry && entry.organization ? entry.organization : entry;
              return {
                ...org,
                id: (org as { organizationId?: string; id?: string }).organizationId || org.id,
              } as Organization;
            })
            .filter((org): org is Organization => Boolean(org?.id && org?.name));

          setOrganizations(organizations);

          if (organizations.length > 0) {
            setCurrentOrganization(organizations[0]);
          }
        } catch (error) {
          console.warn('Failed to load organizations after register', error);
        }

        navigate('/dashboard');
      }
    },
  });

  const logoutMutation = useMutation({
    mutationFn: async () => {
      await api.post('/auth/logout');
    },
    onSuccess: () => {
      clearAuth();
      clearOrganization();
      queryClient.clear();
      navigate('/login');
    },
  });

  const meQuery = useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      const response = await api.get<ApiResponse<{ user: User }>>('/auth/me');
      return response.data.data?.user;
    },
    enabled: isAuthenticated,
  });

  const organizationsQuery = useQuery({
    queryKey: ['organizations'],
    queryFn: async () => {
      const response = await api.get<
        ApiResponse<{
          organizations: Array<
            | Organization
            | { organization?: Organization; id?: string; name?: string; organizationId?: string }
          >;
        }>
      >('/organizations');

      const rawOrganizations = response.data.data?.organizations ?? [];
      const organizations = rawOrganizations
        .map((entry) => {
          const org = 'organization' in entry && entry.organization ? entry.organization : entry;
          return {
            ...org,
            id: (org as { organizationId?: string; id?: string }).organizationId || org.id,
          } as Organization;
        })
        .filter((org): org is Organization => Boolean(org?.id && org?.name));

      setOrganizations(organizations);

      if (organizations.length > 0 && (!currentOrganization || !localStorage.getItem('ekos_organization_id'))) {
        setCurrentOrganization(organizations.find(org => org.id === currentOrganization?.id) ?? organizations[0]);
      }

      return organizations;
    },
    enabled: isAuthenticated,
  });

  return {
    user,
    isAuthenticated,
    login: loginMutation.mutate,
    register: registerMutation.mutate,
    logout: logoutMutation.mutate,
    isLoggingIn: loginMutation.isPending,
    isRegistering: registerMutation.isPending,
    loginError: loginMutation.error,
    registerError: registerMutation.error,
    meQuery,
    organizationsQuery,
  };
}
