import React from 'react';

const STATUS_STYLES: Record<string, string> = {
  resolved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  succeeded: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  reattempt_scheduled: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  address_updated: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  prepaid_switched: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  success: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  active: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  contacted: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  awaiting_confirmation: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  pending: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  ndr_open: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  human_handover: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  escalated: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  uncertain: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  warning: 'bg-orange-500/15 text-orange-300 border-orange-500/30',
  rto_confirmed: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  closed_abusive: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  opted_out: 'bg-slate-500/20 text-slate-300 border-slate-500/30',
  failed: 'bg-red-500/15 text-red-300 border-red-500/30',
  error: 'bg-red-500/15 text-red-300 border-red-500/30',
  info: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
};

export const StatusBadge: React.FC<{ status?: string | null; label?: string }> = ({ status, label }) => {
  const key = (status || 'pending').toLowerCase();
  const cls = STATUS_STYLES[key] || 'bg-slate-500/15 text-slate-300 border-slate-500/30';
  const text = label || key.replace(/_/g, ' ');
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border capitalize ${cls}`}>
      {text}
    </span>
  );
};
