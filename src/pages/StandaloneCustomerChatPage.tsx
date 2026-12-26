import React, { useEffect, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { api } from '../api/client';
import type { ConversationDetail } from '../types';
import { WhatsAppChatBox } from '../components/WhatsAppChatBox';

export const StandaloneCustomerChatPage: React.FC = () => {
  const params = new URLSearchParams(window.location.search);
  const awbParam = params.get('awb') || 'DLVSAMPLE100000';
  const [conv, setConv] = useState<ConversationDetail | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSending(true);
    api
      .startConversation(awbParam)
      .then((c) => setConv(c))
      .catch((e: Error) => setError(e.message))
      .finally(() => setSending(false));
  }, [awbParam]);

  const handleSend = async (text: string) => {
    if (!conv) return;
    setSending(true);
    try {
      const res = await api.sendCustomerMessage(conv.id, text);
      setConv(res.conversation);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060b18] p-2 sm:p-4 flex flex-col items-center">
      <div className="w-full max-w-md flex items-center justify-between mb-2 px-1">
        <a href={import.meta.env.BASE_URL} className="inline-flex items-center gap-1.5 text-xs text-cyan-300 hover:text-cyan-200">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Operations Console
        </a>
        <span className="text-[11px] text-slate-400">Customer WhatsApp View</span>
      </div>
      {error && <div className="max-w-md w-full mb-2 p-3 rounded-xl bg-red-500/15 text-xs text-red-200">{error}</div>}
      <div className="w-full max-w-md">
        <WhatsAppChatBox conversation={conv} sending={sending} onSendCustomerMessage={handleSend} standalone />
      </div>
    </div>
  );
};
