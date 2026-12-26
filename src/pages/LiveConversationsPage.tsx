import React, { useCallback, useEffect, useState } from 'react';
import {
  BellRing,
  Bot,
  CheckCircle2,
  PhoneCall,
  RefreshCw,
  Send,
  ShieldAlert,
  UserCheck,
  Clock,
} from 'lucide-react';
import { api } from '../api/client';
import type { ConversationDetail } from '../types';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  initialConvId?: string | null;
  selectedBrand: string;
  onViewTimeline: (awb: string) => void;
}

export const LiveConversationsPage: React.FC<Props> = ({ initialConvId, selectedBrand, onViewTimeline }) => {
  const [convs, setConvs] = useState<ConversationDetail[]>([]);
  const [selected, setSelected] = useState<ConversationDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [opText, setOpText] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadInbox = useCallback(async () => {
    const res = await api.listConversations({ status: statusFilter, brand: selectedBrand });
    setConvs(res.items);
    if (initialConvId) {
      const detail = await api.getConversation(initialConvId);
      setSelected(detail);
    } else if (!selected && res.items.length > 0) {
      const detail = await api.getConversation(res.items[0].id);
      setSelected(detail);
    }
  }, [statusFilter, selectedBrand, initialConvId, selected]);

  useEffect(() => {
    loadInbox();
  }, [statusFilter, selectedBrand, initialConvId]);

  const selectConv = async (id: string) => {
    const detail = await api.getConversation(id);
    setSelected(detail);
    setNotice(null);
  };

  const handleTakeover = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const updated = await api.takeoverConversation(selected.id);
      setSelected(updated);
      setNotice('Human takeover enabled — AI responses paused.');
      loadInbox();
    } finally {
      setBusy(false);
    }
  };

  const handleResumeAi = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const updated = await api.resumeAi(selected.id);
      setSelected(updated);
      setNotice('AI agent resumed.');
      loadInbox();
    } finally {
      setBusy(false);
    }
  };

  const handleOperatorReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !opText.trim()) return;
    setBusy(true);
    try {
      const updated = await api.operatorReply(selected.id, opText.trim());
      setSelected(updated);
      setOpText('');
    } finally {
      setBusy(false);
    }
  };

  const handleManualResolve = async (action: 'reattempt' | 'prepaid' | 'rto') => {
    if (!selected) return;
    setBusy(true);
    try {
      const updated = await api.manualResolve(selected.id, {
        resolution_action: action,
        preferred_slot: 'morning',
        notes: `Operator manual ${action}`,
      });
      setSelected(updated);
      setNotice(`Manual resolution (${action}) executed and written to TMS ledger.`);
      loadInbox();
    } finally {
      setBusy(false);
    }
  };

  const handleReminder = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const res = await api.triggerReminder(selected.id);
      setSelected(res.conversation);
      setNotice(
        `Reminder check: sent=${res.reminder_result.reminders_sent}, escalated=${res.reminder_result.escalated}, skipped=${res.reminder_result.skipped}`,
      );
      loadInbox();
    } finally {
      setBusy(false);
    }
  };

  const handleVoiceEscalation = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const res = await api.triggerVoiceEscalation(selected.id);
      setNotice(res.adapter_notice);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Live Operations Console & Inbox</h1>
          <p className="text-xs text-slate-400">
            Monitor transcripts, inspect structured outcomes, take over manually, or retry TMS write-backs
          </p>
        </div>
        <button
          onClick={loadInbox}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh Inbox
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Conversation Inbox */}
        <div className="lg:col-span-4 glass-card rounded-2xl p-4 flex flex-col h-[660px]">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full bg-slate-900/90 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100 mb-3"
          >
            <option value="ALL">All Conversations</option>
            <option value="active">Active</option>
            <option value="awaiting_confirmation">Awaiting Confirmation</option>
            <option value="human_handover">Human Handover</option>
            <option value="resolved">Resolved</option>
            <option value="rto_confirmed">RTO Confirmed</option>
            <option value="opted_out">Opted Out (STOP)</option>
            <option value="closed_abusive">Closed (Abusive)</option>
          </select>

          <div className="flex-1 overflow-y-auto space-y-2 pr-1">
            {convs.length === 0 ? (
              <p className="text-xs text-slate-400 text-center py-12">
                No conversations yet. Start one from NDR Management or Customer Simulator.
              </p>
            ) : (
              convs.map((c) => (
                <button
                  key={c.id}
                  onClick={() => selectConv(c.id)}
                  className={`w-full text-left p-3 rounded-xl border transition cursor-pointer ${
                    selected?.id === c.id
                      ? 'bg-cyan-500/15 border-cyan-400/50'
                      : 'bg-slate-900/60 border-slate-800/80 hover:bg-slate-800/70'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-cyan-300">{c.awb}</span>
                    <StatusBadge status={c.human_takeover ? 'human_handover' : c.status} />
                  </div>
                  <div className="text-[11px] text-slate-300 mt-1">
                    {c.brand} • {c.language.toUpperCase()} • {c.reason_code.replace(/_/g, ' ')}
                  </div>
                  {c.last_message && (
                    <p className="text-[11px] text-slate-400 truncate mt-1">{c.last_message}</p>
                  )}
                </button>
              ))
            )}
          </div>
        </div>

        {/* Transcript + Human Controls */}
        <div className="lg:col-span-5 glass-card rounded-2xl p-4 flex flex-col h-[660px]">
          {!selected ? (
            <div className="flex-1 flex items-center justify-center text-sm text-slate-400">
              Select a conversation from the inbox.
            </div>
          ) : (
            <>
              <div className="border-b border-slate-800/80 pb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-cyan-300">{selected.awb}</span>
                    <StatusBadge status={selected.human_takeover ? 'human_handover' : selected.status} />
                  </div>
                  <p className="text-[11px] text-slate-400 mt-0.5">{selected.ai_summary}</p>
                </div>
                <div className="flex items-center gap-2">
                  {selected.human_takeover ? (
                    <button
                      disabled={busy}
                      onClick={handleResumeAi}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-cyan-200 text-xs cursor-pointer"
                    >
                      <Bot className="w-3.5 h-3.5" /> Resume AI
                    </button>
                  ) : (
                    <button
                      disabled={busy}
                      onClick={handleTakeover}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-orange-500/20 hover:bg-orange-500/30 border border-orange-500/40 text-orange-200 text-xs cursor-pointer"
                    >
                      <UserCheck className="w-3.5 h-3.5" /> Human Takeover
                    </button>
                  )}
                </div>
              </div>

              {notice && (
                <div className="mt-2 px-3 py-2 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-xs text-cyan-200">
                  {notice}
                </div>
              )}

              <div className="flex-1 overflow-y-auto py-3 space-y-2.5 pr-1">
                {(selected.messages || []).map((m) => (
                  <div
                    key={m.id}
                    className={`p-3 rounded-xl text-xs border ${
                      m.sender === 'customer'
                        ? 'bg-emerald-950/40 border-emerald-500/25 ml-6'
                        : m.sender === 'operator'
                        ? 'bg-orange-950/40 border-orange-500/30 mr-6'
                        : 'bg-slate-900/80 border-slate-700/60 mr-6'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px] text-slate-400 mb-1">
                      <span className="uppercase font-semibold">
                        {m.sender === 'customer' ? 'Customer' : m.sender === 'operator' ? 'Operator' : 'AI Agent'}
                        {m.intent ? ` • ${m.intent}` : ''}
                      </span>
                      <span>{new Date(m.created_at).toLocaleTimeString()}</span>
                    </div>
                    <p className="text-slate-100 whitespace-pre-wrap">{m.text}</p>
                  </div>
                ))}
              </div>

              <form onSubmit={handleOperatorReply} className="border-t border-slate-800/80 pt-3 flex gap-2">
                <input
                  type="text"
                  value={opText}
                  onChange={(e) => setOpText(e.target.value)}
                  placeholder="Send manual operator reply (auto-pauses AI)..."
                  className="flex-1 bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-orange-400"
                />
                <button
                  type="submit"
                  disabled={busy || !opText.trim()}
                  className="px-3 py-2 rounded-xl bg-orange-500 hover:bg-orange-400 disabled:opacity-40 text-slate-950 font-semibold text-xs inline-flex items-center gap-1 cursor-pointer"
                >
                  <Send className="w-3.5 h-3.5" /> Reply
                </button>
              </form>
            </>
          )}
        </div>

        {/* Shipment, Structured Outcome & TMS Ledger */}
        <div className="lg:col-span-3 glass-card rounded-2xl p-4 space-y-4 h-[660px] overflow-y-auto">
          {selected ? (
            <>
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Shipment Info (PII Masked)
                </h3>
                {selected.shipment && (
                  <div className="space-y-1.5 text-xs bg-slate-900/70 rounded-xl p-3 border border-slate-800">
                    <div>
                      <span className="text-slate-400">Customer:</span>{' '}
                      <span className="text-slate-100">{selected.shipment.customer_name_masked}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Phone:</span>{' '}
                      <span className="font-mono text-slate-200">{selected.shipment.phone_masked}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Address:</span>{' '}
                      <span className="text-slate-200">{selected.shipment.address_masked}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Payment:</span>{' '}
                      <span className="text-slate-100">
                        {selected.shipment.payment_mode} ₹{selected.shipment.cod_amount}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Structured Outcome JSON
                </h3>
                <pre className="text-[11px] font-mono bg-slate-950/80 border border-slate-800 rounded-xl p-3 text-cyan-200 overflow-x-auto">
                  {JSON.stringify(
                    selected.latest_outcome || {
                      awb: selected.awb,
                      outcome: 'pending',
                      language: selected.language,
                      customer_confirmed: false,
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  TMS Write-Back Ledger
                </h3>
                {selected.tms_operations.length === 0 ? (
                  <p className="text-xs text-slate-400">No TMS write-backs yet.</p>
                ) : (
                  <div className="space-y-2">
                    {selected.tms_operations.map((op) => (
                      <div key={op.id} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-slate-100">{op.operation_type}</span>
                          <StatusBadge status={op.status} />
                        </div>
                        <p className="text-[10px] text-slate-400 mt-1">
                          Source: {op.source} {op.reconciled ? '• Reconciled' : ''}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2 pt-2 border-t border-slate-800/80">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Operator Actions</h3>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    disabled={busy}
                    onClick={() => handleManualResolve('reattempt')}
                    className="px-2.5 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-200 text-[11px] flex items-center justify-center gap-1 cursor-pointer"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Re-attempt
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => handleManualResolve('rto')}
                    className="px-2.5 py-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-200 text-[11px] flex items-center justify-center gap-1 cursor-pointer"
                  >
                    <ShieldAlert className="w-3.5 h-3.5" /> Mark RTO
                  </button>
                  <button
                    disabled={busy}
                    onClick={handleReminder}
                    className="px-2.5 py-2 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-200 text-[11px] flex items-center justify-center gap-1 cursor-pointer"
                  >
                    <BellRing className="w-3.5 h-3.5" /> Reminder
                  </button>
                  <button
                    disabled={busy}
                    onClick={handleVoiceEscalation}
                    className="px-2.5 py-2 rounded-xl bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-blue-200 text-[11px] flex items-center justify-center gap-1 cursor-pointer"
                  >
                    <PhoneCall className="w-3.5 h-3.5" /> Voice Sim
                  </button>
                </div>
                <button
                  onClick={() => onViewTimeline(selected.awb)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <Clock className="w-3.5 h-3.5" /> Open Full Shipment Timeline
                </button>
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-400">Select a conversation to view details.</p>
          )}
        </div>
      </div>
    </div>
  );
};
