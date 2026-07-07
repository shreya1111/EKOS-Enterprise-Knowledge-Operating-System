import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '@/lib/api';
import { useAuthStore } from '@/stores/authStore';
import { useOrganizationStore } from '@/stores/organizationStore';
import { LoginRequest, RegisterRequest, ApiResponse, User } from '@ekos/types';

export function useAuth() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { setAuth, clearAuth, user, isAuthenticated } = useAuthStore();
  const { clearOrganization } = useOrganizationStore();

  const loginMutation = useMutation({
    mutationFn: async (data: LoginRequest) => {
      const response = await api.post<ApiResponse<{ user: User; accessToken: string }>>(
        '/auth/login',
        data
      );
      return response.data;
    },
    onSuccess: (data) => {
      if (data.data) {
        setAuth(data.data.user, data.data.accessToken);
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
    onSuccess: (data) => {
      if (data.data) {
        setAuth(data.data.user, data.data.accessToken);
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
  };
}
