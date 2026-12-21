import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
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
  Compass,
  Database,
  FileText,
  Globe,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Network,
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
  {
    heading: "WORKSPACE",
    items: [
      { name: "Overview", icon: LayoutDashboard },
      { name: "Owner Briefings", icon: Sparkles },
      { name: "Sales Intelligence", icon: ShoppingCart },
      { name: "Inventory Intelligence", icon: Package },
      { name: "Inventory 2.0", icon: Package },
      { name: "Customer Intelligence", icon: Users },
      { name: "Customer 2.0 (RFM)", icon: Users },
    ],
  },
  {
    heading: "INTELLIGENCE",
    items: [
      { name: "Predictive Intelligence", icon: Brain },
      { name: "Advanced Forecasting", icon: Brain },
      { name: "Pricing Intelligence", icon: Tag },
      { name: "Market Intelligence", icon: Globe },
      { name: "Competitor Discovery", icon: Compass },
      { name: "Sentiment Analysis", icon: MessageSquare },
      { name: "Recommendations", icon: Lightbulb },
    ],
  },
  {
    heading: "AI & PROACTIVE",
    items: [
      { name: "AI Business Advisor", icon: Activity },
      { name: "Multi-Intelligence", icon: Network },
      { name: "Voice Companion", icon: Mic },
      { name: "Alerts & Notifications", icon: Bell },
      { name: "Proactive Monitoring", icon: Activity },
    ],
  },
  {
    heading: "DATA & PLATFORM",
    items: [
      { name: "Data Integrations", icon: Plug },
      { name: "Data Imports", icon: Database },
      { name: "Data Quality", icon: ShieldCheck },
      { name: "Reports", icon: FileText },
      { name: "Organization & Stores", icon: Building2 },
      { name: "Settings & Security", icon: Settings },
    ],
  },
];

function App() {
  const { activeBusiness, signOut } = useAuth();
  const navigate = useNavigate();

  const businessName = activeBusiness?.name ?? "Your business";
  const businessId = activeBusiness?.id;

  const [activePage, setActivePage] = useState("Overview");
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
    switch (activePage) {
      case "Overview":
        return <Overview />;
      case "Owner Briefings":
      case "Proactive Monitoring":
        return <BriefingsAndMonitoring />;
      case "Sales Intelligence":
        return <SalesIntelligence />;
      case "Inventory Intelligence":
        return <InventoryIntelligence />;
      case "Inventory 2.0":
        return <AdvancedInventoryPanel />;
      case "Customer Intelligence":
        return <CustomerIntelligence />;
      case "Customer 2.0 (RFM)":
        return <CustomerIntelligenceV2Panel />;
      case "Predictive Intelligence":
        return <PredictiveIntelligence />;
      case "Advanced Forecasting":
        return <AdvancedForecastingPanel />;
      case "Pricing Intelligence":
        return <PricingIntelligence />;
      case "Market Intelligence":
        return <MarketIntelligence />;
      case "Competitor Discovery":
        return <CompetitorDiscovery />;
      case "Sentiment Analysis":
        return <SentimentAnalysis />;
      case "Recommendations":
        return <DecisionHub />;
      case "AI Business Advisor":
        return <Assistant />;
      case "Multi-Intelligence":
        return <CollaborationHub />;
      case "Voice Companion":
        return <VoiceCompanion />;
      case "Alerts & Notifications":
        return <AlertsCenter onCountChange={setOpenAlertCount} />;
      case "Data Integrations":
        return <DataIntegrations />;
      case "Data Imports":
        return <Imports />;
      case "Data Quality":
        return <DataQualityHub />;
      case "Reports":
        return <Reports />;
      case "Organization & Stores":
        return <OrganizationStores />;
      case "Settings & Security":
        return <TeamManagement />;
      default:
        return <Overview />;
    }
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
                const isAlerts = item.name === "Alerts & Notifications";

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
              onClick={() => setActivePage("Voice Companion")}
              title="Open Multilingual Voice Companion"
            >
              <Mic size={14} /> Voice
            </button>

            <button
              type="button"
              className="v2-btn"
              style={{ padding: "6px 11px", fontSize: 11, position: "relative" }}
              onClick={() => setActivePage("Alerts & Notifications")}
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
