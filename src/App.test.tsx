import '@testing-library/jest-dom/vitest';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { App } from './App';
import { StatusBadge } from './components/StatusBadge';

describe('Dellivery NDR Rescue Frontend', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url.includes('/health')) {
          return Promise.resolve({
            ok: true,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: () =>
              Promise.resolve({
                ok: true,
                status: 'healthy',
                database: 'connected',
                tms_mode: 'auto',
                tms_source: 'local_sandbox_adapter',
                tms_base_url: 'https://d2fx6o52qv8n2b.cloudfront.net',
                eval_endpoints_enabled: true,
              }),
          });
        }
        if (url.includes('/api/brands')) {
          return Promise.resolve({
            ok: true,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: () => Promise.resolve({ items: [{ id: 1, name: 'boAt' }] }),
          });
        }
        return Promise.resolve({
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: () =>
            Promise.resolve({
              kpis: {
                total_ndr_events: 2000,
                total_shipments: 2000,
                customers_contacted: 12,
                successfully_resolved: 8,
                shipments_rescued: 7,
                rto_confirmed: 1,
                rescue_success_rate_pct: 87.5,
                avg_resolution_minutes: 4.2,
                estimated_rto_cost_saved_inr: 1225,
                estimated_cost_per_rescue_inr: 4.8,
                active_conversations_count: 4,
                pending_customer_replies_count: 2,
                failed_tms_writes_count: 0,
              },
              charts: {
                by_reason: [{ reason: 'CUSTOMER_NOT_REACHABLE', count: 757 }],
                daily_trend: [{ date: '2026-12-15', ndrs: 200, rescued: 12, rto: 2 }],
                outcome_mix: [{ name: 'Re-attempt Scheduled', value: 7 }],
                by_language: [{ language: 'hinglish', conversations: 5, resolved: 4 }],
                by_brand: [{ brand: 'boAt', total: 201, rescued: 3, rto: 0, open: 198 }],
                hourly_response: [{ hour: '10:00', ndrs: 50, customer_replies: 10, response_rate_pct: 20 }],
              },
              feeds: {
                recent_ndrs: [],
                active_conversations: [],
                pending_replies: [],
                failed_tms_writes: [],
                agent_activity: [],
              },
            }),
        });
      }),
    );
  });

  it('renders StatusBadge cleanly', () => {
    render(<StatusBadge status="reattempt_scheduled" />);
    expect(screen.getByText('reattempt scheduled')).toBeInTheDocument();
  });

  it('renders DashboardShell navigation without crashing', async () => {
    render(<App />);
    expect(screen.getByText('Overview')).toBeInTheDocument();
    expect(screen.getByText('NDR Management')).toBeInTheDocument();
    expect(screen.getByText('Evaluation Center')).toBeInTheDocument();
  });

  it('falls back cleanly to staticAdapter when backend returns 404 HTML', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve({
          ok: false,
          status: 404,
          headers: new Headers({ 'content-type': 'text/html' }),
          json: () => Promise.reject(new Error('not json')),
        }),
      ),
    );
    render(<App />);
    expect(await screen.findByText('Operations Command Overview')).toBeInTheDocument();
    expect(screen.getAllByText(/browser_static_adapter/i).length).toBeGreaterThanOrEqual(1);
  });
});
