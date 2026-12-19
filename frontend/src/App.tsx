import { useState } from "react";
import { useNavigate } from "react-router-dom";
import BackendStatus from "./components/BackendStatus";
import { useAuth } from "./auth/AuthContext";
import TeamManagement from "./pages/TeamManagement";
import Imports from "./pages/Imports";
import SalesIntelligence from "./pages/SalesIntelligence";
import InventoryIntelligence from "./pages/InventoryIntelligence";
import CustomerIntelligence from "./pages/CustomerIntelligence";
import SentimentAnalysis from "./pages/SentimentAnalysis";
import PredictiveIntelligence from "./pages/PredictiveIntelligence";
import DecisionHub from "./pages/DecisionHub";
import MarketIntelligence from "./pages/MarketIntelligence";
import Assistant from "./pages/Assistant";
import Reports from "./pages/Reports";
import Overview from "./pages/Overview";

import {
  Activity,
  Brain,
  CalendarDays,
  ChevronDown,
  Database,
  FileText,
  Globe,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquare,
  Package,
  Settings,
  ShoppingCart,
  Users,
  X,
} from "lucide-react";

import "./App.css";

const navigation = [
  {
    heading: "WORKSPACE",
    items: [
      { name: "Overview", icon: LayoutDashboard },
      { name: "Sales Intelligence", icon: ShoppingCart },
      { name: "Inventory Intelligence", icon: Package },
      { name: "Customer Intelligence", icon: Users },
    ],
  },
  {
    heading: "INTELLIGENCE",
    items: [
      { name: "Sentiment Analysis", icon: MessageSquare },
      { name: "Market Intelligence", icon: Globe },
      { name: "Predictive Intelligence", icon: Brain },
      { name: "Recommendations", icon: Lightbulb },
    ],
  },
  {
    heading: "MANAGEMENT",
    items: [
      { name: "DAJIS AI Assistant", icon: Activity },
      { name: "Data Imports", icon: Database },
      { name: "Reports", icon: FileText },
      { name: "Settings", icon: Settings },
    ],
  },
];

function App() {
  const { activeBusiness, signOut } = useAuth();
  const navigate = useNavigate();

  const businessName = activeBusiness?.name ?? "Your business";

  const [activePage, setActivePage] = useState("Overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const isOverview = activePage === "Overview";

  async function handleSignOut() {
  try {
    await signOut();
  } catch (error) {
    console.error("DAJIS server logout failed:", error);
  } finally {
    navigate("/login", { replace: true });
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
            <div className="brand-caption">RETAIL INTELLIGENCE</div>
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
            <span className="muted-label">YOUR BUSINESS</span>
            <strong>{businessName}</strong>
          </div>

          <ChevronDown size={16} />
        </div>

        <nav className="sidebar-navigation">
          {navigation.map((group) => (
            <div className="nav-group" key={group.heading}>
              <div className="nav-heading">{group.heading}</div>

              {group.items.map((item) => {
                const Icon = item.icon;

                return (
                  <button
                    key={item.name}
                    className={`nav-item ${
                      activePage === item.name ? "active" : ""
                    }`}
                    onClick={() => {
                      setActivePage(item.name);
                      setSidebarOpen(false);
                    }}
                  >
                    <Icon size={18} strokeWidth={1.8} />
                    <span>{item.name}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button
            type="button"
            className="sidebar-logout"
            onClick={handleSignOut}
          >
            <LogOut size={17} />
            <span>Sign out</span>
          </button>

          <BackendStatus />

          <div className="sidebar-version">
            DAJIS v0.1.0 · Preview
          </div>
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
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-actions">
            <div className="demo-status">
              <span className="status-dot" />
              Business workspace
            </div>

            <div className="topbar-divider" />

            <div className="date-label">
              <CalendarDays size={17} />
              <span>Imported data</span>
              <ChevronDown size={15} />
            </div>
          </div>
        </header>

        <div className="page-content">
          {isOverview ? (
            <Overview />
          ) : activePage === "Market Intelligence" ? (
            <MarketIntelligence />
          ) : activePage === "Recommendations" ? (
            <DecisionHub />
          ) : activePage === "Predictive Intelligence" ? (
            <PredictiveIntelligence />
          ) : activePage === "Sentiment Analysis" ? (
            <SentimentAnalysis />
          ) : activePage === "Customer Intelligence" ? (
            <CustomerIntelligence />
          ) : activePage === "Inventory Intelligence" ? (
            <InventoryIntelligence />
          ) : activePage === "Sales Intelligence" ? (
            <SalesIntelligence />
          ) : activePage === "Data Imports" ? (
            <Imports />
          ) : activePage === "Reports" ? (
            <Reports />
          ) : activePage === "DAJIS AI Assistant" ? (
            <Assistant />
          ) : activePage === "Settings" ? (
            <TeamManagement />
          ) : (
            <section className="placeholder-page panel">
              <div className="placeholder-icon">
                <Activity size={30} />
              </div>

              <span className="eyebrow">DAJIS MODULE</span>

              <h1>{activePage}</h1>

              <p>
                This module is part of the DAJIS architecture and
                will be implemented in its development milestone.
              </p>

              <button
                className="primary-button"
                onClick={() => setActivePage("Overview")}
              >
                Return to Overview
              </button>
            </section>
          )}

          <footer className="page-footer">
            <span>DAJIS · Retail Business Intelligence</span>
            <span>Local development preview · v0.1.0</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default App;
