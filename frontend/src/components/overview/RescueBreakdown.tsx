import { AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatInr } from "@/api/client";
import type { MetricsOut } from "@/api/types";
import { ShieldCheckIcon } from "@/components/icons/shield-check";

interface RescueBreakdownProps {
  metrics: MetricsOut | null;
}

export function RescueBreakdown({ metrics }: RescueBreakdownProps) {
  const total = Math.max(metrics?.total_ndrs ?? 0, 1);
  const chartData = [
    {
      label: "Rescued",
      count: metrics?.rescued_count ?? 0,
      fill: "var(--status-emerald)",
      dotClass: "bg-[var(--status-emerald)]",
    },
    {
      label: "Open",
      count: metrics?.open_count ?? 0,
      fill: "#d4d7de",
      dotClass: "bg-[#d4d7de]",
    },
    {
      label: "Escalated",
      count: metrics?.escalated_count ?? 0,
      fill: "var(--status-amber)",
      dotClass: "bg-[var(--status-amber)]",
    },
    {
      label: "RTO",
      count: metrics?.rto_count ?? 0,
      fill: "var(--status-red)",
      dotClass: "bg-[var(--status-red)]",
    },
    {
      label: "Opted out",
      count: metrics?.opted_out_count ?? 0,
      fill: "var(--paper-border-strong)",
      dotClass: "bg-[var(--paper-border-strong)]",
    },
  ];

  const credit = metrics?.llm_credit_status;
  const failoverActive = Boolean(credit?.primary_credit_exhausted);

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {/* Main 2/3 Outcome Bar Chart (Recharts + Category Bar summary) */}
      <section className="silver-rim flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-5 lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold text-[var(--ink-primary)]">
              Shipment outcome breakdown
            </h2>
            <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
              Live status counts across {metrics?.total_ndrs ?? 0} tracked shipments
            </p>
          </div>
          <span className="font-tech rounded-md border border-[var(--border-hairline)] bg-[var(--paper-wash)] px-2.5 py-1 text-[12px] text-[var(--ink-secondary)]">
            Target RTO &lt; 24%
          </span>
        </div>

        <div className="mt-4 h-[210px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
              <CartesianGrid
                vertical={false}
                stroke="var(--border-hairline)"
                strokeDasharray="3 3"
              />
              <XAxis
                dataKey="label"
                axisLine={false}
                tickLine={false}
                tick={{ fill: "var(--ink-muted)", fontSize: 12 }}
              />
              <YAxis
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
                tick={{ fill: "var(--ink-low)", fontSize: 12 }}
              />
              <RechartsTooltip
                cursor={{ fill: "var(--bg-hover)" }}
                contentStyle={{
                  backgroundColor: "var(--popover)",
                  border: "1px solid var(--border-hairline)",
                  borderRadius: "10px",
                  fontSize: "13px",
                  color: "var(--ink-primary)",
                }}
                formatter={(val) => [`${String(val ?? 0)} shipments`, "Count"]}
              />
              <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={44}>
                {chartData.map((entry) => (
                  <Cell key={entry.label} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Tremor-style Category Bar summary strip */}
        <div className="mt-4 border-t border-[var(--border-hairline)] pt-4">
          <div className="flex h-2 w-full overflow-hidden rounded-full bg-[var(--bg-hover)]">
            {(metrics?.total_ndrs ?? 0) === 0 ? (
              <div className="h-full w-full bg-[var(--border-hairline)]" />
            ) : (
              chartData.map((seg) =>
                seg.count > 0 ? (
                  <div
                    key={seg.label}
                    className={`${seg.dotClass} transition-[width] duration-300`}
                    style={{ width: `${(seg.count / total) * 100}%` }}
                    title={`${seg.label}: ${seg.count}`}
                  />
                ) : null,
              )
            )}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5">
            {chartData.map((seg) => (
              <div key={seg.label} className="flex items-center gap-1.5 text-[12px]">
                <span aria-hidden="true" className={`size-2 rounded-full ${seg.dotClass}`} />
                <span className="text-[var(--ink-muted)]">{seg.label}</span>
                <span className="font-tech font-semibold text-[var(--ink-primary)]">
                  {seg.count}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Narrower 1/3 LLM Credit Shield Card */}
      <section className="silver-rim flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheckIcon
              size={18}
              active={!failoverActive}
              className="text-[var(--ink-primary)]"
            />
            <h2 className="text-[15px] font-semibold text-[var(--ink-primary)]">
              LLM Credit Shield
            </h2>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--paper-wash)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--ink-secondary)]">
            <span
              aria-hidden="true"
              className={`size-1.5 rounded-full ${
                failoverActive || credit?.sim_budget_tripped
                  ? "bg-[var(--status-amber)]"
                  : "bg-[var(--status-emerald)]"
              }`}
            />
            {failoverActive ? "Failover" : "Primary"}
          </span>
        </div>

        <dl className="mt-5 space-y-3 text-[13px]">
          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-1.5 text-[var(--ink-muted)]">
              <Cpu className="size-3.5" aria-hidden="true" />
              Active pool
            </dt>
            <dd translate="no" className="font-tech font-medium text-[var(--ink-primary)]">
              {credit?.active_provider ?? "—"}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-[var(--ink-muted)]">Failover chain</dt>
            <dd translate="no" className="font-tech text-[var(--ink-secondary)]">
              {credit ? `${credit.primary_provider} → ${credit.fallback_provider ?? "none"}` : "—"}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-[var(--ink-muted)]">Total LLM spend</dt>
            <dd className="font-tech font-medium text-[var(--ink-primary)]">
              {formatInr(metrics?.est_llm_cost_inr ?? 0)}
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-[var(--ink-muted)]">Daily caps</dt>
            <dd className="font-tech text-[var(--ink-secondary)]">
              {credit?.sim_budget_tripped ? "Sim tripped" : "Sim OK"} ·{" "}
              {credit?.eval_budget_tripped ? "Eval tripped" : "Eval OK"}
            </dd>
          </div>
        </dl>

        <div
          className={`mt-5 flex items-center gap-2 rounded-lg border px-3 py-2.5 text-[13px] ${
            failoverActive
              ? "border-[var(--status-amber)]/30 bg-[var(--status-amber-bg)] text-[var(--status-amber)]"
              : "border-[var(--status-emerald)]/25 bg-[var(--status-emerald-bg)] text-[var(--status-emerald)]"
          }`}
        >
          {failoverActive ? (
            <AlertTriangle className="size-4 shrink-0" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
          )}
          <span className="truncate">
            {credit?.last_alert_reason ?? "Zero 402/5xx failover alerts."}
          </span>
        </div>
      </section>
    </div>
  );
}
