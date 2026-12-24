"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { NationalSeriesPoint } from "@/lib/api/national";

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

type NationalSeriesChartProps = {
  points: NationalSeriesPoint[];
  names: string[];
  unit: string;
  fromYear: number;
  toYear: number;
};

function periodLabel(point: NationalSeriesPoint): string {
  if (point.granularity === "MULTI_YEAR") {
    return `${point.year}–${point.period_end_year} survey`;
  }
  if (point.granularity === "FISCAL_YEAR") {
    return `FY ${point.year}–${String(point.period_end_year).slice(2)}`;
  }
  return `${point.year}`;
}

export default function NationalSeriesChart({
  points,
  names,
  unit,
  fromYear,
  toYear,
}: NationalSeriesChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;
    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });

    const years: number[] = [];
    for (let y = fromYear; y <= toYear; y += 1) years.push(y);

    const byStateYear = new Map<string, Map<number, NationalSeriesPoint>>();
    for (const point of points) {
      if (!byStateYear.has(point.state_name)) {
        byStateYear.set(point.state_name, new Map());
      }
      byStateYear.get(point.state_name)!.set(point.year, point);
    }

    const series = names
      .filter((name) => byStateYear.has(name))
      .map((name, index) => ({
        name,
        type: "line" as const,
        smooth: false,
        connectNulls: false,
        symbolSize: 7,
        lineStyle: { width: 2 },
        itemStyle: { color: PALETTE[index % PALETTE.length] },
        data: years.map((year) => {
          const point = byStateYear.get(name)?.get(year);
          return point
            ? {
                value: Number(point.value),
                periodLabel: periodLabel(point),
                quality: point.quality,
                source: point.source_release ?? point.source_title ?? "",
              }
            : null;
        }),
      }));

    chart.setOption({
      animation: false,
      tooltip: {
        trigger: "axis",
        formatter: (params: unknown) => {
          const items = params as Array<{
            seriesName: string;
            dataIndex?: number;
            data: {
              value: number | null;
              periodLabel?: string;
              quality?: string;
              source?: string;
            } | null;
          }>;
          const year = items[0]
            ? years[items[0].dataIndex ?? 0]
            : "";
          const lines = items.map((item) => {
            const data = item.data;
            if (!data || data.value === null) {
              return `${item.seriesName}: no data`;
            }
            return (
              `${item.seriesName}: <strong>${data.value}</strong> ` +
              `${unit}${data.periodLabel ? ` · ${data.periodLabel}` : ""}` +
              `${data.source ? `<br/><span style="opacity:.75">${data.source}</span>` : ""}`
            );
          });
          return `<strong>${year}</strong><br/>${lines.join("<br/>")}`;
        },
      },
      legend: { type: "scroll", bottom: 0 },
      grid: { left: 56, right: 16, top: 24, bottom: 44 },
      xAxis: {
        type: "category",
        data: years.map(String),
        boundaryGap: false,
      },
      yAxis: {
        type: "value",
        axisLabel: { formatter: "{value}" },
        splitLine: { lineStyle: { color: "#e7ece9" } },
      },
      series,
    });

    const resize = () => chart.resize();
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("resize", resize);
      chart.dispose();
    };
  }, [points, names, unit, fromYear, toYear]);

  return (
    <div
      ref={chartElement}
      className="series-chart"
      role="img"
      aria-label={`Annual values chart for ${names.join(", ")}. Missing years are shown as gaps.`}
    />
  );
}
