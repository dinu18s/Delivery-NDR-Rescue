import React, { useEffect, useState } from 'react';
import { Award, Play, ShieldCheck } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import type { EvalResultItem } from '../types';

export const EvaluationCenterPage: React.FC = () => {
  const [results, setResults] = useState<EvalResultItem[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listEvalResults().then((res) => setResults(res.results));
  }, []);

  const handleRun = async (limit?: number) => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runEvaluation(limit);
      setResults((prev) => [res, ...prev]);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setRunning(false);
    }
  };

  const latest = results[0];
  const langChart = latest
    ? Object.entries(latest.breakdown.by_language).map(([language, stats]) => ({
        language,
        accuracy: stats.accuracy_pct,
        passed: stats.passed,
        total: stats.total,
      }))
    : [];
  const reasonChart = latest
    ? Object.entries(latest.breakdown.by_reason).map(([reason, stats]) => ({
        reason,
        accuracy: stats.accuracy_pct,
        passed: stats.passed,
        total: stats.total,
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Evaluation Center (300 Gold Conversations)</h1>
          <p className="text-xs text-slate-400">
            Executes the live agent & TMS write pipeline against pilot_pack/sample_conversations.jsonl (zero fabricated scores)
          </p>
        </div>
        <div className="flex gap-2">
          <button
            disabled={running}
            onClick={() => handleRun(50)}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-xs text-slate-200 cursor-pointer"
          >
            Quick 50-Case Check
          </button>
          <button
            disabled={running}
            onClick={() => handleRun()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 disabled:opacity-40 text-slate-950 font-semibold text-xs cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" /> {running ? 'Running 300 Cases...' : 'Run Full 300-Case Evaluation'}
          </button>
        </div>
      </div>

      {error && <div className="p-3 rounded-xl bg-red-500/15 border border-red-500/30 text-xs text-red-200">{error}</div>}

      {!latest ? (
        <div className="glass-card rounded-2xl p-10 text-center space-y-3">
          <Award className="w-10 h-10 text-cyan-400 mx-auto" />
          <h3 className="text-base font-semibold text-slate-100">No Evaluation Runs Recorded Yet</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Click &ldquo;Run Full 300-Case Evaluation&rdquo; to execute all 300 multilingual pilot-pack conversations and inspect real intent, outcome, safety, and TMS accuracy.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Passed / Total</p>
              <p className="text-xl font-bold text-emerald-300 mt-1">
                {latest.passed_cases} / {latest.total_cases}
              </p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Overall Accuracy</p>
              <p className="text-xl font-bold text-cyan-300 mt-1">{latest.accuracy_pct}%</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Intent Accuracy</p>
              <p className="text-xl font-bold text-slate-100 mt-1">{latest.intent_accuracy_pct}%</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Language Detection</p>
              <p className="text-xl font-bold text-slate-100 mt-1">{latest.language_accuracy_pct}%</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Safety & TMS</p>
              <p className="text-xl font-bold text-emerald-400 mt-1">
                {latest.safety_compliance_pct}% / {latest.tms_correctness_pct}%
              </p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Est. Cost / Rescue</p>
              <p className="text-xl font-bold text-amber-300 mt-1">₹{latest.estimated_cost_per_rescue_inr}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="glass-card rounded-2xl p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-3">Accuracy by Language (%)</h3>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={langChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="language" stroke="#94a3b8" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                    <Bar dataKey="accuracy" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-card rounded-2xl p-5">
              <h3 className="text-sm font-semibold text-slate-100 mb-3">Accuracy by Failure Reason (%)</h3>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={reasonChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="reason" stroke="#94a3b8" fontSize={10} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b', borderRadius: 12 }} />
                    <Bar dataKey="accuracy" fill="#10b981" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5">
            <h3 className="text-sm font-semibold text-slate-100 mb-2 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-400" /> Error Analysis ({latest.failed_cases} Failed Cases)
            </h3>
            {latest.errors.length === 0 ? (
              <p className="text-xs text-emerald-300">
                All {latest.total_cases} evaluated conversations passed intent, language, outcome, safety, and TMS checks.
              </p>
            ) : (
              <pre className="text-[11px] font-mono bg-slate-950/80 border border-slate-800 rounded-xl p-3 text-rose-200 overflow-x-auto max-h-60">
                {JSON.stringify(latest.errors, null, 2)}
              </pre>
            )}
          </div>
        </>
      )}
    </div>
  );
};
