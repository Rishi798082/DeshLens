"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { ImrObservation } from "@/lib/api/analytics";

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

type NationalTrendChartProps = {
  points: ImrObservation[];
  names: string[];
  unit: string;
};

export default function NationalTrendChart({
  points,
  names,
  unit,
}: NationalTrendChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });

    const byNameYear = new Map<string, Map<number, number>>();
    const yearSet = new Set<number>();
    for (const point of points) {
      if (point.value === null) continue;
      const year = Number(point.period_start.slice(0, 4));
      if (!Number.isFinite(year)) continue;
      yearSet.add(year);
      if (!byNameYear.has(point.geography_name)) {
        byNameYear.set(point.geography_name, new Map());
      }
      byNameYear.get(point.geography_name)?.set(year, Number(point.value));
    }
    const years = [...yearSet].sort((a, b) => a - b);

    chart.setOption({
      animation: false,
      grid: { left: 56, right: 24, top: 44, bottom: 36 },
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
        name: unit,
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      series: names.map((name, index) => ({
        name,
        type: "line" as const,
        data: years.map((year) => byNameYear.get(name)?.get(year) ?? null),
        connectNulls: false,
        symbol: "circle",
        symbolSize: index === 0 ? 6 : 4,
        lineStyle: {
          color: PALETTE[index % PALETTE.length],
          width: index === 0 ? 2.6 : 1.8,
        },
        itemStyle: { color: PALETTE[index % PALETTE.length] },
      })),
    });

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartElement.current);
    return () => {
      resizeObserver.disconnect();
      chart.dispose();
    };
  }, [points, names, unit]);

  return (
    <div
      ref={chartElement}
      className="series-chart"
      role="img"
      aria-label={`Line chart of annual Infant Mortality Rate trends for ${names.length} selected States/UTs. Gaps are years with no reported data.`}
    />
  );
}
