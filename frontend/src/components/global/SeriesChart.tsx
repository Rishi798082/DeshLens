"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { SeriesPoint } from "@/lib/api/global";

type SeriesChartProps = {
  points: SeriesPoint[];
  focusCode: string;
  focusName: string;
  unit: string | null;
  indicatorName: string;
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
  focusCode,
  focusName,
  unit,
  indicatorName,
}: SeriesChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });

    const focusByYear = new Map<number, number>();
    const valuesByYear = new Map<number, number[]>();
    for (const point of points) {
      const value = Number(point.value);
      if (!Number.isFinite(value)) continue;
      if (!valuesByYear.has(point.year)) valuesByYear.set(point.year, []);
      valuesByYear.get(point.year)?.push(value);
      if (point.country_code === focusCode) focusByYear.set(point.year, value);
    }
    const years = [...valuesByYear.keys()].sort((a, b) => a - b);
    const focusData = years.map((year) => focusByYear.get(year) ?? null);
    const medianData = years.map((year) =>
      median(valuesByYear.get(year) ?? []),
    );

    chart.setOption({
      animation: false,
      grid: { left: 64, right: 24, top: 44, bottom: 36 },
      legend: {
        top: 0,
        textStyle: { color: "#42516a", fontSize: 12 },
      },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: string | number | null) =>
          value === null || value === undefined
            ? "No data"
            : `${value}`,
      },
      xAxis: {
        type: "category",
        data: years.map(String),
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: {
        type: "value",
        name: unit ?? "",
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      series: [
        {
          name: focusName,
          type: "line",
          data: focusData,
          connectNulls: false,
          symbol: "circle",
          symbolSize: 6,
          lineStyle: { color: "#c3653d", width: 2.5 },
          itemStyle: { color: "#c3653d" },
        },
        {
          name: "Median country",
          type: "line",
          data: medianData,
          connectNulls: false,
          symbol: "circle",
          symbolSize: 4,
          lineStyle: { color: "#527a78", width: 2, type: "dashed" },
          itemStyle: { color: "#527a78" },
        },
      ],
    });

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartElement.current);
    return () => {
      resizeObserver.disconnect();
      chart.dispose();
    };
  }, [points, focusCode, focusName, unit]);

  return (
    <div
      ref={chartElement}
      className="series-chart"
      role="img"
      aria-label={`Line chart of ${indicatorName} from ${points.length ? "2005" : ""} to 2024 for ${focusName} compared with the median country. Gaps are years with no reported data.`}
    />
  );
}
