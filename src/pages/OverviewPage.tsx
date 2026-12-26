import React from 'react';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertOctagon,
  CheckCircle2,
  Clock,
  IndianRupee,
  MessageSquare,
  PackageCheck,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { DashboardOverview } from '../types';
import { StatusBadge } from '../components/StatusBadge';

const PIE_COLORS = ['#06b6d4', '#10b981', '#3b82f6', '#f43f5e'];

interface Props {
  data: DashboardOverview | null;
  loading: boolean;
  onRefresh: () => void;
  onRetryOp: (opId: string) => Promise<void>;
  onOpenAwb: (awb: string) => void;
  onOpenConv: (convId: string) => void;
}

export const OverviewPage: React.FC<Props> = ({
  data,
  loading,
  onRefresh,
  onRetryOp,
  onOpenAwb,
  onOpenConv,
}) => {
  if (loading && !data) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="glass-card rounded-2xl h-28 animate-pulse" />
        ))}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-card rounded-2xl p-8 text-center text-slate-400">
        Unable to load dashboard metrics. Click refresh to retry.
      </div>
    );
  }

  const { kpis, charts, feeds } = data;

  const kpiCards = [
    {
      label: 'Total NDR Events',
      value: kpis.total_ndr_events.toLocaleString(),
      sub: `${kpis.total_shipments.toLocaleString()} shipments tracked`,
      icon: Activity,
      accent: 'text-cyan-400 bg-cyan-500/10 border-cyan-500/25',
    },
    {
      label: 'Customers Contacted',
      value: kpis.customers_contacted.toLocaleString(),
      sub: `${kpis.active_conversations_count} active sessions`,
      icon: MessageSquare,
      accent: 'text-blue-400 bg-blue-500/10 border-blue-500/25',
    },
    {
      label: 'Successfully Resolved',
      value: kpis.successfully_resolved.toLocaleString(),
      sub: `${kpis.pending_customer_replies_count} awaiting reply`,
      icon: CheckCircle2,
      accent: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/25',
    },
    {
      label: 'Shipments Rescued',
      value: kpis.shipments_rescued.toLocaleString(),
      sub: 'Reattempt / Address / Prepaid',
      icon: PackageCheck,
      accent: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/25',
    },
    {
      label: 'RTO Confirmed',
      value: kpis.rto_confirmed.toLocaleString(),
      sub: 'Verified returns only',
      icon: RotateCcw,
      accent: 'text-rose-400 bg-rose-500/10 border-rose-500/25',
    },
    {
      label: 'Rescue Success Rate',
      value: `${kpis.rescue_success_rate_pct}%`,
      sub: 'Rescued / decided outcomes',
      icon: TrendingUp,
      accent: 'text-cyan-300 bg-cyan-500/10 border-cyan-500/25',
    },
    {
      label: 'Avg Resolution Time',
      value: `${kpis.avg_resolution_minutes}m`,
      sub: 'Target: < 120m median',
      icon: Clock,
      accent: 'text-amber-300 bg-amber-500/10 border-amber-500/25',
    },
    {
      label: 'Est. RTO Cost Saved',
      value: `₹${kpis.estimated_rto_cost_saved_inr.toLocaleString()}`,
      sub: `Est. ₹${kpis.estimated_cost_per_rescue_inr}/rescue`,
      icon: IndianRupee,
      accent: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/25',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Operations Command Overview</h1>
          <p className="text-xs text-slate-400">
            Live metrics computed directly from database records • Zero static mock numbers
          </p>
        </div>
        <button
          onClick={onRefresh}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-200 text-xs font-medium transition cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Metrics
        </button>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpiCards.map((card, idx) => {
          const Icon = card.icon;
          return (
            <motion.div
              key={card.label}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.03 }}
              className="glass-card glass-card-hover rounded-2xl p-4"
            >
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs text-slate-400 font-medium">{card.label}</p>
                  <p className="text-2xl font-bold text-slate-100 mt-1">{card.value}</p>
                  <p className="text-[11px] text-slate-400 mt-1">{card.sub}</p>
                </div>
                <div className={`p-2.5 rounded-xl border ${card.accent}`}>
                  <Icon className="w-5 h-5" />
                </div>
              </div>
            </motion.div>
          );
        })}
      </div>

      {/* 6 Interactive Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* 1. NDR events by failure reason */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">1. NDR Events by Failure Reason</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.by_reason} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                <YAxis type="category" dataKey="reason" stroke="#94a3b8" fontSize={10} width={145} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Bar dataKey="count" fill="#06b6d4" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 2. Daily recovery trend */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">2. Daily NDR & Recovery Trend</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.daily_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Legend />
                <Area type="monotone" dataKey="ndrs" name="NDRs" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.18} />
                <Area type="monotone" dataKey="rescued" name="Rescued" stroke="#10b981" fill="#10b981" fillOpacity={0.25} />
                <Area type="monotone" dataKey="rto" name="RTO" stroke="#f43f5e" fill="#f43f5e" fillOpacity={0.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 3. Outcome Mix */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">
            3. Rescheduled vs Address Corrected vs Prepaid vs RTO
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={charts.outcome_mix}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={86}
                  paddingAngle={4}
                >
                  {charts.outcome_mix.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 4. Language-wise conversation statistics */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">4. Language-Wise Conversation Stats</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.by_language}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="language" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Legend />
                <Bar dataKey="conversations" name="Conversations" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="resolved" name="Resolved" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 5. Brand-wise rescue performance */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">5. Brand-Wise Rescue Performance</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.by_brand}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="brand" stroke="#94a3b8" fontSize={10} angle={-18} textAnchor="end" height={55} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Legend />
                <Bar dataKey="rescued" name="Rescued" stackId="a" fill="#10b981" />
                <Bar dataKey="rto" name="RTO" stackId="a" fill="#f43f5e" />
                <Bar dataKey="open" name="Open" stackId="a" fill="#3b82f6" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 6. Hourly customer response rate */}
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">6. Hourly Customer Response Rate (%)</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={charts.hourly_response}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="hour" stroke="#94a3b8" fontSize={10} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                <Legend />
                <Line type="monotone" dataKey="response_rate_pct" name="Response %" stroke="#06b6d4" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="ndrs" name="NDR Volume" stroke="#64748b" strokeWidth={1.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Live Operational Feeds */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Recent NDR Events */}
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">Recent NDR Events</h3>
            <span className="text-[11px] text-cyan-300">{feeds.recent_ndrs.length} latest</span>
          </div>
          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {feeds.recent_ndrs.map((n) => (
              <button
                key={n.ndr_id}
                onClick={() => onOpenAwb(n.awb)}
                className="w-full text-left p-3 rounded-xl bg-slate-900/60 hover:bg-slate-800/80 border border-slate-800/80 transition cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-cyan-300">{n.awb}</span>
                  <StatusBadge status={n.status} />
                </div>
                <p className="text-xs text-slate-200 mt-1">
                  {n.brand} • {n.reason_code.replace(/_/g, ' ')}
                </p>
                <p className="text-[11px] text-slate-400 truncate">{n.courier_remark}</p>
              </button>
            ))}
          </div>
        </div>

        {/* Active Conversations & Pending Replies */}
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">Active & Pending Conversations</h3>
            <span className="text-[11px] text-amber-300">{feeds.pending_replies.length} pending reply</span>
          </div>
          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {feeds.active_conversations.length === 0 ? (
              <p className="text-xs text-slate-400 py-8 text-center">
                No active conversations yet. Start one from NDR Management or Customer Simulator.
              </p>
            ) : (
              feeds.active_conversations.map((c) => (
                <button
                  key={c.id}
                  onClick={() => onOpenConv(c.id)}
                  className="w-full text-left p-3 rounded-xl bg-slate-900/60 hover:bg-slate-800/80 border border-slate-800/80 transition cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-cyan-300">{c.awb}</span>
                    <StatusBadge status={c.human_takeover ? 'human_handover' : c.status} />
                  </div>
                  <p className="text-xs text-slate-300 mt-1">
                    {c.brand} • {c.language.toUpperCase()} • {c.reason_code.replace(/_/g, ' ')}
                  </p>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Failed TMS Write-Backs & Agent Activity */}
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-orange-400" /> Failed / Uncertain TMS Writes
              </h3>
              <span className="text-[11px] text-orange-300">{feeds.failed_tms_writes.length}</span>
            </div>
            {feeds.failed_tms_writes.length === 0 ? (
              <p className="text-xs text-emerald-300/80 bg-emerald-500/10 border border-emerald-500/20 rounded-xl p-3">
                All TMS write-backs reconciled cleanly. Zero pending failures.
              </p>
            ) : (
              <div className="space-y-2 max-h-36 overflow-y-auto">
                {feeds.failed_tms_writes.map((op) => (
                  <div
                    key={op.id}
                    className="p-2.5 rounded-xl bg-red-500/10 border border-red-500/25 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="font-mono text-xs text-red-200 truncate">
                        {op.awb} ({op.operation_type})
                      </p>
                      <p className="text-[11px] text-red-300/80 truncate">{op.error_message || op.status}</p>
                    </div>
                    <button
                      onClick={() => onRetryOp(op.id)}
                      className="px-2.5 py-1 rounded-lg bg-red-500/20 hover:bg-red-500/35 text-xs text-red-100 shrink-0 cursor-pointer"
                    >
                      Retry
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <h3 className="text-sm font-semibold text-slate-100 mb-2 flex items-center gap-1.5">
              <AlertOctagon className="w-4 h-4 text-cyan-400" /> Agent Activity Feed
            </h3>
            <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
              {feeds.agent_activity.map((a) => (
                <div key={a.id} className="text-xs p-2 rounded-lg bg-slate-900/60 border border-slate-800/70">
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="font-mono text-cyan-300">{a.awb}</span>
                    <span>{new Date(a.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                  </div>
                  <p className="text-slate-200 mt-0.5">{a.description}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
