import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import AccessDeniedPage from '../../pages/AccessDeniedPage';
import { AppShell } from '../layout/AppShell';
import { LoadingState } from '../ui';

export interface ProtectedRouteProps {
  children: React.ReactNode;
  requiredPermission?: string;
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({
  children,
  requiredPermission,
}) => {
  const { status, isAuthenticated, hasPermission } = useAuth();
  const location = useLocation();

  if (status === 'loading') {
    return (
      <AppShell title="Checking Session" subtitle="Restoring authenticated workspace state" hideRuntimeBar>
        <LoadingState label="Verifying active session..." rows={3} />
      </AppShell>
    );
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to="/login"
        replace
        state={{
          from: `${location.pathname}${location.search}`,
          sessionExpired: status === 'expired',
        }}
      />
    );
  }

  if (requiredPermission && !hasPermission(requiredPermission)) {
    return <AccessDeniedPage requiredPermission={requiredPermission} />;
  }

  return <>{children}</>;
};

export default ProtectedRoute;
