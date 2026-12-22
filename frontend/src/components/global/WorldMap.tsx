"use client";

import * as L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo, useRef } from "react";
import { feature } from "topojson-client";

import { ISO3_TO_NUMERIC } from "@/lib/api/isoNumeric";

import topologyJson from "world-atlas/countries-110m.json";

export type WorldMapProps = {
  /** ISO3 country code -> score/value to colour by. Missing codes stay uncoloured. */
  values: Record<string, number>;
  selectedCode: string;
  label: string;
  formatValue?: (value: number) => string;
};

const LOW_COLOR = [226, 238, 231] as const;
const HIGH_COLOR = [18, 101, 113] as const;

function colourFor(
  value: number | undefined,
  min: number,
  max: number,
): string {
  if (value === undefined || !Number.isFinite(value)) return "#dfe5e1";
  const range = max - min;
  const t = range === 0 ? 0.5 : Math.min(1, Math.max(0, (value - min) / range));
  const channel = (i: number) =>
    Math.round(LOW_COLOR[i] + (HIGH_COLOR[i] - LOW_COLOR[i]) * t);
  return `rgb(${channel(0)}, ${channel(1)}, ${channel(2)})`;
}

function countryFeatureCollection(): GeoJSON.FeatureCollection {
  return feature(
    topologyJson as never,
    (topologyJson as { objects: Record<string, unknown> }).objects
      .countries as never,
  ) as unknown as GeoJSON.FeatureCollection;
}

export default function WorldMap({
  values,
  selectedCode,
  label,
  formatValue,
}: WorldMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);

  const numericInfo = useMemo(() => {
    const numericToIso3: Record<string, string> = {};
    for (const [iso3, numeric] of Object.entries(ISO3_TO_NUMERIC)) {
      numericToIso3[String(Number(numeric))] = iso3;
    }
    const numericValues: Record<string, number> = {};
    for (const [iso3, value] of Object.entries(values)) {
      const numeric = ISO3_TO_NUMERIC[iso3];
      if (numeric !== undefined && Number.isFinite(value)) {
        numericValues[String(Number(numeric))] = value;
      }
    }
    const present = Object.values(values).filter(Number.isFinite);
    return {
      numericToIso3,
      numericValues,
      min: present.length ? Math.min(...present) : 0,
      max: present.length ? Math.max(...present) : 1,
      selectedNumeric:
        ISO3_TO_NUMERIC[selectedCode] !== undefined
          ? String(Number(ISO3_TO_NUMERIC[selectedCode]))
          : null,
    };
  }, [values, selectedCode]);

  // Initialise the map once and fit it to the country geometries.
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      scrollWheelZoom: false,
      worldCopyJump: true,
      minZoom: 2,
    }).setView([22, 10], 2);
    map.attributionControl.addAttribution(
      "Country boundaries: Natural Earth (world-atlas)",
    );
    const boundsLayer = L.geoJSON(countryFeatureCollection());
    map.fitBounds(boundsLayer.getBounds(), { padding: [8, 8] });
    mapRef.current = map;

    const resizeObserver = new ResizeObserver(() => map.invalidateSize());
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  // (Re)draw the choropleth whenever values/selection change.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const { numericToIso3, numericValues, min, max, selectedNumeric } =
      numericInfo;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const layer = L.geoJSON(countryFeatureCollection(), {
      style: (geoJsonFeature) => {
        const id = String(geoJsonFeature?.id ?? "");
        const isSelected = selectedNumeric !== null && id === selectedNumeric;
        return {
          color: isSelected ? "#c3653d" : "#ffffff",
          weight: isSelected ? 2 : 0.5,
          fillColor: colourFor(numericValues[id], min, max),
          fillOpacity: numericValues[id] === undefined ? 0.55 : 0.92,
        };
      },
      onEachFeature: (geoJsonFeature, featureLayer) => {
        const id = String(geoJsonFeature?.id ?? "");
        const name =
          (geoJsonFeature?.properties as { name?: string } | undefined)
            ?.name ?? "Unknown";
        const iso3 = numericToIso3[id] ?? null;
        const value = iso3 ? values[iso3] : undefined;
        const formatted =
          value === undefined
            ? "No data"
            : `${label}: ${(formatValue ?? ((v: number) => v.toFixed(1)))(value)}`;
        featureLayer.bindTooltip(`<strong>${name}</strong><br/>${formatted}`, {
          sticky: true,
        });
      },
    });

    layer.addTo(map);
    layerRef.current = layer;
  }, [numericInfo, values, label, formatValue]);

  return (
    <div
      ref={containerRef}
      className="world-map"
      role="img"
      aria-label={`World choropleth map of ${label}. Hover or tap a country for its value.`}
    />
  );
}
