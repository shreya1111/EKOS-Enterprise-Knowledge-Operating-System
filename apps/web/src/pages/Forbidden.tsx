import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@ekos/ui';

export const Forbidden: React.FC = () => {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4">
      <div className="text-center">
        <h1 className="text-9xl font-bold text-red-600">403</h1>
        <h2 className="text-3xl font-semibold text-gray-900 mt-4 mb-2">Access Denied</h2>
        <p className="text-gray-600 mb-8">
          You don&apos;t have permission to access this resource.
        </p>
        <Button onClick={() => navigate('/dashboard')}>Go to Dashboard</Button>
      </div>
    </div>
  );
};
