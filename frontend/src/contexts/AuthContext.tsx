import React, { createContext, useContext, useState, useEffect } from 'react';
import { User, WorkspaceSummary } from '../types';
import { authAPI } from '../services/api';

interface AuthContextType {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  activeWorkspace: WorkspaceSummary | null;
  setActiveWorkspace: (ws: WorkspaceSummary | null) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('docmind_token'));
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceSummary | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshUser = async () => {
    try {
      const userData = await authAPI.getMe();
      setUser(userData);
      // Select first workspace as default if none selected
      if (userData.workspaces && userData.workspaces.length > 0) {
        setActiveWorkspace((current) => {
          if (!current || !userData.workspaces.some((w) => w.id === current.id)) {
            return userData.workspaces[0];
          }
          return current;
        });
      }
    } catch (error) {
      console.error('Failed to fetch user profile:', error);
      logout();
    }
  };

  useEffect(() => {
    const initAuth = async () => {
      if (token) {
        await refreshUser();
      }
      setIsLoading(false);
    };
    initAuth();
  }, [token]);

  const login = async (email: string, password: string) => {
    setIsLoading(true);
    try {
      const data = await authAPI.login(email, password);
      localStorage.setItem('docmind_token', data.access_token);
      setToken(data.access_token);
      setUser(data.user);
      if (data.user.workspaces && data.user.workspaces.length > 0) {
        setActiveWorkspace(data.user.workspaces[0]);
      }
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (email: string, password: string, fullName: string) => {
    setIsLoading(true);
    try {
      // Register new account
      await authAPI.register(email, password, fullName);
      // Automatically log in to receive access token
      await login(email, password);
    } finally {
      setIsLoading(false);
    }
  };

  const logout = () => {
    localStorage.removeItem('docmind_token');
    setToken(null);
    setUser(null);
    setActiveWorkspace(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!user && !!token,
        isLoading,
        activeWorkspace,
        setActiveWorkspace,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
