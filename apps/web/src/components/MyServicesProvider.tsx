"use client";

import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";

import { saveServices, toggleService } from "@/lib/my-services";

type MyServices = {
  mine: string[];
  toggle: (key: string) => void;
};

const MyServicesContext = createContext<MyServices>({ mine: [], toggle: () => {} });

/** Shares the visitor's services between the picker and the offer cards on a page. */
export function MyServicesProvider({
  initial,
  children,
}: {
  initial: string[];
  children: ReactNode;
}) {
  const [mine, setMine] = useState(initial);
  const toggle = useCallback((key: string) => {
    setMine((current) => {
      const next = toggleService(current, key);
      saveServices(next);
      return next;
    });
  }, []);
  const value = useMemo(() => ({ mine, toggle }), [mine, toggle]);
  return <MyServicesContext.Provider value={value}>{children}</MyServicesContext.Provider>;
}

export function useMyServices(): MyServices {
  return useContext(MyServicesContext);
}
