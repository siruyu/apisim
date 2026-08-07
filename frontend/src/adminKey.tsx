import { createContext, useContext, useState, type ReactNode } from "react";

interface AdminKeyContextValue {
  adminKey: string;
  setAdminKey: (key: string) => void;
  clearAdminKey: () => void;
}

const AdminKeyContext = createContext<AdminKeyContextValue | null>(null);

export function AdminKeyProvider({ children }: { children: ReactNode }) {
  const [adminKey, setAdminKey] = useState<string>(() => {
    return sessionStorage.getItem("tbrls_admin_key") ?? "";
  });

  const setKey = (key: string) => {
    setAdminKey(key);
    if (key) sessionStorage.setItem("tbrls_admin_key", key);
    else sessionStorage.removeItem("tbrls_admin_key");
  };

  return (
    <AdminKeyContext.Provider
      value={{ adminKey, setAdminKey: setKey, clearAdminKey: () => setKey("") }}
    >
      {children}
    </AdminKeyContext.Provider>
  );
}

export function useAdminKey(): AdminKeyContextValue {
  const ctx = useContext(AdminKeyContext);
  if (!ctx) throw new Error("useAdminKey must be used within AdminKeyProvider");
  return ctx;
}
