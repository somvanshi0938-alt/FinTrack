import { createContext, useCallback, useContext, useEffect, useState } from "react";
import api from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [preferences, setPreferences] = useState({ theme: "light" });
  const [loading, setLoading] = useState(true);

  const applyTheme = useCallback((theme) => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem("fintrackk_theme", theme);
  }, []);

  const loadProfile = useCallback(async () => {
    const token = localStorage.getItem("fintrackk_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const [meRes, prefRes] = await Promise.all([api.get("/auth/me"), api.get("/auth/preferences")]);
      setUser(meRes.data);
      setPreferences(prefRes.data);
      applyTheme(prefRes.data.theme || localStorage.getItem("fintrackk_theme") || "light");
    } catch {
      localStorage.removeItem("fintrackk_access_token");
      localStorage.removeItem("fintrackk_refresh_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [applyTheme]);

  useEffect(() => {
    const saved = localStorage.getItem("fintrackk_theme") || "light";
    applyTheme(saved);
    loadProfile();
  }, [applyTheme, loadProfile]);

  const login = async (email, password) => {
    const res = await api.post("/auth/login", { email, password });
    localStorage.setItem("fintrackk_access_token", res.data.access_token);
    localStorage.setItem("fintrackk_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    try {
      const prefRes = await api.get("/auth/preferences");
      setPreferences(prefRes.data);
      applyTheme(prefRes.data.theme || "light");
    } catch {
      // ignore preference fetch error
    }
    return res.data.user;
  };

  const register = async (payload) => {
    const res = await api.post("/auth/register", payload);
    localStorage.setItem("fintrackk_access_token", res.data.access_token);
    localStorage.setItem("fintrackk_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    return res.data.user;
  };

  const logout = async () => {
    const refreshToken = localStorage.getItem("fintrackk_refresh_token");
    try {
      await api.post("/auth/logout", { refresh_token: refreshToken });
    } catch {
      // clear tokens regardless
    } finally {
      localStorage.removeItem("fintrackk_access_token");
      localStorage.removeItem("fintrackk_refresh_token");
      setUser(null);
    }
  };

  const toggleTheme = async () => {
    const next = preferences.theme === "dark" ? "light" : "dark";
    setPreferences((p) => ({ ...p, theme: next }));
    applyTheme(next);
    if (user && user.role !== "demo") {
      try {
        await api.patch("/auth/preferences", { theme: next });
      } catch {
        // ignore
      }
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        preferences,
        setPreferences,
        loading,
        login,
        register,
        logout,
        toggleTheme,
        refreshUser: loadProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
