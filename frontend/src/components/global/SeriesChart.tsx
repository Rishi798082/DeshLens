"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { SeriesPoint } from "@/lib/api/global";

export type SeriesMode = "actual" | "scores";

const PALETTE = [
  "#c3653d",
  "#527a78",
  "#4472c4",
  "#8a6d3b",
  "#6b4fa1",
  "#2e7d6b",
  "#b5495b",
  "#5b7a99",
];

type SeriesLine = {
  name: string;
  type: "line";
  data: (number | null)[];
  connectNulls: boolean;
  symbol: string;
  symbolSize: number;
  lineStyle: { color: string; width: number; type?: "dashed" };
  itemStyle: { color: string };
};

type SeriesChartProps = {
  points: SeriesPoint[];
  compareCodes: string[];
  unit: string | null;
  indicatorName: string;
  direction: string;
  mode: SeriesMode;
};

function median(values: number[]): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : ((sorted[middle - 1] ?? 0) + (sorted[middle] ?? 0)) / 2;
}

export default function SeriesChart({
  points,
  compareCodes,
  unit,
  indicatorName,
  direction,
  mode,
}: SeriesChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });

    const nameByCode = new Map<string, string>();
    const valueByCodeYear = new Map<string, Map<number, number>>();
    const valuesByYear = new Map<number, number[]>();
    for (const point of points) {
      const value = Number(point.value);
      if (!Number.isFinite(value)) continue;
      nameByCode.set(point.country_code, point.country_name);
      if (!valueByCodeYear.has(point.country_code)) {
        valueByCodeYear.set(point.country_code, new Map());
      }
      valueByCodeYear.get(point.country_code)?.set(point.year, value);
      if (!valuesByYear.has(point.year)) valuesByYear.set(point.year, []);
      valuesByYear.get(point.year)?.push(value);
    }
    const years = [...valuesByYear.keys()].sort((a, b) => a - b);

    const toDisplay = (code: string, year: number): number | null => {
      const raw = valueByCodeYear.get(code)?.get(year);
      if (raw === undefined) return null;
      if (mode === "actual") return raw;
      const pool = valuesByYear.get(year) ?? [];
      if (pool.length < 2) return null;
      const low = Math.min(...pool);
      const high = Math.max(...pool);
      if (high === low) return null;
      return direction === "LOWER_IS_BETTER"
        ? ((high - raw) / (high - low)) * 10
        : ((raw - low) / (high - low)) * 10;
    };

    const series: SeriesLine[] = compareCodes.map((code, index) => ({
      name: nameByCode.get(code) ?? code,
      type: "line" as const,
      data: years.map((year) => toDisplay(code, year)),
      connectNulls: false,
      symbol: "circle",
      symbolSize: index === 0 ? 6 : 4,
      lineStyle: {
        color: PALETTE[index % PALETTE.length],
        width: index === 0 ? 2.6 : 1.8,
      },
      itemStyle: { color: PALETTE[index % PALETTE.length] },
    }));

    if (mode === "actual") {
      series.push({
        name: "Median country",
        type: "line" as const,
        data: years.map((year) => median(valuesByYear.get(year) ?? [])),
        connectNulls: false,
        symbol: "circle",
        symbolSize: 4,
        lineStyle: { color: "#94a3b8", width: 2, type: "dashed" as const },
        itemStyle: { color: "#94a3b8" },
      });
    }

    chart.setOption({
      animation: false,
      grid: { left: 64, right: 24, top: 44, bottom: 36 },
      legend: {
        top: 0,
        type: "scroll",
        textStyle: { color: "#42516a", fontSize: 12 },
      },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: string | number | null) =>
          value === null || value === undefined ? "No data" : `${value}`,
      },
      xAxis: {
        type: "category",
        data: years.map(String),
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: {
        type: "value",
        name: mode === "scores" ? "Indicator score (0-10)" : (unit ?? ""),
        min: mode === "scores" ? 0 : undefined,
        max: mode === "scores" ? 10 : undefined,
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      series,
    });

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartElement.current);
    return () => {
      resizeObserver.disconnect();
      chart.dispose();
    };
  }, [points, compareCodes, unit, direction, mode]);

  return (
    <div
      ref={chartElement}
      className="series-chart"
      role="img"
      aria-label={`Line chart of ${indicatorName} (${mode === "scores" ? "normalised indicator scores" : "actual values"}) for ${compareCodes.length} selected countries. Gaps are years with no reported data.`}
    />
  );
}
