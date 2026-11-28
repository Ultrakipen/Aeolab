"use client";

import { useEffect } from "react";
import { excludeThisBrowser } from "@/lib/visit";

export function ExcludeAdminBrowser() {
  useEffect(() => {
    excludeThisBrowser();
  }, []);
  return null;
}
