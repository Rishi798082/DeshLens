"use client";

import dynamic from "next/dynamic";

import type { IndiaMapProps } from "./IndiaMap";

// Leaflet accesses `window` at import time, so the map must load client-side only.
const IndiaMap = dynamic(() => import("./IndiaMap"), { ssr: false });

export default function IndiaMapLazy(props: IndiaMapProps) {
  return <IndiaMap {...props} />;
}
