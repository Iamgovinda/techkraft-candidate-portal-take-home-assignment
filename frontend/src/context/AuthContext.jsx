import { createContext, useContext, useState, useCallback } from "react";
import { getStoredAuth, setStoredAuth, clearStoredAuth } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [auth, setAuth] = useState(() => getStoredAuth());

  const signIn = useCallback((tokenResponse) => {
    setStoredAuth(tokenResponse);
    setAuth({
      token: tokenResponse.access_token,
      role: tokenResponse.role,
      email: tokenResponse.email,
      userId: tokenResponse.user_id,
    });
  }, []);

  const signOut = useCallback(() => {
    clearStoredAuth();
    setAuth(null);
  }, []);

  const isAdmin = auth?.role === "admin";

  return (
    <AuthContext.Provider value={{ auth, signIn, signOut, isAdmin }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
