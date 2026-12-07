import React, { createContext, useState } from 'react';
import { User } from '../types/auth';
import { auth, signOut } from '../config/firebase';

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string, user: User) => void;
  updateUser: (updated: Partial<User>) => void;
  logout: () => void;
  isAuthenticated: boolean;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

function readSessionToken(): string | null {
  try {
    // Clear legacy persistent tokens so reopening a closed page starts logged out
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    return sessionStorage.getItem('token');
  } catch {
    return null;
  }
}

function readSessionUser(): User | null {
  try {
    const raw = sessionStorage.getItem('user');
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => readSessionToken());
  const [user, setUser] = useState<User | null>(() => readSessionUser());

  const login = (newToken: string, newUser: User) => {
    setToken(newToken);
    setUser(newUser);
    try {
      sessionStorage.setItem('token', newToken);
      sessionStorage.setItem('user', JSON.stringify(newUser));
    } catch {
      // ignore storage errors
    }
  };

  const updateUser = (updated: Partial<User>) => {
    setUser(prev => {
      if (!prev) return null;
      const merged = { ...prev, ...updated };
      try {
        sessionStorage.setItem('user', JSON.stringify(merged));
      } catch {
        // ignore storage errors
      }
      return merged;
    });
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    try {
      sessionStorage.removeItem('token');
      sessionStorage.removeItem('user');
      localStorage.removeItem('token');
      localStorage.removeItem('user');
    } catch {
      // ignore storage errors
    }
    void signOut(auth).catch(() => {});
  };

  return (
    <AuthContext.Provider value={{ user, token, login, updateUser, logout, isAuthenticated: !!token }}>
      {children}
    </AuthContext.Provider>
  );
};
