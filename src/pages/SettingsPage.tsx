import React, { useEffect, useState } from 'react';
import { Bell, RefreshCw, Save, Server } from 'lucide-react';
import { api } from '../api/client';

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<Record<string, unknown> | null>(null);
  const [tmsMode, setTmsMode] = useState('auto');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const load = async () => {
    const s = await api.getSettings();
    setSettings(s);
    setTmsMode(String(s.tms_mode || 'auto'));
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const patch: Record<string, unknown> = { tms_mode: tmsMode };
    if (apiKeyInput.trim()) patch.tms_api_key = apiKeyInput.trim();
    const updated = await api.updateSettings(patch);
    setSettings(updated);
    setApiKeyInput('');
    setStatusMsg('Runtime settings updated on backend.');
  };

  const handlePoll = async () => {
    const res = await api.triggerTmsPoll();
    setStatusMsg(`TMS poll completed: ${JSON.stringify(res)}`);
  };

  return (
    <div className="space-y-5 max-w-4xl">
      <div>
        <h1 className="text-xl font-bold text-slate-100">System & TMS Integration Settings</h1>
        <p className="text-xs text-slate-400">
          Manage TMS sandbox connection, polling, and configurable AI/Ops unit cost estimates
        </p>
      </div>

      {statusMsg && (
        <div className="p-3 rounded-xl bg-cyan-500/15 border border-cyan-500/30 text-xs text-cyan-200">{statusMsg}</div>
      )}

      {settings && (
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Server className="w-4 h-4 text-cyan-400" /> Active TMS Connection
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs bg-slate-900/70 rounded-xl p-4 border border-slate-800">
            <div>
              <span className="text-slate-400">TMS Base URL:</span>{' '}
              <span className="font-mono text-cyan-300">{String(settings.tms_base_url)}</span>
            </div>
            <div>
              <span className="text-slate-400">Active Source:</span>{' '}
              <span className="font-mono text-emerald-300">{String(settings.tms_source)}</span>
            </div>
            <div>
              <span className="text-slate-400">Rate Limit:</span>{' '}
              <span className="text-slate-100">{String(settings.tms_rate_limit_per_min)} req/min</span>
            </div>
            <div>
              <span className="text-slate-400">Eval Hooks Enabled:</span>{' '}
              <span className="text-slate-100">{String(settings.eval_endpoints_enabled)}</span>
            </div>
          </div>

          <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/25 text-xs text-amber-200">
            {String(settings.sandbox_notice)}
          </div>

          <form onSubmit={handleSave} className="space-y-3 pt-2">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">TMS Mode</label>
                <select
                  value={tmsMode}
                  onChange={(e) => setTmsMode(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-100"
                >
                  <option value="auto">Auto (Live if key set, else Local Sandbox Adapter)</option>
                  <option value="live">Live TMS API Only</option>
                  <option value="local_sandbox">Local Sandbox Adapter</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">TMS Sandbox API Key (stored server-side only)</label>
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder={settings.tms_api_key_configured ? '•••••••••••• (configured)' : 'Paste Bearer API key'}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-slate-100"
                />
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" /> Save Runtime Settings
              </button>
              <button
                type="button"
                onClick={handlePoll}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Trigger TMS Poll Now
              </button>
              <button
                type="button"
                onClick={async () => {
                  const res = await fetch('/api/reminders/process', { method: 'POST' }).then((r) => r.json());
                  setStatusMsg(`Reminders processed: ${JSON.stringify(res)}`);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs cursor-pointer"
              >
                <Bell className="w-3.5 h-3.5" /> Process Due Reminders
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
