"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { CountryScoreHistory } from "@/lib/api/global";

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

type ScoreHistoryChartProps = {
  countries: CountryScoreHistory[];
  domainLabel: string;
};

export default function ScoreHistoryChart({
  countries,
  domainLabel,
}: ScoreHistoryChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });

    const years =
      countries[0]?.points.map((point) => point.year) ?? [];

    chart.setOption({
      animation: false,
      grid: { left: 52, right: 24, top: 44, bottom: 36 },
      legend: {
        top: 0,
        type: "scroll",
        textStyle: { color: "#42516a", fontSize: 12 },
      },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: string | number | null) =>
          value === null || value === undefined
            ? "No score that year"
            : Number(value).toFixed(2),
      },
      xAxis: {
        type: "category",
        data: years.map(String),
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: 10,
        name: "Score (0-10)",
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      series: countries.map((country, index) => ({
        name: country.country_name,
        type: "line" as const,
        data: country.points.map((point) =>
          point.score === null ? null : Number(point.score),
        ),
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
  }, [countries]);

  return (
    <div
      ref={chartElement}
      className="series-chart"
      role="img"
      aria-label={`Line chart of ${domainLabel} performance scores over time for ${countries.length} selected countries. Each year is scored against that year's country set. Gaps mean no score was calculable.`}
    />
  );
}
