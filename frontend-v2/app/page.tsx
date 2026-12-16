"use client";

import { useEffect } from "react";
import BrandPreview from "./brand-preview/page";

export default function HomePage() {
  useEffect(() => {
    const hash = window.location.hash;

    if (/^#(verify|reset)=[A-Za-z0-9_-]+$/.test(hash)) {
      window.location.replace(`/auth/complete${hash}`);
    }
  }, []);

  return <BrandPreview />;
}