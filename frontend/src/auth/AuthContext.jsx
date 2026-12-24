import { createContext, useCallback, useContext, useEffect, useState } from "react";
import api from "../api.js";

const AuthContext = createContext(null);

function getErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  return error.message || fallback;
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");

  const refreshUser = useCallback(async () => {
    setStatus("loading");
    setError("");
    try {
      const { data } = await api.get("/api/auth/me");
      setUser(data);
      setStatus("authenticated");
      return data;
    } catch (requestError) {
      if (requestError.response?.status === 401) {
        setUser(null);
        setStatus("unauthenticated");
        return null;
      }
      setUser(null);
      setStatus("error");
      setError(getErrorMessage(requestError, "Unable to check your session."));
      return null;
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const authenticate = useCallback(async (endpoint, credentials) => {
    const { data } = await api.post(endpoint, credentials);
    setUser(data);
    setStatus("authenticated");
    setError("");
    return data;
  }, []);

  const register = useCallback(
    (credentials) => authenticate("/api/auth/register", credentials),
    [authenticate],
  );
  const login = useCallback(
    (credentials) => authenticate("/api/auth/login", credentials),
    [authenticate],
  );

  const logout = useCallback(async () => {
    await api.post("/api/auth/logout");
    setUser(null);
    setStatus("unauthenticated");
    setError("");
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, status, error, login, register, logout, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return context;
}
