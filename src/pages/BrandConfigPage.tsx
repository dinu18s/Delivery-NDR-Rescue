import React, { useEffect, useState } from 'react';
import { Lock, Save, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';
import type { BrandConfig } from '../types';

export const BrandConfigPage: React.FC = () => {
  const [brands, setBrands] = useState<BrandConfig[]>([]);
  const [savingId, setSavingId] = useState<number | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    api.listBrands().then((res) => setBrands(res.items));
  }, []);

  const handleSave = async (b: BrandConfig) => {
    setSavingId(b.id);
    setSavedMsg(null);
    try {
      const updated = await api.updateBrand(b.id, {
        tone: b.tone,
        allow_cod_to_prepaid: b.allow_cod_to_prepaid,
        reminder_delay_minutes: b.reminder_delay_minutes,
        supported_languages: b.supported_languages,
        allowed_actions: b.allowed_actions,
      });
      setBrands((prev) => prev.map((x) => (x.id === b.id ? updated : x)));
      setSavedMsg(`Saved configuration for ${b.name}`);
    } finally {
      setSavingId(null);
    }
  };

  const updateLocal = (id: number, patch: Partial<BrandConfig>) => {
    setBrands((prev) => prev.map((b) => (b.id === id ? { ...b, ...patch } : b)));
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Multi-Brand Policy & Tone Configuration</h1>
          <p className="text-xs text-slate-400">
            Configure per-brand tone, languages, COD-to-prepaid permissions, and reminder delays
          </p>
        </div>
        <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs">
          <Lock className="w-3.5 h-3.5" /> Global Safety Guardrails Locked (No Refunds/Discounts/STOP Bypass)
        </div>
      </div>

      {savedMsg && (
        <div className="p-3 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-xs text-emerald-200 flex items-center gap-2">
          <ShieldCheck className="w-4 h-4" /> {savedMsg}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {brands.map((b) => (
          <div key={b.id} className="glass-card rounded-2xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-100">{b.name}</h3>
              <button
                onClick={() => handleSave(b)}
                disabled={savingId === b.id}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" /> {savingId === b.id ? 'Saving...' : 'Save'}
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Communication Tone</label>
                <select
                  value={b.tone}
                  onChange={(e) => updateLocal(b.id, { tone: e.target.value })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-slate-100"
                >
                  <option value="warm_professional">Warm Professional</option>
                  <option value="casual_friendly">Casual Friendly</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Reminder Delay (min)</label>
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={b.reminder_delay_minutes}
                  onChange={(e) => updateLocal(b.id, { reminder_delay_minutes: Number(e.target.value) })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-slate-100"
                />
              </div>
            </div>

            <div className="flex items-center justify-between text-xs pt-1">
              <span className="text-slate-300">Allow COD → Prepaid Switch</span>
              <input
                type="checkbox"
                checked={b.allow_cod_to_prepaid}
                onChange={(e) => updateLocal(b.id, { allow_cod_to_prepaid: e.target.checked })}
                className="w-4 h-4 accent-cyan-400"
              />
            </div>

            <div className="text-[11px] text-slate-400">
              Languages: {b.supported_languages.join(', ').toUpperCase()} • Actions: {b.allowed_actions.join(', ')}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
