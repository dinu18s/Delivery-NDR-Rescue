import React, { useEffect, useRef, useState } from 'react';
import { CheckCheck, Package, Send, ShieldCheck, Sparkles, UserCheck } from 'lucide-react';
import type { ConversationDetail } from '../types';
import { StatusBadge } from './StatusBadge';

interface WhatsAppChatBoxProps {
  conversation: ConversationDetail | null;
  sending: boolean;
  onSendCustomerMessage: (text: string) => Promise<void>;
  standalone?: boolean;
}

export const WhatsAppChatBox: React.FC<WhatsAppChatBoxProps> = ({
  conversation,
  sending,
  onSendCustomerMessage,
  standalone = false,
}) => {
  const [input, setInput] = useState('');
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [conversation?.messages?.length, sending]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || sending || !conversation) return;
    const txt = input.trim();
    setInput('');
    await onSendCustomerMessage(txt);
  };

  if (!conversation) {
    return (
      <div className="glass-card rounded-2xl h-[600px] flex flex-col items-center justify-center p-8 text-center">
        <div className="w-14 h-14 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 flex items-center justify-center mb-4">
          <Package className="w-7 h-7" />
        </div>
        <h3 className="text-base font-semibold text-slate-100">Select or Start a Shipment Chat</h3>
        <p className="text-sm text-slate-400 mt-1 max-w-sm">
          Choose any AWB from the simulator panel or NDR queue to start a live WhatsApp recovery session in English,
          Hindi, Hinglish, or Tamil.
        </p>
      </div>
    );
  }

  const isClosed = ['opted_out', 'closed_abusive'].includes(conversation.status);

  return (
    <div
      className={`rounded-2xl overflow-hidden border border-emerald-500/25 bg-[#0b141a] shadow-2xl flex flex-col ${
        standalone ? 'h-[calc(100vh-2rem)] max-w-md mx-auto my-4' : 'h-[620px]'
      }`}
    >
      {/* WhatsApp-style Header */}
      <div className="bg-[#111b21] border-b border-slate-800/80 px-4 py-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-full bg-gradient-to-br from-emerald-400 to-cyan-500 flex items-center justify-center text-slate-950 font-bold shrink-0">
            D
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="font-semibold text-sm text-slate-100 truncate">Dellivery Support</span>
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0" />
            </div>
            <div className="flex items-center gap-2 text-[11px] text-slate-400 truncate">
              <span className="font-mono text-cyan-300">{conversation.awb}</span>
              <span>•</span>
              <span>{conversation.brand}</span>
              <span>•</span>
              <span className="uppercase font-medium text-emerald-300">{conversation.language}</span>
            </div>
          </div>
        </div>
        <StatusBadge status={conversation.status} />
      </div>

      {/* Shipment Reference Strip */}
      {conversation.shipment && (
        <div className="bg-[#0e181f] border-b border-slate-800/70 px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
          <span>
            <strong className="text-slate-100">Issue:</strong> {conversation.reason_code.replace(/_/g, ' ')}
          </span>
          <span>
            <strong className="text-slate-100">Amount:</strong> {conversation.shipment.payment_mode} ₹
            {conversation.shipment.cod_amount}
          </span>
        </div>
      )}

      {/* Message Stream */}
      <div
        className="flex-1 overflow-y-auto p-4 space-y-3"
        style={{
          backgroundImage:
            'radial-gradient(rgba(34, 211, 238, 0.05) 1px, transparent 1px), radial-gradient(rgba(16, 185, 129, 0.04) 1px, transparent 1px)',
          backgroundSize: '28px 28px',
          backgroundPosition: '0 0, 14px 14px',
        }}
      >
        {(conversation.messages || []).map((msg) => {
          const isCustomer = msg.sender === 'customer';
          const isOperator = msg.sender === 'operator';
          return (
            <div key={msg.id} className={`flex ${isCustomer ? 'justify-end' : 'justify-start'}`}>
              <div
                className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 text-sm shadow-md ${
                  isCustomer
                    ? 'bg-[#005c4b] text-slate-50 rounded-tr-sm'
                    : isOperator
                    ? 'bg-[#1e293b] border border-orange-400/40 text-slate-100 rounded-tl-sm'
                    : 'bg-[#1f2c34] border border-slate-700/60 text-slate-100 rounded-tl-sm'
                }`}
              >
                {!isCustomer && (
                  <div className="flex items-center gap-1.5 text-[10px] font-medium mb-1">
                    {isOperator ? (
                      <span className="text-orange-300 flex items-center gap-1">
                        <UserCheck className="w-3 h-3" /> Operations Specialist
                      </span>
                    ) : (
                      <span className="text-cyan-300 flex items-center gap-1">
                        <Sparkles className="w-3 h-3" /> Dellivery AI
                      </span>
                    )}
                    {msg.is_reminder && (
                      <span className="px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-300">Reminder</span>
                    )}
                  </div>
                )}
                <p className="whitespace-pre-wrap leading-relaxed">{msg.text}</p>
                <div className="flex items-center justify-end gap-1 mt-1 text-[10px] text-slate-300/70">
                  <span>
                    {new Date(msg.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                  {isCustomer && <CheckCheck className="w-3.5 h-3.5 text-cyan-300" />}
                </div>
              </div>
            </div>
          );
        })}

        {sending && (
          <div className="flex justify-start">
            <div className="bg-[#1f2c34] border border-slate-700/60 rounded-2xl rounded-tl-sm px-4 py-2.5 text-xs text-cyan-300 flex items-center gap-2">
              <span className="flex gap-1">
                <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce" />
                <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce [animation-delay:0.15s]" />
                <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-bounce [animation-delay:0.3s]" />
              </span>
              Dellivery AI is typing...
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Footer / Input */}
      {isClosed ? (
        <div className="bg-[#111b21] border-t border-slate-800 px-4 py-3 text-center text-xs text-slate-400">
          {conversation.status === 'opted_out'
            ? 'Customer opted out (STOP). Outbound messaging is permanently blocked.'
            : 'Conversation closed politely. Flagged for operations desk review.'}
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="bg-[#111b21] border-t border-slate-800 p-3 flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              conversation.human_takeover
                ? 'Send customer message (AI paused — operator mode active)...'
                : 'Type customer reply (English, Hindi, Hinglish, Tamil)...'
            }
            className="flex-1 bg-[#202c33] border border-slate-700/60 rounded-xl px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-emerald-400/60"
          />
          <button
            type="submit"
            disabled={!input.trim() || sending}
            className="p-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-40 text-slate-950 font-semibold transition cursor-pointer"
            title="Send customer message"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      )}
    </div>
  );
};
