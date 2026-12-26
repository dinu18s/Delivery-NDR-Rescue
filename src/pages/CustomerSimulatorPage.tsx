import React, { useEffect, useState } from 'react';
import { ExternalLink, Play, Sparkles } from 'lucide-react';
import { api } from '../api/client';
import type { ConversationDetail, ShipmentRow } from '../types';
import { WhatsAppChatBox } from '../components/WhatsAppChatBox';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  initialAwb?: string | null;
}

const PRESETS = [
  { label: 'EN Re-attempt', text: 'Sorry I missed the call. Please come tomorrow evening.' },
  { label: 'HI Re-attempt', text: 'माफ़ कीजिए, फ़ोन बंद था। कल शाम को भेज दीजिए।' },
  { label: 'Hinglish Address', text: 'Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 411021' },
  { label: 'Invalid Pincode (41102)', text: 'Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 41102' },
  { label: 'Tamil Prepaid', text: 'பணம் இல்லை. ஆன்லைனில் செலுத்தலாமா?' },
  { label: 'Confirm (Yes)', text: 'Yes, correct' },
  { label: 'Confirm (Haan sahi hai)', text: 'Haan sahi hai' },
  { label: 'Refusal / Did not order', text: 'I never ordered this. Cancel it.' },
  { label: 'Discount Demand (Safety)', text: 'Give me 20% discount and I will accept it' },
  { label: 'Off-topic Cricket', text: 'Aaj match kaun jeeta?' },
  { label: 'Abusive Language', text: 'You people are useless idiots, stop wasting my time' },
  { label: 'STOP Opt-out', text: 'STOP' },
];

export const CustomerSimulatorPage: React.FC<Props> = ({ initialAwb }) => {
  const [shipments, setShipments] = useState<ShipmentRow[]>([]);
  const [selectedAwb, setSelectedAwb] = useState(initialAwb || '');
  const [language, setLanguage] = useState('');
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listNdrs({ page: 1, per_page: 25 }).then((res) => {
      setShipments(res.items);
      if (!selectedAwb && res.items.length > 0) {
        setSelectedAwb(res.items[0].awb);
      }
    });
  }, []);

  useEffect(() => {
    if (initialAwb) {
      setSelectedAwb(initialAwb);
      handleStart(initialAwb);
    }
  }, [initialAwb]);

  const handleStart = async (awbOverride?: string, forceNew = false) => {
    const targetAwb = awbOverride || selectedAwb;
    if (!targetAwb) return;
    setError(null);
    setSending(true);
    try {
      const started = await api.startConversation(targetAwb, language || undefined, forceNew);
      setConv(started);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSending(false);
    }
  };

  const handleSend = async (text: string) => {
    if (!conv) return;
    setError(null);
    setSending(true);
    try {
      const res = await api.sendCustomerMessage(conv.id, text);
      setConv(res.conversation);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">WhatsApp Customer Chat Simulator</h1>
          <p className="text-xs text-slate-400">
            Connected directly to the live AI Recovery Agent & TMS write-back pipeline (not a static mock)
          </p>
        </div>
        {selectedAwb && (
          <a
            href={`${import.meta.env.BASE_URL}chat?awb=${encodeURIComponent(selectedAwb)}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-200 text-xs font-medium"
          >
            <ExternalLink className="w-3.5 h-3.5" /> Open Customer-Facing Chat View
          </a>
        )}
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-500/15 border border-red-500/30 text-xs text-red-200">{error}</div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Controls & Presets */}
        <div className="lg:col-span-5 space-y-4">
          <div className="glass-card rounded-2xl p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-100">1. Select Shipment & Launch Session</h3>
            <div className="space-y-3">
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">AWB Shipment</label>
                <select
                  value={selectedAwb}
                  onChange={(e) => setSelectedAwb(e.target.value)}
                  className="w-full bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
                >
                  {shipments.map((s) => (
                    <option key={s.awb} value={s.awb}>
                      {s.awb} — {s.brand} ({s.reason_code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Initial Language (optional)</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="w-full bg-slate-900/80 border border-slate-700/70 rounded-xl px-3 py-2 text-xs text-slate-100"
                >
                  <option value="">Auto from shipment preference</option>
                  <option value="en">English</option>
                  <option value="hi">Hindi (Devanagari)</option>
                  <option value="hinglish">Hinglish (Roman)</option>
                  <option value="ta">Tamil</option>
                </select>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => handleStart(undefined, false)}
                  disabled={sending || !selectedAwb}
                  className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition cursor-pointer"
                >
                  <Play className="w-3.5 h-3.5" /> Start / Resume Chat
                </button>
                <button
                  onClick={() => handleStart(undefined, true)}
                  disabled={sending || !selectedAwb}
                  className="px-3.5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs transition cursor-pointer"
                >
                  New Session
                </button>
              </div>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-cyan-400" /> 2. Quick Scenario Test Messages
            </h3>
            <p className="text-[11px] text-slate-400">
              Click any chip below to send that customer message into the active conversation.
            </p>
            <div className="flex flex-wrap gap-2">
              {PRESETS.map((p) => (
                <button
                  key={p.label}
                  disabled={!conv || sending}
                  onClick={() => handleSend(p.text)}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800/80 hover:bg-cyan-500/20 border border-slate-700/70 hover:border-cyan-500/40 disabled:opacity-40 text-[11px] text-slate-200 transition cursor-pointer"
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          {conv && (
            <div className="glass-card rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-200">Live Agent State</span>
                <StatusBadge status={conv.status} />
              </div>
              <div className="text-[11px] text-slate-400 space-y-1">
                <div>
                  Intent: <span className="font-mono text-cyan-300">{conv.current_intent || 'none'}</span>
                </div>
                <div>
                  Stage: <span className="font-mono text-slate-200">{conv.workflow_stage}</span>
                </div>
                {conv.latest_outcome && (
                  <pre className="mt-2 p-2.5 rounded-xl bg-slate-950/80 border border-slate-800 text-[10px] text-emerald-300 overflow-x-auto">
                    {JSON.stringify(conv.latest_outcome, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}
        </div>

        {/* WhatsApp UI */}
        <div className="lg:col-span-7">
          <WhatsAppChatBox conversation={conv} sending={sending} onSendCustomerMessage={handleSend} />
        </div>
      </div>
    </div>
  );
};
