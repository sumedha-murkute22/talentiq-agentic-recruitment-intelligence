import React, { createContext, useContext, useEffect, useState } from 'react';
import { api, getToken, setToken } from '../api/client';

export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  role: string;
  role_label: string;
  org_id: string;
  org_name: string;
  permissions: string[];
}

export interface OrgItem {
  id: string;
  name: string;
  industry: string;
  role: string;
  role_label: string;
}

interface AuthContextValue {
  user: UserInfo | null;
  organisations: OrgItem[];
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    organisation_name: string;
    industry: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchOrg: (orgId: string) => Promise<void>;
  createOrg: (name: string, industry: string) => Promise<void>;
  hasPerm: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [organisations, setOrganisations] = useState<OrgItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get('/api/auth/me')
      .then((res) => {
        setUser(res.user);
        setOrganisations(res.organisations || []);
      })
      .catch(() => {
        setToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const applyTokenPayload = (res: any) => {
    setToken(res.access_token);
    setUser(res.user);
    setOrganisations(res.organisations || []);
  };

  const login = async (email: string, password: string) => {
    const res = await api.post('/api/auth/login', { email, password });
    applyTokenPayload(res);
  };

  const register = async (payload: {
    email: string;
    full_name: string;
    password: string;
    organisation_name: string;
    industry: string;
  }) => {
    const res = await api.post('/api/auth/register', payload);
    applyTokenPayload(res);
  };

  const logout = async () => {
    try {
      await api.post('/api/auth/logout');
    } catch {
      // ignore
    }
    setToken(null);
    setUser(null);
    setOrganisations([]);
  };

  const switchOrg = async (orgId: string) => {
    const res = await api.post('/api/auth/switch-org', { org_id: orgId });
    applyTokenPayload(res);
  };

  const createOrg = async (name: string, industry: string) => {
    const res = await api.post('/api/auth/organisations', { name, industry });
    applyTokenPayload(res);
  };

  const hasPerm = (perm: string) => Boolean(user?.permissions?.includes(perm));

  return (
    <AuthContext.Provider
      value={{ user, organisations, loading, login, register, logout, switchOrg, createOrg, hasPerm }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
