import { it, expect, vi } from 'vitest';
import { render, fireEvent, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Sidebar } from './components/Layout/Sidebar';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { api } from './lib/api';
import { useAuthStore } from './stores/authStore';
import { useOrganizationStore } from './stores/organizationStore';

vi.mock('./lib/api', () => ({ api: { get: vi.fn(), post: vi.fn() } }));

it('registers, selects an organization, revokes the server session and logs in again', async () => {
  const user = { id: 'u', firstName: 'Test', lastName: 'Owner', email: 'owner@example.invalid' };
  vi.mocked(api.post).mockResolvedValue({ data: { data: { user, accessToken: crypto.randomUUID() } } });
  vi.mocked(api.get).mockResolvedValue({ data: { data: { user, organizations: [
    { organizationId: 'org', organization: { id: 'org', name: 'Orchard' } },
  ] } } });
  const { container } = render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/register']}>
        <Routes>
          <Route path="/register" element={<Register />} />
          <Route path="/dashboard" element={<Sidebar isOpen onClose={vi.fn()} />} />
          <Route path="/login" element={<Login />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  const submit = (fields: Record<string,string>) => {
    for(const [name,value] of Object.entries(fields)) {
      fireEvent.change(container.querySelector('input[name="'+name+'"]')!,{target:{value}});
    }
    fireEvent.submit(container.querySelector('form')!);
  };
  const password = crypto.randomUUID() + 'Aa1';
  submit({firstName:user.firstName,lastName:user.lastName,email:user.email,password,organizationName:'Orchard'});
  const logout = await screen.findByText('Logout');
  expect(localStorage.getItem('ekos_organization_id')).toBe('org');
  fireEvent.click(logout);
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/auth/logout'));
  await waitFor(()=>expect(useAuthStore.getState().isAuthenticated).toBe(false));
  expect(useOrganizationStore.getState().currentOrganization).toBeNull();
  submit({email:user.email,password});
  await screen.findByText('Logout');
  expect(useAuthStore.getState().isAuthenticated).toBe(true);
});
