"use client";

import dynamic from "next/dynamic";

import type { WorldMapProps } from "./WorldMap";

// Leaflet accesses `window` at import time, so the map must load client-side only.
const WorldMap = dynamic(() => import("./WorldMap"), { ssr: false });

export default function WorldMapLazy(props: WorldMapProps) {
  return <WorldMap {...props} />;
}
