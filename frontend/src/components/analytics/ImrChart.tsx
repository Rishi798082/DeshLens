"use client";

import * as echarts from "echarts";
import { useEffect, useRef } from "react";

import type { ImrObservation } from "@/lib/api/analytics";

type ImrChartProps = {
  observations: ImrObservation[];
  selectedGeography: string;
};

export default function ImrChart({
  observations,
  selectedGeography,
}: ImrChartProps) {
  const chartElement = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!chartElement.current) return;

    const chart = echarts.init(chartElement.current, undefined, {
      renderer: "canvas",
    });
    const numericObservations = observations.filter(
      (observation) => observation.value !== null,
    );

    chart.setOption({
      animation: false,
      grid: { left: 48, right: 20, top: 28, bottom: 72 },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: string | number) => `${value}`,
      },
      xAxis: {
        type: "category",
        data: numericObservations.map((observation) => observation.geography_name),
        axisLabel: {
          interval: 0,
          rotate: 38,
          color: "#42516a",
          fontSize: 11,
        },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
      },
      yAxis: {
        type: "value",
        name: numericObservations[0]?.unit ?? "IMR",
        nameTextStyle: { color: "#66758c", fontSize: 11 },
        axisLabel: { color: "#66758c" },
        splitLine: { lineStyle: { color: "#e8edf3", type: "dashed" } },
      },
      series: [
        {
          name: "Infant Mortality Rate",
          type: "bar",
          data: numericObservations.map((observation) => ({
            value: Number(observation.value),
            itemStyle: {
              color:
                observation.geography_name === selectedGeography
                  ? "#c3653d"
                  : "#527a78",
              borderRadius: [4, 4, 0, 0],
            },
          })),
          barMaxWidth: 26,
        },
      ],
    });

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartElement.current);
    return () => {
      resizeObserver.disconnect();
      chart.dispose();
    };
  }, [observations, selectedGeography]);

  return (
    <div
      ref={chartElement}
      className="imr-chart"
      role="img"
      aria-label={`Bar chart comparing Infant Mortality Rate for ${observations.length} available state and union territory records. Lower IMR is better. Null-valued observations are shown in the table but have no bar.`}
    />
  );
}
