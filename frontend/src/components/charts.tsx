import { useState } from "react";
import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { inr, toNumber } from "../lib/format";

// Palette validated with the dataviz validator against #FFFFFF: expense blue + income aqua
// pass CVD and normal-vision separation. Aqua is below 3:1 contrast, so every chart has a
// legend and a table view (relief rule).
export const SERIES = { expense: "#2a78d6", income: "#1baf7a" };
const AXIS = { stroke: "#8A96A5", fontSize: 11 };
const short = (v: number) => (v >= 100000 ? `${(v / 100000).toFixed(1)}L` : v >= 1000 ? `${(v / 1000).toFixed(0)}k` : `${v}`);

function TooltipBox({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-line bg-white px-3 py-2 text-xs shadow-sm">
      <div className="mb-1 font-medium">{label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color }} />
          <span className="text-ink-muted">{p.name}</span>
          <span className="ml-auto tabular-nums text-ink">{inr(p.payload[`${p.dataKey}_raw`])}</span>
        </div>
      ))}
    </div>
  );
}

function ViewToggle({ table, setTable }: { table: boolean; setTable: (v: boolean) => void }) {
  return (
    <div className="flex rounded-md border border-line text-xs" role="group" aria-label="View">
      {["Chart", "Table"].map((l) => (
        <button key={l} onClick={() => setTable(l === "Table")}
          className={`px-2 py-1 ${table === (l === "Table") ? "bg-canvas font-medium text-ink" : "text-ink-muted"}`}>{l}</button>
      ))}
    </div>
  );
}

export function IncomeExpenseChart({ rows, title }: { rows: { period: string; income: string; expense: string }[]; title: string }) {
  const [table, setTable] = useState(false);
  const data = rows.map((r) => ({ period: r.period, income: toNumber(r.income), expense: toNumber(r.expense), income_raw: r.income, expense_raw: r.expense }));
  return (
    <div>
      <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">{title}</h3><ViewToggle table={table} setTable={setTable} /></div>
      {table ? (
        <table className="w-full"><thead><tr><th className="th">Period</th><th className="th text-right">Income</th><th className="th text-right">Expenses</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.period}><td className="td">{r.period}</td><td className="td num">{inr(r.income)}</td><td className="td num">{inr(r.expense)}</td></tr>)}</tbody></table>
      ) : (
        <div className="h-60">
          <ResponsiveContainer>
            <BarChart data={data} barGap={2} margin={{ top: 4, right: 4, left: -8, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#EEF1F5" />
              <XAxis dataKey="period" tick={AXIS} axisLine={false} tickLine={false} />
              <YAxis tick={AXIS} axisLine={false} tickLine={false} tickFormatter={short} width={48} />
              <Tooltip content={<TooltipBox />} cursor={{ fill: "#F4F6F9" }} />
              <Legend iconType="square" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
              <Bar dataKey="expense" name="Expenses" fill={SERIES.expense} radius={[4, 4, 0, 0]} maxBarSize={28} />
              <Bar dataKey="income" name="Income" fill={SERIES.income} radius={[4, 4, 0, 0]} maxBarSize={28} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function CategoryBars({ rows }: { rows: { label: string; amount: string; share_pct: string; count: number }[] }) {
  const [table, setTable] = useState(false);
  const data = rows.map((r) => ({ ...r, value: toNumber(r.amount), value_raw: r.amount }));
  return (
    <div>
      <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">Expenses by category</h3><ViewToggle table={table} setTable={setTable} /></div>
      {table ? (
        <table className="w-full"><thead><tr><th className="th">Category</th><th className="th text-right">Amount</th><th className="th text-right">Share</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.label}><td className="td">{r.label}</td><td className="td num">{inr(r.amount)}</td><td className="td num">{r.share_pct}%</td></tr>)}</tbody></table>
      ) : (
        <div style={{ height: Math.max(120, rows.length * 40) }}>
          <ResponsiveContainer>
            <BarChart data={data} layout="vertical" margin={{ top: 0, right: 64, left: 0, bottom: 0 }}>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="label" width={150} tick={{ ...AXIS, fill: "#5B6878" }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: "#F4F6F9" }} content={({ active, payload }: any) => active && payload?.length ? (
                <div className="rounded-md border border-line bg-white px-3 py-2 text-xs shadow-sm">
                  <div className="font-medium">{payload[0].payload.label}</div>
                  <div className="tabular-nums">{inr(payload[0].payload.amount)} ({payload[0].payload.share_pct}%, {payload[0].payload.count} item(s))</div>
                </div>) : null} />
              <Bar dataKey="value" name="Amount" fill={SERIES.expense} radius={[0, 4, 4, 0]} maxBarSize={18}>
                <LabelList dataKey="share_pct" position="right" fontSize={11} fill="#5B6878" formatter={(v: string) => `${v}%`} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
