import React, { useState } from 'react';
import { Calculator, Download, MapPin } from 'lucide-react';
import { api } from '../api/client';
import type { DashboardOverview } from '../types';

export const AnalyticsReportsPage: React.FC<{ overview: DashboardOverview | null }> = ({ overview }) => {
  const [monthlyNdrs, setMonthlyNdrs] = useState(12000);
  const [rescueRate, setRescueRate] = useState(65);
  const [rtoCost, setRtoCost] = useState(175);
  const [costPerConv, setCostPerConv] = useState(1.55);

  const [pincode, setPincode] = useState('560038');
  const [pinResult, setPinResult] = useState<{ pincode: string; serviceable: boolean; reason?: string; source: string } | null>(null);

  const rescued = Math.round((monthlyNdrs * rescueRate) / 100);
  const grossSavings = rescued * rtoCost;
  const aiSpend = Math.round(monthlyNdrs * costPerConv);
  const netSavings = grossSavings - aiSpend;
  const costPerRescued = rescued > 0 ? (aiSpend / rescued).toFixed(2) : '0.00';

  const checkPin = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await api.validatePincode(pincode);
    setPinResult(res);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Analytics, Cost Calculator & Reports</h1>
          <p className="text-xs text-slate-400">
            Interactive ROI & cost-per-rescued-shipment modeling plus serviceable pincode verification
          </p>
        </div>
        <a
          href={api.getNdrExportUrl({})}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-200 text-xs font-medium"
        >
          <Download className="w-4 h-4" /> Download Full NDR CSV
        </a>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Cost Savings Calculator */}
        <div className="lg:col-span-7 glass-card rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
            <Calculator className="w-4 h-4 text-cyan-400" /> RTO Cost Savings & Unit Economics Calculator (Configurable Estimate)
          </h3>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div>
              <label className="block text-slate-400 mb-1">Monthly COD NDRs ({monthlyNdrs.toLocaleString()})</label>
              <input
                type="range"
                min={1000}
                max={50000}
                step={500}
                value={monthlyNdrs}
                onChange={(e) => setMonthlyNdrs(Number(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">AI Rescue Rate ({rescueRate}%)</label>
              <input
                type="range"
                min={20}
                max={90}
                value={rescueRate}
                onChange={(e) => setRescueRate(Number(e.target.value))}
                className="w-full accent-emerald-400"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Two-way RTO Freight Cost (₹)</label>
              <input
                type="number"
                value={rtoCost}
                onChange={(e) => setRtoCost(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Estimated AI + WhatsApp Cost / Conv (₹)</label>
              <input
                type="number"
                step="0.1"
                value={costPerConv}
                onChange={(e) => setCostPerConv(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-100"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
              <p className="text-[11px] text-slate-400">Rescued / Month</p>
              <p className="text-lg font-bold text-emerald-300">{rescued.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
              <p className="text-[11px] text-slate-400">Net Monthly Savings</p>
              <p className="text-lg font-bold text-cyan-300">₹{netSavings.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
              <p className="text-[11px] text-slate-400">Total AI/Msg Spend</p>
              <p className="text-lg font-bold text-slate-100">₹{aiSpend.toLocaleString()}</p>
            </div>
            <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
              <p className="text-[11px] text-slate-400">Cost / Rescued (Goal &lt;₹10)</p>
              <p className="text-lg font-bold text-emerald-400">₹{costPerRescued}</p>
            </div>
          </div>
        </div>

        {/* Pincode Serviceability Validator */}
        <div className="lg:col-span-5 glass-card rounded-2xl p-5 space-y-4">
          <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-cyan-400" /> Pincode Serviceability Checker
          </h3>
          <p className="text-xs text-slate-400">
            Validates candidate pincodes via TMS `/v1/pincodes/{'{pincode}'}` before writing address corrections.
          </p>
          <form onSubmit={checkPin} className="flex gap-2">
            <input
              type="text"
              value={pincode}
              onChange={(e) => setPincode(e.target.value)}
              placeholder="e.g. 560038 or 41102"
              className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-slate-100"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
            >
              Validate
            </button>
          </form>
          {pinResult && (
            <div
              className={`p-3 rounded-xl border text-xs ${
                pinResult.serviceable
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                  : 'bg-red-500/10 border-red-500/30 text-red-200'
              }`}
            >
              <p className="font-semibold">
                Pincode {pinResult.pincode}: {pinResult.serviceable ? 'Serviceable' : 'Rejected / Unserviceable'}
              </p>
              {pinResult.reason && <p className="text-[11px] mt-1">{pinResult.reason}</p>}
              <p className="text-[10px] opacity-80 mt-1">Source: {pinResult.source}</p>
            </div>
          )}
        </div>
      </div>

      {/* Brand Performance Summary Table */}
      {overview && (
        <div className="glass-card rounded-2xl p-5">
          <h3 className="text-sm font-semibold text-slate-100 mb-3">Brand-Wise NDR Breakdown</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 px-3">Brand</th>
                  <th className="py-2 px-3">Total Shipments</th>
                  <th className="py-2 px-3">Rescued</th>
                  <th className="py-2 px-3">RTO Confirmed</th>
                  <th className="py-2 px-3">Open</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {overview.charts.by_brand.map((b) => (
                  <tr key={b.brand}>
                    <td className="py-2.5 px-3 font-medium text-slate-100">{b.brand}</td>
                    <td className="py-2.5 px-3 font-mono">{b.total}</td>
                    <td className="py-2.5 px-3 font-mono text-emerald-300">{b.rescued}</td>
                    <td className="py-2.5 px-3 font-mono text-rose-300">{b.rto}</td>
                    <td className="py-2.5 px-3 font-mono text-cyan-300">{b.open}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
