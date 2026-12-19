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

import {
  Activity,
  ArrowUpRight,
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

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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

const salesData = [
  { day: "01 Dec", sales: 18000 },
  { day: "03 Dec", sales: 25000 },
  { day: "05 Dec", sales: 22000 },
  { day: "07 Dec", sales: 32000 },
  { day: "09 Dec", sales: 28000 },
  { day: "11 Dec", sales: 39000 },
  { day: "13 Dec", sales: 35000 },
  { day: "15 Dec", sales: 46000 },
];

const categories = [
  { name: "Groceries", percentage: 82, amount: "₹1.82L" },
  { name: "Beverages", percentage: 65, amount: "₹1.24L" },
  { name: "Dairy", percentage: 48, amount: "₹92K" },
  { name: "Personal Care", percentage: 32, amount: "₹64K" },
];

const transactions = [
  {
    id: "#TXN-1024",
    product: "Grocery essentials",
    date: "15 Dec, 10:42 AM",
    amount: "₹2,450",
    status: "Completed",
  },
  {
    id: "#TXN-1023",
    product: "Beverages",
    date: "15 Dec, 10:18 AM",
    amount: "₹1,280",
    status: "Completed",
  },
  {
    id: "#TXN-1022",
    product: "Dairy products",
    date: "15 Dec, 09:56 AM",
    amount: "₹860",
    status: "Completed",
  },
];

const metrics = [
  {
    label: "Total Revenue",
    value: "₹4.82L",
    change: "+12.8%",
    description: "vs previous period",
    icon: ShoppingCart,
    positive: true,
  },
  {
    label: "Total Orders",
    value: "1,284",
    change: "+8.4%",
    description: "vs previous period",
    icon: Package,
    positive: true,
  },
  {
    label: "Average Order Value",
    value: "₹375",
    change: "+4.2%",
    description: "vs previous period",
    icon: Activity,
    positive: true,
  },
  {
    label: "Low-stock Products",
    value: "12",
    change: "Needs attention",
    description: "sample inventory alerts",
    icon: Brain,
    positive: false,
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
              Demo environment
            </div>

            <div className="topbar-divider" />

            <div className="date-label">
              <CalendarDays size={17} />
              <span>Last 30 days</span>
              <ChevronDown size={15} />
            </div>
          </div>
        </header>

        <div className="page-content">
          {isOverview ? (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">
                    YOUR BUSINESS AT A GLANCE
                  </div>

                  <h1>Business Overview</h1>

                  <p>
                    Monitor performance and discover opportunities
                    in your retail business.
                  </p>
                </div>

                <div className="sample-badge">
                  <span className="sample-dot" />
                  Illustrative demo data
                </div>
              </section>

              <section className="metrics-grid">
                {metrics.map((metric) => {
                  const Icon = metric.icon;

                  return (
                    <article className="metric-card" key={metric.label}>
                      <div className="metric-top">
                        <span>{metric.label}</span>

                        <div className="metric-icon">
                          <Icon size={19} />
                        </div>
                      </div>

                      <div className="metric-value">
                        {metric.value}
                      </div>

                      <div
                        className={`metric-change ${
                          metric.positive ? "positive" : "warning"
                        }`}
                      >
                        {metric.positive ? (
                          <ArrowUpRight size={15} />
                        ) : (
                          <Activity size={15} />
                        )}

                        <strong>{metric.change}</strong>
                        <span>{metric.description}</span>
                      </div>
                    </article>
                  );
                })}
              </section>

              <section className="dashboard-grid">
                <article className="panel sales-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Sales Performance</h2>
                      <p>Illustrative daily revenue trend</p>
                    </div>

                    <span className="panel-tag">DEMO</span>
                  </div>

                  <div className="chart-summary">
                    <div>
                      <span className="muted-label">
                        SAMPLE REVENUE
                      </span>

                      <strong>₹4,82,000</strong>
                    </div>

                    <span className="trend-positive">
                      <ArrowUpRight size={16} /> 12.8%
                    </span>
                  </div>

                  <div className="chart-container">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={salesData}>
                        <defs>
                          <linearGradient
                            id="salesFill"
                            x1="0"
                            y1="0"
                            x2="0"
                            y2="1"
                          >
                            <stop
                              offset="0%"
                              stopColor="#f58235"
                              stopOpacity={0.28}
                            />

                            <stop
                              offset="100%"
                              stopColor="#f58235"
                              stopOpacity={0}
                            />
                          </linearGradient>
                        </defs>

                        <CartesianGrid
                          stroke="#252b37"
                          strokeDasharray="4 5"
                          vertical={false}
                        />

                        <XAxis
                          dataKey="day"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fill: "#858d9c", fontSize: 11 }}
                          dy={10}
                        />

                        <YAxis
                          axisLine={false}
                          tickLine={false}
                          tick={{ fill: "#858d9c", fontSize: 11 }}
                          tickFormatter={(value) => `₹${value / 1000}k`}
                          width={48}
                        />

                        <Tooltip
                          contentStyle={{
                            background: "#171c27",
                            border: "1px solid #303747",
                            borderRadius: "10px",
                          }}
                          labelStyle={{ color: "#aeb7c6" }}
                          formatter={(value) => [
                            `₹${Number(value).toLocaleString("en-IN")}`,
                            "Sales",
                          ]}
                        />

                        <Area
                          type="monotone"
                          dataKey="sales"
                          stroke="#f58235"
                          strokeWidth={2.5}
                          fill="url(#salesFill)"
                          activeDot={{
                            r: 5,
                            fill: "#f58235",
                            stroke: "#171c27",
                          }}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="panel category-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Category Performance</h2>
                      <p>Sample sales distribution</p>
                    </div>

                    <span className="panel-tag">DEMO</span>
                  </div>

                  <div className="category-list">
                    {categories.map((category) => (
                      <div
                        className="category-item"
                        key={category.name}
                      >
                        <div className="category-details">
                          <span>{category.name}</span>
                          <strong>{category.amount}</strong>
                        </div>

                        <div className="progress-track">
                          <div
                            className="progress-fill"
                            style={{
                              width: `${category.percentage}%`,
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="category-footer">
                    Illustrative category figures · Not connected to a store
                  </div>
                </article>
              </section>

              <section className="bottom-grid">
                <article className="panel transactions-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Recent Transactions</h2>
                      <p>Example retail transactions</p>
                    </div>

                    <span className="panel-tag">DEMO</span>
                  </div>

                  <div className="transaction-table">
                    <div className="table-row table-header">
                      <span>TRANSACTION</span>
                      <span>DATE</span>
                      <span>AMOUNT</span>
                      <span>STATUS</span>
                    </div>

                    {transactions.map((transaction) => (
                      <div
                        className="table-row"
                        key={transaction.id}
                      >
                        <div className="transaction-name">
                          <strong>{transaction.id}</strong>
                          <span>{transaction.product}</span>
                        </div>

                        <span className="transaction-date">
                          {transaction.date}
                        </span>

                        <strong>{transaction.amount}</strong>

                        <span className="completed-status">
                          {transaction.status}
                        </span>
                      </div>
                    ))}
                  </div>
                </article>

                <article className="panel insight-panel">
                  <div className="panel-heading">
                    <div>
                      <h2>DAJIS Intelligence</h2>
                      <p>Platform capabilities preview</p>
                    </div>

                    <div className="intelligence-icon">
                      <Brain size={19} />
                    </div>
                  </div>

                  <div className="insight-content">
                    <div className="insight-symbol">
                      <Lightbulb size={21} />
                    </div>

                    <div>
                      <strong>Connected business intelligence</strong>

                      <p>
                        DAJIS will combine sales, customer sentiment,
                        market signals and predictions to support
                        business decisions.
                      </p>
                    </div>
                  </div>

                  <div className="insight-footer">
                    <span className="status-dot" />
                    Intelligence engines are being developed
                  </div>
                </article>
              </section>
            </>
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
