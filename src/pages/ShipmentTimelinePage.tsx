import React, { useEffect, useState } from 'react';
import { CheckCircle2, Clock, RefreshCw, Search, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  initialAwb?: string | null;
}

export const ShipmentTimelinePage: React.FC<Props> = ({ initialAwb }) => {
  const [awbInput, setAwbInput] = useState(initialAwb || 'DLVSAMPLE100000');
  const [detail, setDetail] = useState<Awaited<ReturnType<typeof api.getShipmentDetail>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAwb = async (target: string) => {
    if (!target.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getShipmentDetail(target.trim());
      setDetail(res);
    } catch (err) {
      setError((err as Error).message);
      setDetail(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialAwb) {
      setAwbInput(initialAwb);
      loadAwb(initialAwb);
    } else {
      loadAwb(awbInput);
    }
  }, [initialAwb]);

  const handleRetry = async (opId: string) => {
    await api.retryTmsOp(opId);
    await loadAwb(awbInput);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Shipment Audit Timeline & TMS Write Ledger</h1>
          <p className="text-xs text-slate-400">
            Every timestamped lifecycle event and idempotent TMS write operation (never fabricated)
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadAwb(awbInput);
          }}
          className="flex gap-2"
        >
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={awbInput}
              onChange={(e) => setAwbInput(e.target.value)}
              placeholder="Enter AWB (e.g. DLVSAMPLE100000)"
              className="bg-slate-900/80 border border-slate-700/70 rounded-xl pl-9 pr-3 py-2 text-xs text-slate-100 w-64 focus:outline-none focus:border-cyan-400"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
          >
            Inspect
          </button>
        </form>
      </div>

      {error && <div className="p-4 rounded-xl bg-red-500/15 border border-red-500/30 text-xs text-red-200">{error}</div>}
      {loading && <div className="glass-card rounded-2xl p-8 text-center text-xs text-slate-400">Loading timeline...</div>}

      {detail && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Chronological Timeline */}
          <div className="lg:col-span-7 glass-card rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100 font-mono">{detail.shipment.awb}</h2>
                <p className="text-xs text-slate-400">
                  {detail.shipment.brand} • {detail.shipment.city} ({detail.shipment.pincode}) •{' '}
                  {detail.shipment.payment_mode} ₹{detail.shipment.cod_amount}
                </p>
              </div>
              <StatusBadge status={detail.shipment.status} />
            </div>

            <div className="relative pl-6 space-y-4 before:content-[''] before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-px before:bg-slate-800">
              {detail.timeline.map((ev) => (
                <div key={ev.id} className="relative">
                  <span
                    className={`absolute -left-[20px] top-1.5 w-3 h-3 rounded-full border-2 border-[#060b18] ${
                      ev.status === 'success'
                        ? 'bg-emerald-400'
                        : ev.status === 'error'
                        ? 'bg-rose-400'
                        : ev.status === 'warning'
                        ? 'bg-amber-400'
                        : 'bg-cyan-400'
                    }`}
                  />
                  <div className="p-3 rounded-xl bg-slate-900/65 border border-slate-800/80">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono font-semibold text-cyan-300 uppercase">{ev.event_type}</span>
                      <span className="text-slate-400 flex items-center gap-1">
                        <Clock className="w-3 h-3" /> {new Date(ev.timestamp).toLocaleString()}
                      </span>
                    </div>
                    <p className="text-xs text-slate-100 mt-1">{ev.description}</p>
                    <div className="flex items-center gap-3 mt-1.5 text-[10px] text-slate-400">
                      <span>Source: {ev.source}</span>
                      <span>•</span>
                      <span>Actor: {ev.actor}</span>
                      <span>•</span>
                      <StatusBadge status={ev.status} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* TMS Write Operations Ledger & Details */}
          <div className="lg:col-span-5 space-y-5">
            <div className="glass-card rounded-2xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-cyan-400" /> Idempotent TMS Write Ledger
              </h3>
              {detail.tms_operations.length === 0 ? (
                <p className="text-xs text-slate-400 py-4">No TMS write operations recorded for this AWB yet.</p>
              ) : (
                <div className="space-y-3">
                  {detail.tms_operations.map((op) => (
                    <div key={op.id} className="p-3 rounded-xl bg-slate-900/75 border border-slate-800 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-100">{op.operation_type}</span>
                        <StatusBadge status={op.status} />
                      </div>
                      <div className="text-[11px] font-mono text-slate-400 break-all">
                        Idempotency-Key: {op.idempotency_key}
                      </div>
                      <div className="text-[11px] text-slate-400">
                        Source: <span className="text-cyan-300">{op.source}</span> • Attempts: {op.attempt_count}
                        {op.reconciled && (
                          <span className="ml-2 text-emerald-300 inline-flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" /> Reconciled
                          </span>
                        )}
                      </div>
                      {op.status !== 'succeeded' && (
                        <button
                          onClick={() => handleRetry(op.id)}
                          className="mt-1 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-200 text-[11px] cursor-pointer"
                        >
                          <RefreshCw className="w-3 h-3" /> Safe Idempotent Retry / Reconcile
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-card rounded-2xl p-5 space-y-2 text-xs">
              <h3 className="text-sm font-semibold text-slate-100">Masked Shipment Snapshot</h3>
              <p className="text-slate-300">Customer: {detail.shipment.customer_name_masked}</p>
              <p className="text-slate-300 font-mono">Phone: {detail.shipment.phone_masked}</p>
              <p className="text-slate-300">Address: {detail.shipment.address_masked}</p>
              <p className="text-slate-400">Remark: {detail.shipment.courier_remark || 'N/A'}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
