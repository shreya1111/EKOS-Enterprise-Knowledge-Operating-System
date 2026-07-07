import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/hooks/useAuth';
import { useOrganizationStore } from '@/stores/organizationStore';
import { Button } from '@ekos/ui';

export const Header: React.FC = () => {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { currentOrganization } = useOrganizationStore();

  return (
    <header className="bg-white border-b border-gray-200 sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-16">
          <div className="flex items-center space-x-8">
            <button onClick={() => navigate('/dashboard')} className="flex items-center">
              <span className="text-2xl font-bold text-primary-600">EKOS</span>
            </button>

            {currentOrganization && (
              <nav className="hidden md:flex space-x-4">
                <button
                  onClick={() => navigate('/dashboard')}
                  className="text-gray-700 hover:text-primary-600 px-3 py-2 rounded-md text-sm font-medium"
                >
                  Dashboard
                </button>
                <button
                  onClick={() => navigate('/teams')}
                  className="text-gray-700 hover:text-primary-600 px-3 py-2 rounded-md text-sm font-medium"
                >
                  Teams
                </button>
                <button
                  onClick={() => navigate('/settings')}
                  className="text-gray-700 hover:text-primary-600 px-3 py-2 rounded-md text-sm font-medium"
                >
                  Settings
                </button>
              </nav>
            )}
          </div>

          <div className="flex items-center space-x-4">
            {currentOrganization && (
              <button
                onClick={() => navigate('/organizations/switch')}
                className="text-sm text-gray-700 hover:text-primary-600"
              >
                {currentOrganization.name}
              </button>
            )}

            {user && (
              <div className="flex items-center space-x-3">
                <div className="flex items-center justify-center w-8 h-8 bg-primary-600 text-white rounded-full text-sm font-medium">
                  {user.firstName[0]}
                  {user.lastName[0]}
                </div>
                <Button variant="ghost" size="sm" onClick={() => logout()}>
                  Logout
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
