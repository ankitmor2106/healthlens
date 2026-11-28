"use client";

import { useLocale, useTranslations } from "next-intl";
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis, type TooltipContentProps, type TooltipValueType } from "recharts";
import type { TrendSeries } from "@/lib/api/types";
import { formatDate } from "@/lib/format";

interface Datum {
  idx: number;
  label: string;
  value: number;
  original: string;
  unit: string;
  report: string;
  comparison: string;
}

function ChartTooltip({ active, payload }: TooltipContentProps<TooltipValueType, string | number>) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload as Datum;
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-foreground">{d.label}</p>
      <p className="mt-0.5 tabular-nums text-foreground">
        {d.value} {d.unit}
      </p>
      <p className="text-muted-foreground">{d.original}</p>
      <p className="max-w-48 truncate text-muted-foreground">{d.report}</p>
    </div>
  );
}

/** Single-series line chart (lazy-loaded). One axis, 2px line, ≥8px markers, recessive grid. */
export default function TrendChart({ series }: { series: TrendSeries }) {
  const locale = useLocale();
  const t = useTranslations("trends");
  const data: Datum[] = series.points.map((p, idx) => ({
    idx,
    label: formatDate(p.date, locale),
    value: p.value,
    original: `${p.original_value}${p.original_unit ? ` ${p.original_unit}` : ""}`,
    unit: series.unit,
    report: p.report_name,
    comparison: p.comparison,
  }));
  const first = series.points[0];
  const showBand = !series.reference_intervals_vary && first && (first.ref_low != null || first.ref_high != null);
  const values = series.points.map((p) => p.value);
  const refs = showBand ? [first.ref_low, first.ref_high].filter((v): v is number => v != null) : [];
  const lo = Math.min(...values, ...refs);
  const hi = Math.max(...values, ...refs);
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.15;
  const domain: [number, number] = [Math.max(0, Math.floor((lo - pad) * 10) / 10), Math.ceil((hi + pad) * 10) / 10];

  return (
    <div role="img" aria-label={t("chartLabel", { name: series.name, unit: series.unit })} className="h-64 w-full sm:h-72">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 12, right: 16, bottom: 4, left: 0 }}>
          <CartesianGrid stroke="var(--chart-grid)" strokeWidth={1} vertical={false} />
          {showBand ? (
            <ReferenceArea
              y1={first.ref_low ?? domain[0]}
              y2={first.ref_high ?? domain[1]}
              fill="var(--chart-band)"
              fillOpacity={1}
              stroke="none"
              ifOverflow="extendDomain"
            />
          ) : null}
          <XAxis
            dataKey="idx"
            type="number"
            domain={[0, Math.max(0, data.length - 1)]}
            ticks={data.map((d) => d.idx)}
            tickFormatter={(i: number) => data[i]?.label ?? ""}
            tick={{ fill: "var(--chart-axis)", fontSize: 12 }}
            tickLine={false}
            axisLine={{ stroke: "var(--chart-grid)" }}
            padding={{ left: 16, right: 16 }}
            interval="preserveStartEnd"
            minTickGap={24}
          />
          <YAxis
            domain={domain}
            tick={{ fill: "var(--chart-axis)", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            width={48}
            allowDecimals
          />
          <Tooltip content={ChartTooltip} cursor={{ stroke: "var(--chart-axis)", strokeWidth: 1 }} isAnimationActive={false} />
          <Line
            type="linear"
            dataKey="value"
            stroke="var(--chart-line)"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            dot={{ r: 4.5, fill: "var(--chart-line)", stroke: "var(--card)", strokeWidth: 2 }}
            activeDot={{ r: 6, fill: "var(--chart-line)", stroke: "var(--card)", strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
