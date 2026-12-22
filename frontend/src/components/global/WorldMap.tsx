"use client";

import * as L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef } from "react";
import { feature } from "topojson-client";

import { ISO3_TO_NUMERIC } from "@/lib/api/isoNumeric";

import topologyJson from "world-atlas/countries-110m.json";

export type CountryMapSummary = {
  overall: number | null;
  rank: number | null;
  latestYear: number | null;
  domains: Record<string, number | null>;
};

export type WorldMapProps = {
  /** ISO3 country code -> score/value to colour by. Missing codes stay uncoloured. */
  values: Record<string, number>;
  /** ISO3 -> tooltip summary (overall, rank, latest year, domain scores). */
  summaries: Record<string, CountryMapSummary>;
  selectedCode: string;
  compareCodes: string[];
};

const LOW_COLOR = [226, 238, 231] as const;
const HIGH_COLOR = [18, 101, 113] as const;
const COMPARE_COLOR = "#4472c4";
const SELECTED_COLOR = "#c3653d";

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

function tooltipHtml(
  name: string,
  summary: CountryMapSummary | undefined,
): string {
  const lines = [`<strong>${name}</strong>`];
  if (!summary || summary.overall === null) {
    lines.push("No score available for the selected year.");
    return lines.join("<br/>");
  }
  lines.push(
    `Overall score: <strong>${summary.overall.toFixed(2)} / 10</strong>` +
      (summary.rank !== null ? ` &nbsp;(Rank #${summary.rank})` : ""),
  );
  if (summary.latestYear !== null) {
    lines.push(`Latest reporting year: ${summary.latestYear}`);
  }
  const domainLines = Object.entries(summary.domains)
    .filter(([, score]) => score !== null)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(
      ([domain, score]) =>
        `${domain}: <strong>${(score as number).toFixed(1)}</strong>`,
    );
  if (domainLines.length) {
    lines.push("<br/>", ...domainLines);
  }
  lines.push("<br/><em>Click to focus · Shift+click to compare</em>");
  return lines.join("<br/>");
}

export default function WorldMap({
  values,
  summaries,
  selectedCode,
  compareCodes,
}: WorldMapProps) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);
  const propsRef = useRef({ values, summaries, selectedCode, compareCodes });
  useEffect(() => {
    propsRef.current = { values, summaries, selectedCode, compareCodes };
  });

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
      compareNumerics: new Set(
        compareCodes
          .map((code) => ISO3_TO_NUMERIC[code])
          .filter((numeric) => numeric !== undefined)
          .map((numeric) => String(Number(numeric))),
      ),
    };
  }, [values, selectedCode, compareCodes]);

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
    const { numericToIso3, numericValues, min, max, selectedNumeric, compareNumerics } =
      numericInfo;
    const { summaries: currentSummaries, compareCodes: currentCompare } =
      propsRef.current;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const layer = L.geoJSON(countryFeatureCollection(), {
      style: (geoJsonFeature) => {
        const id = String(geoJsonFeature?.id ?? "");
        const isSelected = selectedNumeric !== null && id === selectedNumeric;
        const inCompare = compareNumerics.has(id);
        return {
          color: isSelected
            ? SELECTED_COLOR
            : inCompare
              ? COMPARE_COLOR
              : "#ffffff",
          weight: isSelected ? 2.5 : inCompare ? 1.6 : 0.5,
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
        const summary = iso3 ? currentSummaries[iso3] : undefined;
        featureLayer.bindTooltip(tooltipHtml(name, summary), {
          sticky: true,
          className: "country-tooltip",
        });
        featureLayer.on("click", (event: L.LeafletMouseEvent) => {
          if (!iso3) return;
          const original = event.originalEvent as MouseEvent;
          const params = new URLSearchParams(window.location.search);
          if (original.shiftKey || original.metaKey || original.ctrlKey) {
            const current = (params.get("compare") ?? "")
              .split(",")
              .map((c) => c.trim().toUpperCase())
              .filter(Boolean);
            const toggled = current.includes(iso3)
              ? current.filter((c) => c !== iso3)
              : [...current, iso3];
            if (toggled.length) params.set("compare", toggled.join(","));
            else params.delete("compare");
          } else {
            params.set("country", iso3);
          }
          router.push(`${window.location.pathname}?${params.toString()}`, {
            scroll: false,
          });
        });
      },
    });

    // currentCompare is read via propsRef inside handlers; referenced here to
    // keep the draw effect reactive to compare-set changes.
    void currentCompare;
    layer.addTo(map);
    layerRef.current = layer;
  }, [numericInfo, router]);

  return (
    <div
      ref={containerRef}
      className="world-map"
      role="img"
      aria-label="Interactive world choropleth map. Click a country to focus it; Shift+click toggles it in the comparison set. Hover for its overall score, rank, latest reporting year, and domain scores."
    />
  );
}
