import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import BackendStatus from "./components/BackendStatus";
import { useAuth } from "./auth/AuthContext";
import { getAlerts } from "./lib/dajisV2";

import Overview from "./pages/Overview";
import SalesIntelligence from "./pages/SalesIntelligence";
import InventoryIntelligence from "./pages/InventoryIntelligence";
import AdvancedInventoryPanel from "./pages/AdvancedInventoryPanel";
import CustomerIntelligence from "./pages/CustomerIntelligence";
import CustomerIntelligenceV2Panel from "./pages/CustomerIntelligenceV2Panel";
import SentimentAnalysis from "./pages/SentimentAnalysis";
import PredictiveIntelligence from "./pages/PredictiveIntelligence";
import AdvancedForecastingPanel from "./pages/AdvancedForecastingPanel";
import PricingIntelligence from "./pages/PricingIntelligence";
import MarketIntelligence from "./pages/MarketIntelligence";
import CompetitorDiscovery from "./pages/CompetitorDiscovery";
import DecisionHub from "./pages/DecisionHub";
import Assistant from "./pages/Assistant";
import CollaborationHub from "./pages/CollaborationHub";
import VoiceCompanion from "./pages/VoiceCompanion";
import BriefingsAndMonitoring from "./pages/BriefingsAndMonitoring";
import AlertsCenter from "./pages/AlertsCenter";
import DataIntegrations from "./pages/DataIntegrations";
import DataQualityHub from "./pages/DataQualityHub";
import Imports from "./pages/Imports";
import Reports from "./pages/Reports";
import OrganizationStores from "./pages/OrganizationStores";
import TeamManagement from "./pages/TeamManagement";

import {
  Activity,
  Bell,
  Brain,
  Building2,
  Database,
  FileText,
  Globe,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Package,
  Plug,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Tag,
  Users,
  X,
} from "lucide-react";

import "./App.css";
import "./pages/DajisV2.css";

const navigation = [
  { heading: "WORKSPACE", items: [{ name: "Overview", icon: LayoutDashboard }] },
  { heading: "BUSINESS INTELLIGENCE", items: [
    { name: "Sales Intelligence", icon: ShoppingCart },
    { name: "Inventory Intelligence", icon: Package },
    { name: "Customer Intelligence", icon: Users },
    { name: "Predictive Intelligence & Forecasting", icon: Brain },
    { name: "Pricing Intelligence", icon: Tag },
    { name: "Market & Competitor Intelligence", icon: Globe },
    { name: "Sentiment Analysis", icon: MessageSquare },
    { name: "Recommendations", icon: Lightbulb },
  ] },
  { heading: "DAJIS ASSISTANT", items: [{ name: "DAJIS Chat", icon: Sparkles }] },
  { heading: "PROACTIVE BUSINESS", items: [{ name: "Proactive Business Center", icon: Activity }] },
  { heading: "DATA & PLATFORM", items: [
    { name: "Data Integrations", icon: Plug }, { name: "Data Imports", icon: Database },
    { name: "Data Quality", icon: ShieldCheck }, { name: "Reports", icon: FileText },
    { name: "Organization & Stores", icon: Building2 }, { name: "Settings & Security", icon: Settings },
  ] },
];

const pages: Record<string, [string, React.ComponentType<{ onCountChange?: (count: number) => void }> ][]> = {
  "Overview": [["Overview", Overview]],
  "Sales Intelligence": [["Sales Intelligence", SalesIntelligence]],
  "Inventory Intelligence": [["Inventory Intelligence", InventoryIntelligence], ["Advanced Inventory", AdvancedInventoryPanel]],
  "Customer Intelligence": [["Customer Intelligence", CustomerIntelligence], ["RFM & Segments", CustomerIntelligenceV2Panel]],
  "Predictive Intelligence & Forecasting": [["Predictive Intelligence", PredictiveIntelligence], ["Advanced Forecasting", AdvancedForecastingPanel]],
  "Pricing Intelligence": [["Pricing Intelligence", PricingIntelligence]],
  "Market & Competitor Intelligence": [["Market Intelligence", MarketIntelligence], ["Competitor Discovery", CompetitorDiscovery]],
  "Sentiment Analysis": [["Sentiment Analysis", SentimentAnalysis]],
  "Recommendations": [["Recommendations", DecisionHub]],
  "DAJIS Chat": [["Chat", Assistant], ["Multi-Intelligence", CollaborationHub], ["Voice Companion", VoiceCompanion]],
  "Proactive Business Center": [["Owner Briefings", BriefingsAndMonitoring], ["Alerts", AlertsCenter]],
  "Data Integrations": [["Data Integrations", DataIntegrations]],
  "Data Imports": [["Data Imports", Imports]],
  "Data Quality": [["Data Quality", DataQualityHub]],
  "Reports": [["Reports", Reports]],
  "Organization & Stores": [["Organization & Stores", OrganizationStores]],
  "Settings & Security": [["Team & Security", TeamManagement]],
};
const aliases: Record<string, [string, number]> = {
  "inventory-2.0": ["Inventory Intelligence", 1],
  "inventory-2-0": ["Inventory Intelligence", 1],
  "customer-2.0-(rfm)": ["Customer Intelligence", 1],
  "customer-2-0-rfm": ["Customer Intelligence", 1],
  "predictive-intelligence": ["Predictive Intelligence & Forecasting", 0],
  "advanced-forecasting": ["Predictive Intelligence & Forecasting", 1],
  "market-intelligence": ["Market & Competitor Intelligence", 0],
  "competitor-discovery": ["Market & Competitor Intelligence", 1],
  "ai-business-advisor": ["DAJIS Chat", 0], "multi-intelligence": ["DAJIS Chat", 1],
  "voice-companion": ["DAJIS Chat", 2],
  "owner-briefings": ["Proactive Business Center", 0],
  "proactive-monitoring": ["Proactive Business Center", 0],
  "alerts-notifications": ["Proactive Business Center", 1],
};
const slug = (name: string) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

