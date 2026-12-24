"use client";

import * as L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

export type IndiaMapScoreExtra = {
  overall: number | null;
  domains: Array<{ name: string; score: number | null }>;
  latestYear: number | null;
  rank: number | null;
  coverage: number;
};

export type IndiaMapProps = {
  /** Database State/UT name -> displayed value (actual or score, per mode). */
  values: Record<string, number>;
  /** Database State/UT name -> actual IMR (for tooltip). */
  actualValues: Record<string, number>;
  /** Database State/UT name -> normalised score (for tooltip). */
  scores: Record<string, number | null>;
  /** Database State/UT name -> rank among States/UTs (1 = lowest IMR). */
  ranks: Record<string, number | null>;
  stateNames: string[];
  selectedName: string;
  compareNames: string[];
  unit: string;
  /** Optional multi-domain score extras for richer tooltips. */
  tooltipExtras?: Record<string, IndiaMapScoreExtra>;
};

const LOW_COLOR = [226, 238, 231] as const;
const HIGH_COLOR = [18, 101, 113] as const;

// Database (seeded geography) name -> GeoJSON STNAME_SH name where they differ.
const DB_TO_GEO: Record<string, string> = {
  "Andaman & Nicobar Islands": "Andaman & Nicobar",
  "NCT of Delhi": "Delhi",
};
const GEO_TO_DB: Record<string, string> = {
  "Andaman & Nicobar": "Andaman & Nicobar Islands",
  Delhi: "NCT of Delhi",
};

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

