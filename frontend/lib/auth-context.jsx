import { createContext, useContext, useEffect, useState } from "react";

import { getMe } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [status, setStatus] = useState("loading");

  useEffect(() => {
    getMe()
      .then((u) => {
        setUser(u);
        setStatus("authenticated");
      })
      .catch(() => setStatus("anonymous"));
  }, []);

  function signIn(u) {
    setUser(u);
    setStatus("authenticated");
  }

  function signOut() {
    setUser(null);
    setStatus("anonymous");
  }

  function updateUser(u) {
    setUser(u);
  }

  return <AuthContext.Provider value={{ user, status, signIn, signOut, updateUser }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth() must be used inside <AuthProvider>");
  return ctx;
}