function App() {
  const { activeBusiness, signOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const businessName = activeBusiness?.name ?? "Your business";
  const businessId = activeBusiness?.id;

  const segment = location.pathname.split("/")[2] || "overview";
  const alias = aliases[segment];
  const activePage = alias?.[0] ?? Object.keys(pages).find(name => slug(name) === segment) ?? "Overview";
  const tabs = pages[activePage];
  const requestedTab = Number(new URLSearchParams(location.search).get("tab") || 0);
  const tab = alias?.[1] ?? (Number.isInteger(requestedTab) && requestedTab >= 0 && requestedTab < tabs.length ? requestedTab : 0);
  const setActivePage = (name: string, index = 0) => {
    navigate(`/dashboard/${slug(name)}${index ? `?tab=${index}` : ""}`);
  };
  useEffect(() => {
    window.scrollTo(0, 0);
    if (alias) navigate(`/dashboard/${slug(activePage)}${tab ? `?tab=${tab}` : ""}`, { replace: true });
  }, [location.pathname, location.search, activePage, tab, alias, navigate]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [openAlertCount, setOpenAlertCount] = useState(0);

  useEffect(() => {
    if (!businessId) return;
    getAlerts(businessId, { status: "open" })
      .then((res) => setOpenAlertCount(res.open_count ?? 0))
      .catch(() => {});
  }, [businessId]);

  async function handleSignOut() {
    try {
      await signOut();
    } catch (error) {
      console.error("DAJIS server logout failed:", error);
    } finally {
      navigate("/login", { replace: true });
    }
  }

  function renderPage() {
    const Page = tabs[tab][1];
    return <>
      {tabs.length > 1 && <nav className="v2-tabs" aria-label={activePage}>
        {tabs.map(([label], index) => <button key={label} className={`v2-tab ${tab === index ? "active" : ""}`}
          aria-current={tab === index ? "page" : undefined} onClick={() => setActivePage(activePage, index)}>{label}</button>)}
      </nav>}
      <Page key={`${businessId}-${activePage}-${tab}`} onCountChange={setOpenAlertCount} />
    </>;
  }

  return (
    <div className="app-shell">
      {sidebarOpen && (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark">D</div>

          <div>
            <div className="brand-name">DAJIS</div>
            <div className="brand-caption">RETAIL INTELLIGENCE 2.0</div>
          </div>

          <button
            className="mobile-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X size={19} />
          </button>
        </div>

        <div className="business-selector">
          <div className="business-icon">
            {businessName.charAt(0).toUpperCase()}
          </div>

          <div className="business-info">
            <span className="muted-label">ORGANIZATION</span>
            <strong>{businessName}</strong>
          </div>
        </div>

        <nav className="sidebar-navigation">
          {navigation.map((group) => (
            <div className="nav-group" key={group.heading}>
              <div className="nav-heading">{group.heading}</div>

              {group.items.map((item) => {
                const Icon = item.icon;
                const isAlerts = item.name === "Proactive Business Center";

                return (
                  <button
                    key={item.name}
                    className={`nav-item ${activePage === item.name ? "active" : ""}`}
                    onClick={() => {
                      setActivePage(item.name);
                      setSidebarOpen(false);
                    }}
                  >
                    <Icon size={17} strokeWidth={1.8} />
                    <span style={{ flex: 1 }}>{item.name}</span>
                    {isAlerts && openAlertCount > 0 && (
                      <span
                        style={{
                          background: "#f58235",
                          color: "#16100b",
                          borderRadius: 999,
                          padding: "1px 7px",
                          fontSize: 10,
                          fontWeight: 800,
                        }}
                      >
                        {openAlertCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button type="button" className="sidebar-logout" onClick={handleSignOut}>
            <LogOut size={17} />
            <span>Sign out</span>
          </button>

          <BackendStatus />

          <div className="sidebar-version">DAJIS v2.0.0 · Autonomous BI</div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={21} />
          </button>

          <div className="breadcrumb">
            <span>DAJIS 2.0</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-actions">
            <button
              type="button"
              className="v2-btn"
              style={{ padding: "6px 11px", fontSize: 11 }}
              onClick={() => setActivePage("DAJIS Chat", 2)}
              title="Open Multilingual Voice Companion"
            >
              <Mic size={14} /> Voice
            </button>

            <button
              type="button"
              className="v2-btn"
              style={{ padding: "6px 11px", fontSize: 11, position: "relative" }}
              onClick={() => setActivePage("Proactive Business Center", 1)}
              title="Smart Alerts & Notifications"
            >
              <Bell size={14} /> Alerts{openAlertCount > 0 ? ` (${openAlertCount})` : ""}
            </button>

            <div className="demo-status">
              <span className="status-dot" />
              {activeBusiness?.membership_role?.toUpperCase() || "WORKSPACE"}
            </div>
          </div>
        </header>

        <div className="page-content">
          {renderPage()}

          <footer className="page-footer">
            <span>DAJIS 2.0 · Autonomous Retail Business Intelligence</span>
            <span>Zero-hallucination evidence-backed platform · v2.0.0</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;
