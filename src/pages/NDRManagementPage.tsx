import React, { useCallback, useEffect, useState } from 'react';
import { Download, MessageCircle, Search, Clock } from 'lucide-react';
import { api } from '../api/client';
import type { ShipmentRow } from '../types';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  selectedBrand: string;
  brands: string[];
  onStartChat: (awb: string) => void;
  onViewTimeline: (awb: string) => void;
}

export const NDRManagementPage: React.FC<Props> = ({ selectedBrand, brands, onStartChat, onViewTimeline }) => {
  const [items, setItems] = useState<ShipmentRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);

  const [search, setSearch] = useState('');
  const [reason, setReason] = useState('ALL');
  const [status, setStatus] = useState('ALL');
  const [language, setLanguage] = useState('ALL');
  const [aiStatus, setAiStatus] = useState('ALL');
  const [brandFilter, setBrandFilter] = useState(selectedBrand);

  useEffect(() => {
    setBrandFilter(selectedBrand);
    setPage(1);
  }, [selectedBrand]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listNdrs({
        page,
        per_page: 20,
        reason,
        status,
        brand: brandFilter,
        language,
        ai_status: aiStatus,
        search,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } finally {
      setLoading(false);
    }
  }, [page, reason, status, brandFilter, language, aiStatus, search]);

  useEffect(() => {
    load();
  }, [load]);

  const exportUrl = api.getNdrExportUrl({
    reason,
    status,
    brand: brandFilter,
    language,
    ai_status: aiStatus,
    search,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">NDR Management Queue</h1>
          <p className="text-xs text-slate-400">
            Showing {items.length} of {total.toLocaleString()} NDR shipments • PII masked by policy
          </p>
        </div>
        <a
          href={exportUrl}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-200 text-xs font-medium transition"
        >
          <Download className="w-3.5 h-3.5" /> Export CSV Report
        </a>
      </div>

      {/* Filters */}
      <div className="glass-card rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by AWB, city, customer..."
            className="w-full bg-slate-900/80 border border-slate-700/70 rounded-xl pl-9 pr-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-cyan-400"
          />
        </div>

        <select
          value={reason}
          onChange={(e) => {
            setReason(e.target.value);
            setPage(1);
          }}
          className="bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
        >
          <option value="ALL">All Failure Reasons</option>
          <option value="CUSTOMER_NOT_REACHABLE">Customer Unreachable</option>
          <option value="ADDRESS_ISSUE">Wrong / Incomplete Address</option>
          <option value="FUTURE_DELIVERY_REQUESTED">Future Delivery Requested</option>
          <option value="CUSTOMER_REFUSED">Customer Refused / Did Not Order</option>
          <option value="COD_NOT_READY">COD Cash Not Ready</option>
        </select>

        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          className="bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
        >
          <option value="ALL">All Shipment Statuses</option>
          <option value="ndr_open">NDR Open</option>
          <option value="reattempt_scheduled">Re-attempt Scheduled</option>
          <option value="address_updated">Address Updated</option>
          <option value="prepaid_switched">Prepaid Switched</option>
          <option value="rto_confirmed">RTO Confirmed</option>
          <option value="opted_out">Opted Out (STOP)</option>
        </select>

        <select
          value={brandFilter}
          onChange={(e) => {
            setBrandFilter(e.target.value);
            setPage(1);
          }}
          className="bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
        >
          <option value="All Brands">All Brands</option>
          {brands.map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>

        <select
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value);
            setPage(1);
          }}
          className="bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
        >
          <option value="ALL">All Languages</option>
          <option value="en">English</option>
          <option value="hi">Hindi</option>
          <option value="hinglish">Hinglish</option>
          <option value="ta">Tamil</option>
          <option value="unknown">Auto-Detect</option>
        </select>
      </div>

      {/* Table */}
      <div className="glass-card rounded-2xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-800/80 text-[11px] uppercase tracking-wider text-slate-400 bg-slate-900/60">
                <th className="py-3 px-4">AWB / City</th>
                <th className="py-3 px-4">Customer (Masked)</th>
                <th className="py-3 px-4">Brand</th>
                <th className="py-3 px-4">Amount</th>
                <th className="py-3 px-4">Failure Reason</th>
                <th className="py-3 px-4">Attempts</th>
                <th className="py-3 px-4">Status / AI</th>
                <th className="py-3 px-4">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-xs">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    Loading NDR shipments...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-slate-400">
                    No NDR shipments match the selected filters.
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.awb} className="hover:bg-slate-800/35 transition">
                    <td className="py-3 px-4">
                      <div className="font-mono text-cyan-300 font-medium">{row.awb}</div>
                      <div className="text-[11px] text-slate-400">
                        {row.city} • {row.pincode}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-slate-100">{row.customer_name_masked}</div>
                      <div className="font-mono text-[11px] text-slate-400">{row.phone_masked}</div>
                    </td>
                    <td className="py-3 px-4 text-slate-200">{row.brand}</td>
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-100">₹{row.cod_amount}</div>
                      <div className="text-[10px] text-slate-400">{row.payment_mode}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-slate-200 font-medium">{row.reason_code?.replace(/_/g, ' ')}</div>
                      <div className="text-[11px] text-slate-400 max-w-[200px] truncate">{row.courier_remark}</div>
                    </td>
                    <td className="py-3 px-4 text-center font-mono text-slate-200">#{row.attempt_count}</td>
                    <td className="py-3 px-4">
                      <div className="flex flex-col gap-1 items-start">
                        <StatusBadge status={row.status} />
                        <span className="text-[10px] text-slate-400">
                          AI: {row.ai_resolution_status} • {row.assigned_agent}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => onStartChat(row.awb)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-200 text-[11px] font-medium transition cursor-pointer"
                        >
                          <MessageCircle className="w-3.5 h-3.5" />
                          {row.conversation_id ? 'Resume' : 'Start AI'}
                        </button>
                        <button
                          onClick={() => onViewTimeline(row.awb)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] transition cursor-pointer"
                        >
                          <Clock className="w-3.5 h-3.5" /> Timeline
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="border-t border-slate-800/80 px-4 py-3 flex items-center justify-between text-xs text-slate-400">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 cursor-pointer"
            >
              Previous
            </button>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
