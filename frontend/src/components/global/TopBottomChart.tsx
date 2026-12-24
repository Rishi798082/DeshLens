"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

export type LeaderEntry = {
  name: string;
  code: string;
  score: number;
  rank: number;
  coverage: number;
};

type TopBottomChartProps = {
  topEntries: LeaderEntry[];
  bottomEntries: LeaderEntry[];
  domainLabel: string;
  year: number;
  selectedCode: string;
  totalScored: number;
};

const TOP_COLOR = "#527a78";
const BOTTOM_COLOR = "#b5495b";

function buildOption(
  entries: LeaderEntry[],
  baseColor: string,
  selectedCode: string,
  totalScored: number,
  domainLabel: string,
  year: number,
) {
  // ECharts draws the first category at the bottom, so reverse to put
  // the first entry (best for top, worst for bottom) at the top.
  const ordered = [...entries].reverse();
  return {
    animation: false,
    grid: { left: 150, right: 52, top: 10, bottom: 28 },
    tooltip: {
      trigger: "item" as const,
      formatter: (params: { data?: LeaderEntry }) =>
        params.data
          ? `<strong>${params.data.name}</strong> (${params.data.code})<br/>` +
            `${domainLabel} score: ${params.data.score.toFixed(2)} / 10<br/>` +
            `Rank #${params.data.rank} of ${totalScored} scored · ${year}<br/>` +
            `Weighted coverage: ${params.data.coverage.toFixed(0)}%`
          : "",
    },
    xAxis: {
      type: "value" as const,
      min: 0,
      max: 10,
      name: "Score (0-10)",
      nameTextStyle: { color: "#66758c", fontSize: 11 },
      axisLabel: { color: "#42516a", fontSize: 11 },
      axisLine: { lineStyle: { color: "#cbd5e1" } },
      splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" as const } },
    },
    yAxis: {
      type: "category" as const,
      data: ordered.map((entry) => entry.name),
      axisLabel: {
        color: "#42516a",
        fontSize: 11,
        formatter: (value: string) => {
          const entry = ordered.find((e) => e.name === value);
          return entry && entry.code === selectedCode ? `● ${value}` : value;
        },
      },
      axisLine: { lineStyle: { color: "#cbd5e1" } },
      axisTick: { show: false },
    },
    series: [
      {
        name: domainLabel,
        type: "bar" as const,
        data: ordered.map((entry) => ({
          ...entry,
          value: entry.score,
          itemStyle: {
            color: baseColor,
            borderRadius: [0, 4, 4, 0] as [number, number, number, number],
            ...(entry.code === selectedCode
              ? { borderColor: "#1d4e89", borderWidth: 2 }
              : {}),
          },
        })),
        label: {
          show: true,
          position: "right" as const,
          color: "#42516a",
          fontSize: 11,
          formatter: (params: { value: number }) =>
            Number(params.value).toFixed(1),
        },
        barMaxWidth: 16,
      },
    ],
  };
}

export default function TopBottomChart({
  topEntries,
  bottomEntries,
  domainLabel,
  year,
  selectedCode,
  totalScored,
}: TopBottomChartProps) {
  const topRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const charts: echarts.ECharts[] = [];
    const observers: ResizeObserver[] = [];
    const init = (
      ref: React.RefObject<HTMLDivElement | null>,
      entries: LeaderEntry[],
      color: string,
    ) => {
      if (!ref.current || !entries.length) return;
      const chart = echarts.init(ref.current, undefined, {
        renderer: "canvas",
      });
      chart.setOption(
        buildOption(entries, color, selectedCode, totalScored, domainLabel, year),
      );
      charts.push(chart);
      const observer = new ResizeObserver(() => chart.resize());
      observer.observe(ref.current);
      observers.push(observer);
    };

    init(topRef, topEntries, TOP_COLOR);
    init(bottomRef, bottomEntries, BOTTOM_COLOR);

    return () => {
      observers.forEach((observer) => observer.disconnect());
      charts.forEach((chart) => chart.dispose());
    };
  }, [
    topEntries,
    bottomEntries,
    domainLabel,
    year,
    selectedCode,
    totalScored,
  ]);

  return (
    <div className="leader-grid">
      <div className="leader-panel">
        <h3>Top 10 — highest {domainLabel.toLowerCase()}</h3>
        <div
          ref={topRef}
          className="leader-chart"
          role="img"
          aria-label={`Horizontal bar chart of the top 10 countries by ${domainLabel} in ${year}. Bars use a consistent 0 to 10 scale; hover for score, rank, and coverage.`}
        />
      </div>
      <div className="leader-panel">
        <h3>Bottom 10 — lowest {domainLabel.toLowerCase()}</h3>
        <div
          ref={bottomRef}
          className="leader-chart"
          role="img"
          aria-label={`Horizontal bar chart of the bottom 10 countries by ${domainLabel} in ${year}. Bars use a consistent 0 to 10 scale; hover for score, rank, and coverage.`}
        />
      </div>
    </div>
  );
}