export default function IndiaMap({
  values,
  actualValues,
  scores,
  ranks,
  stateNames,
  selectedName,
  compareNames,
  unit,
  tooltipExtras,
}: IndiaMapProps) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);
  const [geojson, setGeojson] = useState<GeoJSON.FeatureCollection | null>(
    null,
  );
  const propsRef = useRef({
    actualValues,
    scores,
    ranks,
    stateNames,
    selectedName,
    compareNames,
    unit,
    tooltipExtras,
  });
  useEffect(() => {
    propsRef.current = {
      actualValues,
      scores,
      ranks,
      stateNames,
      selectedName,
      compareNames,
      unit,
      tooltipExtras,
    };
  });

  useEffect(() => {
    let cancelled = false;
    fetch("/india-states.geojson")
      .then((response) => response.json())
      .then((data: GeoJSON.FeatureCollection) => {
        if (!cancelled) setGeojson(data);
      })
      .catch(() => {
        if (!cancelled) setGeojson(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const geoValues = useMemo(() => {
    const byGeoName: Record<string, number> = {};
    for (const [dbName, value] of Object.entries(values)) {
      byGeoName[DB_TO_GEO[dbName] ?? dbName] = value;
    }
    const present = Object.values(values).filter(Number.isFinite);
    return {
      byGeoName,
      min: present.length ? Math.min(...present) : 0,
      max: present.length ? Math.max(...present) : 1,
      selectedGeo: DB_TO_GEO[selectedName] ?? selectedName,
      compareGeo: new Set(
        compareNames.map((name) => DB_TO_GEO[name] ?? name),
      ),
    };
  }, [values, selectedName, compareNames]);

  // Initialise map once GeoJSON has loaded.
  useEffect(() => {
    if (!geojson || !containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      scrollWheelZoom: false,
      minZoom: 3,
    }).setView([21, 78], 4);
    map.attributionControl.addAttribution(
      "State boundaries: India-States GeoJSON (MIT, atul-mane01/India-Coordinates)",
    );
    map.fitBounds(L.geoJSON(geojson).getBounds(), { padding: [8, 8] });
    mapRef.current = map;

    const resizeObserver = new ResizeObserver(() => map.invalidateSize());
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, [geojson]);

  // (Re)draw the choropleth whenever values/selection change.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !geojson) return;
    const { byGeoName, min, max, selectedGeo, compareGeo } = geoValues;
    const {
      actualValues: currentActual,
      scores: currentScores,
      ranks: currentRanks,
      stateNames: currentStateNames,
      unit: currentUnit,
      tooltipExtras: currentExtras,
    } = propsRef.current;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const layer = L.geoJSON(geojson, {
      style: (geoJsonFeature) => {
        const geoName =
          (geoJsonFeature?.properties as { name?: string } | undefined)
            ?.name ?? "";
        const isSelected = geoName === selectedGeo;
        const inCompare = compareGeo.has(geoName);
        return {
          color: isSelected
            ? "#c3653d"
            : inCompare
              ? "#4472c4"
              : "#ffffff",
          weight: isSelected ? 2.5 : inCompare ? 1.6 : 0.7,
          fillColor: colourFor(byGeoName[geoName], min, max),
          fillOpacity: byGeoName[geoName] === undefined ? 0.55 : 0.92,
        };
      },
      onEachFeature: (geoJsonFeature, featureLayer) => {
        const geoName =
          (geoJsonFeature?.properties as { name?: string } | undefined)
            ?.name ?? "Unknown";
        const dbName =
          GEO_TO_DB[geoName] ??
          (currentStateNames.includes(geoName) ? geoName : geoName);
        const actual = currentActual[dbName];
        const score = currentScores[dbName];
        const rank = currentRanks[dbName];
        const lines = [`<strong>${dbName}</strong>`];
        const extra = currentExtras?.[dbName];
        if (extra) {
          lines.push(
            extra.overall !== null
              ? `Overall score: <strong>${extra.overall.toFixed(1)} / 10</strong>` +
                  (extra.rank !== null
                    ? ` &nbsp;(Rank #${extra.rank} of ${currentStateNames.length} States/UTs)`
                    : "")
              : "Overall score: not scored (thin data)",
          );
          const scored = extra.domains.filter((d) => d.score !== null);
          if (scored.length) {
            lines.push(
              scored
                .map(
                  (d) =>
                    `${d.name}: <strong>${(d.score as number).toFixed(1)}</strong>`,
                )
                .join(" · "),
            );
          }
          if (extra.latestYear !== null) {
            lines.push(
              `Latest reporting year: <strong>${extra.latestYear}</strong> · Data coverage ${extra.coverage.toFixed(0)}%`,
            );
          }
        } else if (actual === undefined) {
          lines.push("No IMR data for the selected year.");
        } else {
          lines.push(
            `IMR: <strong>${actual.toLocaleString("en-IN", { maximumFractionDigits: 2 })} ${currentUnit}</strong>` +
              (rank !== null && rank !== undefined
                ? ` &nbsp;(Rank #${rank} of ${currentStateNames.length} States/UTs)`
                : ""),
          );
          if (score !== null && score !== undefined) {
            lines.push(`Performance score: <strong>${score.toFixed(1)} / 10</strong>`);
          }
        }
        lines.push("<em>Click to focus · Shift+click to compare</em>");
        featureLayer.bindTooltip(lines.join("<br/>"), {
          sticky: true,
          className: "country-tooltip",
        });
        featureLayer.on("click", (event: L.LeafletMouseEvent) => {
          const original = event.originalEvent as MouseEvent;
          const params = new URLSearchParams(window.location.search);
          if (original.shiftKey || original.metaKey || original.ctrlKey) {
            const current = (params.get("compare") ?? "")
              .split(",")
              .map((c) => c.trim())
              .filter(Boolean);
            const toggled = current.includes(dbName)
              ? current.filter((c) => c !== dbName)
              : [...current, dbName];
            if (toggled.length)
              params.set("compare", toggled.map(encodeURIComponent).join(","));
            else params.delete("compare");
            // URLSearchParams decodes %2C back to commas in values; the page
            // parser splits on commas, and encoded names survive decoding.
          } else {
            params.set("geography", dbName);
          }
          router.push(`${window.location.pathname}?${params.toString()}`, {
            scroll: false,
          });
        });
      },
    });

    layer.addTo(map);
    layerRef.current = layer;
  }, [geojson, geoValues, router]);

  return (
    <div
      ref={containerRef}
      className="india-map"
      role="img"
      aria-label="Interactive India map of States and Union Territories coloured by the selected indicator. Click a State or UT to focus it; Shift+click toggles comparison. Hover for IMR, score, and rank."
    />
  );
}
