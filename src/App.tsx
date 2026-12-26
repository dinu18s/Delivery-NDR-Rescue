import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Award,
  BarChart3,
  Bell,
  ChevronLeft,
  ChevronRight,
  Clock,
  Inbox,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Package,
  Search,
  Settings,
  Sliders,
  User,
  X,
} from 'lucide-react';
import { API_BASE, api, isStaticAdapterActive } from './api/client';
import type { DashboardOverview } from './types';
import { ErrorBoundary } from './components/ErrorBoundary';
import { OverviewPage } from './pages/OverviewPage';
import { NDRManagementPage } from './pages/NDRManagementPage';
import { LiveConversationsPage } from './pages/LiveConversationsPage';
import { CustomerSimulatorPage } from './pages/CustomerSimulatorPage';
import { ShipmentTimelinePage } from './pages/ShipmentTimelinePage';
import { AnalyticsReportsPage } from './pages/AnalyticsReportsPage';
import { BrandConfigPage } from './pages/BrandConfigPage';
import { EvaluationCenterPage } from './pages/EvaluationCenterPage';
import { SettingsPage } from './pages/SettingsPage';
import { StandaloneCustomerChatPage } from './pages/StandaloneCustomerChatPage';

type NavKey =
  | 'overview'
  | 'ndr'
  | 'conversations'
  | 'simulator'
  | 'timeline'
  | 'analytics'
  | 'brands'
  | 'evaluation'
  | 'settings';

const NAV_ITEMS: Array<{ key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'ndr', label: 'NDR Management', icon: Package },
  { key: 'conversations', label: 'Live Conversations', icon: Inbox },
  { key: 'simulator', label: 'Customer Chat Simulator', icon: MessageSquare },
  { key: 'timeline', label: 'Shipment Timeline', icon: Clock },
  { key: 'analytics', label: 'Analytics & Reports', icon: BarChart3 },
  { key: 'brands', label: 'Brand Configuration', icon: Sliders },
  { key: 'evaluation', label: 'Evaluation Center', icon: Award },
  { key: 'settings', label: 'Settings', icon: Settings },
];

