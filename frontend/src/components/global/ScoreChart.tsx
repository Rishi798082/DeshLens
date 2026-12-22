"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

export type ScoreChartEntry = {
  name: string;
  code: string;
  overall: number;
  coverage: number;
};

type ScoreChartProps = {
  entries: ScoreChartEntry[];
  selectedCode: string;
};

export default function ScoreChart({ entries, selectedCode }: ScoreChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });
    const ordered = [...entries].reverse();

    chart.setOption({
      animation: false,
      grid: { left: 118, right: 72, top: 16, bottom: 28 },
      tooltip: {
        trigger: "item",
        formatter: (params: { data?: ScoreChartEntry }) =>
          params.data
            ? `<strong>${params.data.name}</strong><br/>Overall score: ${params.data.overall.toFixed(2)} / 10<br/>Weighted coverage: ${params.data.coverage.toFixed(0)}%`
            : "",
      },
      xAxis: {
        type: "value",
        min: 0,
        max: 10,
        name: "Overall score (0-10)",
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#42516a", fontSize: 11 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      yAxis: {
        type: "category",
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
          name: "Overall score",
          type: "bar",
          data: ordered.map((entry) => ({
            ...entry,
            value: entry.overall,
            itemStyle: {
              color:
                entry.code === selectedCode ? "#c3653d" : "#527a78",
              borderRadius: [0, 4, 4, 0],
            },
          })),
          label: {
            show: true,
            position: "right",
            color: "#42516a",
            fontSize: 11,
            formatter: (params: { value: number }) =>
              Number(params.value).toFixed(1),
          },
          barMaxWidth: 18,
        },
      ],
    });

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartElement.current);
    return () => {
      resizeObserver.disconnect();
      chart.dispose();
    };
  }, [entries, selectedCode]);

  return (
    <div
      ref={chartElement}
      className="score-chart"
      role="img"
      aria-label={`Horizontal bar chart of overall scores for ${entries.length} countries. Higher is better within the selected year; coverage is shown in tooltips.`}
    />
  );
}