export const DashboardShell: React.FC = () => {
  const [activeNav, setActiveNav] = useState<NavKey>('overview');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [selectedBrand, setSelectedBrand] = useState('All Brands');
  const [brands, setBrands] = useState<string[]>([]);
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [loadingOverview, setLoadingOverview] = useState(true);
  const [health, setHealth] = useState<{ ok: boolean; tms_source: string } | null>(null);

  const [globalSearch, setGlobalSearch] = useState('');
  const [notifOpen, setNotifOpen] = useState(false);
  const [focusAwb, setFocusAwb] = useState<string | null>(null);
  const [focusConvId, setFocusConvId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoadingOverview(true);
    try {
      const [ov, hl, br] = await Promise.all([
        api.getOverview(selectedBrand),
        api.getHealth(),
        api.listBrands(),
      ]);
      setOverview(ov);
      setHealth({ ok: hl.ok, tms_source: hl.tms_source });
      setBrands(br.items.map((b) => b.name));
    } catch {
      setHealth({ ok: false, tms_source: 'unreachable' });
    } finally {
      setLoadingOverview(false);
    }
  }, [selectedBrand]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Live WebSocket updates + fallback polling
  useEffect(() => {
    if (isStaticAdapterActive()) {
      return;
    }
    let ws: WebSocket | null = null;
    try {
      const wsBase = API_BASE
        ? API_BASE.replace(/^http/, 'ws')
        : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`;
      ws = new WebSocket(`${wsBase}/ws/updates`);
      ws.onmessage = () => {
        loadData();
      };
    } catch {
      // ignore ws errors
    }
    const timer = window.setInterval(loadData, 20000);
    return () => {
      window.clearInterval(timer);
      ws?.close();
    };
  }, [loadData]);

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!globalSearch.trim()) return;
    setFocusAwb(globalSearch.trim());
    setActiveNav('timeline');
  };

  const openChatForAwb = (awb: string) => {
    setFocusAwb(awb);
    setActiveNav('simulator');
  };

  const openTimelineForAwb = (awb: string) => {
    setFocusAwb(awb);
    setActiveNav('timeline');
  };

  const openConv = (convId: string) => {
    setFocusConvId(convId);
    setActiveNav('conversations');
  };

  const notifCount = overview
    ? overview.kpis.failed_tms_writes_count + overview.kpis.pending_customer_replies_count
    : 0;

  return (
    <div className="min-h-screen bg-[#060b18] text-slate-100 flex">
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={`hidden md:flex flex-col border-r border-slate-800/80 bg-[#080f20]/95 backdrop-blur-xl transition-all duration-200 shrink-0 ${
          sidebarCollapsed ? 'w-[76px]' : 'w-64'
        }`}
      >
        <div className="h-16 px-4 border-b border-slate-800/80 flex items-center justify-between">
          {!sidebarCollapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center text-slate-950 font-extrabold text-sm shrink-0">
                D
              </div>
              <div className="truncate">
                <div className="text-sm font-bold tracking-tight text-slate-100">Dellivery</div>
                <div className="text-[10px] text-cyan-400 font-medium">NDR RESCUE AI</div>
              </div>
            </div>
          )}
          <button
            onClick={() => setSidebarCollapsed((c) => !c)}
            className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-slate-300 cursor-pointer mx-auto md:mx-0"
            title="Toggle sidebar"
          >
            {sidebarCollapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeNav === item.key;
            return (
              <button
                key={item.key}
                onClick={() => setActiveNav(item.key)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                  active
                    ? 'bg-gradient-to-r from-cyan-500/20 to-blue-500/10 text-cyan-300 border border-cyan-500/30'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/50 border border-transparent'
                }`}
                title={item.label}
              >
                <Icon className="w-4 h-4 shrink-0" />
                {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>

        {!sidebarCollapsed && (
          <div className="p-3 border-t border-slate-800/80 text-[11px] text-slate-400">
            <div className="flex items-center gap-2">
              <span className={`w-2 h-2 rounded-full ${health?.ok ? 'bg-emerald-400 animate-pulse' : 'bg-red-400'}`} />
              <span>TMS: {health?.tms_source || 'connecting...'}</span>
            </div>
          </div>
        )}
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileMenuOpen(false)} />
          <div className="relative w-64 bg-[#080f20] border-r border-slate-800 p-4 flex flex-col z-10">
            <div className="flex items-center justify-between mb-4">
              <span className="font-bold text-cyan-300">Dellivery NDR Rescue</span>
              <button onClick={() => setMobileMenuOpen(false)} className="p-1 text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.key}
                    onClick={() => {
                      setActiveNav(item.key);
                      setMobileMenuOpen(false);
                    }}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium ${
                      activeNav === item.key ? 'bg-cyan-500/20 text-cyan-300' : 'text-slate-300'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Navigation */}
        <header className="h-16 border-b border-slate-800/80 bg-[#080f20]/80 backdrop-blur-xl px-4 lg:px-6 flex items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-3 flex-1 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="md:hidden p-2 rounded-lg bg-slate-900 text-slate-300"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>

            <form onSubmit={handleGlobalSearch} className="relative max-w-sm w-full hidden sm:block">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                placeholder="Global AWB lookup (Enter)..."
                className="w-full bg-slate-900/80 border border-slate-700/70 rounded-xl pl-9 pr-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-cyan-400"
              />
            </form>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Live System Status */}
            <div className="hidden lg:flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-900/90 border border-slate-800 text-[11px]">
              <Activity className={`w-3.5 h-3.5 ${health?.ok ? 'text-emerald-400' : 'text-red-400'}`} />
              <span className="text-slate-300">{health?.ok ? 'Live' : 'Offline'}</span>
              <span className="text-slate-600">|</span>
              <span className="font-mono text-cyan-300">{health?.tms_source || '...'}</span>
            </div>

            {/* Brand Selector */}
            <select
              value={selectedBrand}
              onChange={(e) => setSelectedBrand(e.target.value)}
              className="bg-slate-900/90 border border-slate-700/70 rounded-xl px-2.5 py-1.5 text-xs text-slate-100"
              aria-label="Select brand"
            >
              <option value="All Brands">All Brands</option>
              {brands.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative p-2 rounded-xl bg-slate-900/90 border border-slate-800 hover:border-cyan-500/40 text-slate-300 cursor-pointer"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {notifCount > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-orange-500 text-[10px] font-bold text-slate-950 flex items-center justify-center">
                    {notifCount > 9 ? '9+' : notifCount}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 glass-card rounded-2xl p-3 z-40 space-y-2 text-xs">
                  <div className="font-semibold text-slate-100">Operational Alerts</div>
                  <div className="text-slate-400">
                    Failed/Uncertain TMS Writes: {overview?.kpis.failed_tms_writes_count || 0}
                  </div>
                  <div className="text-slate-400">
                    Pending Customer Replies: {overview?.kpis.pending_customer_replies_count || 0}
                  </div>
                </div>
              )}
            </div>

            {/* User Profile */}
            <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-slate-800">
              <div className="w-8 h-8 rounded-full bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center text-cyan-300">
                <User className="w-4 h-4" />
              </div>
              <div className="text-left leading-tight">
                <div className="text-xs font-medium text-slate-100">Fatima S.</div>
                <div className="text-[10px] text-slate-400">NDR Ops Lead</div>
              </div>
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          {isStaticAdapterActive() && (
            <div className="mb-4 px-4 py-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex flex-wrap items-center justify-between gap-2">
              <span>
                <strong>Static Browser Adapter Mode:</strong> Running in-browser demo dataset &amp; multilingual AI simulator
                (no live Python FastAPI backend reachable on this static host).
              </span>
              <span className="font-mono text-[11px] text-amber-300">browser_static_adapter</span>
            </div>
          )}
          {activeNav === 'overview' && (
            <OverviewPage
              data={overview}
              loading={loadingOverview}
              onRefresh={loadData}
              onRetryOp={async (id) => {
                await api.retryTmsOp(id);
                loadData();
              }}
              onOpenAwb={openTimelineForAwb}
              onOpenConv={openConv}
            />
          )}
          {activeNav === 'ndr' && (
            <NDRManagementPage
              selectedBrand={selectedBrand}
              brands={brands}
              onStartChat={openChatForAwb}
              onViewTimeline={openTimelineForAwb}
            />
          )}
          {activeNav === 'conversations' && (
            <LiveConversationsPage
              initialConvId={focusConvId}
              selectedBrand={selectedBrand}
              onViewTimeline={openTimelineForAwb}
            />
          )}
          {activeNav === 'simulator' && <CustomerSimulatorPage initialAwb={focusAwb} />}
          {activeNav === 'timeline' && <ShipmentTimelinePage initialAwb={focusAwb} />}
          {activeNav === 'analytics' && <AnalyticsReportsPage overview={overview} />}
          {activeNav === 'brands' && <BrandConfigPage />}
          {activeNav === 'evaluation' && <EvaluationCenterPage />}
          {activeNav === 'settings' && <SettingsPage />}
        </main>
      </div>
    </div>
  );
};

export function App() {
  const isStandaloneChat =
    typeof window !== 'undefined' &&
    (window.location.pathname === '/chat' || window.location.pathname.endsWith('/chat'));
  return <ErrorBoundary>{isStandaloneChat ? <StandaloneCustomerChatPage /> : <DashboardShell />}</ErrorBoundary>;
}

export default App;
