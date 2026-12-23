import type { ReactNode } from "react";
import {
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Onboarding from "./pages/Onboarding";
import BusinessSelection from "./pages/BusinessSelection";
import Dashboard from "./App";
import EmailAction from "./pages/EmailAction";
import OtpVerification from "./pages/OtpVerification";

function LoadingScreen() {
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: "12px",
        background: "#080d18",
        color: "#f8fafc",
        fontFamily: "DM Sans, sans-serif",
      }}
    >
      <div style={{ fontSize: "30px", fontWeight: 800 }}>
        DAJIS<span style={{ color: "#f97316" }}>.</span>
      </div>

      <p style={{ color: "#94a3b8", fontSize: "14px" }}>
        Restoring your session...
      </p>
    </div>
  );
}

function GuestRoute({ children }: { children: ReactNode }) {
  const {
    isAuthenticated,
    isLoading,
    businesses,
    activeBusiness,
  } = useAuth();

  if (isLoading) {
    return <LoadingScreen />;
  }

  if (!isAuthenticated) {
    return children;
  }

  if (businesses.length === 0) {
    return <Navigate to="/onboarding" replace />;
  }

  if (businesses.length > 1 && !activeBusiness) {
    return <Navigate to="/select-business" replace />;
  }

  return <Navigate to="/dashboard" replace />;
}

function ProtectedRoutes() {
  const {
    isAuthenticated,
    isLoading,
    businesses,
    activeBusiness,
  } = useAuth();

  const location = useLocation();

  if (isLoading) {
    return <LoadingScreen />;
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname }}
      />
    );
  }

  if (
    businesses.length === 0 &&
    location.pathname !== "/onboarding"
  ) {
    return <Navigate to="/onboarding" replace />;
  }

  if (
    businesses.length > 1 &&
    !activeBusiness &&
    location.pathname !== "/select-business" &&
    location.pathname !== "/onboarding"
  ) {
    return <Navigate to="/select-business" replace />;
  }

  if (
    location.pathname === "/select-business" &&
    businesses.length < 2
  ) {
    return (
      <Navigate
        to={businesses.length === 0 ? "/onboarding" : "/dashboard"}
        replace
      />
    );
  }

  return <Outlet />;
}

export default function AppRouter() {
  return (
    <Routes>
      <Route
        path="/"
        element={<Navigate to="/login" replace />}
      />

      <Route
        path="/login"
        element={
          <GuestRoute>
            <Login />
          </GuestRoute>
        }
      />

      <Route
        path="/register"
        element={
          <GuestRoute>
            <Register />
          </GuestRoute>
        }
      />
      <Route path="/check-email" element={<OtpVerification />} />
      <Route path="/verify-email" element={<EmailAction mode="verify" />} />
      <Route path="/forgot-password" element={<EmailAction mode="forgot" />} />
      <Route path="/reset-password" element={<EmailAction mode="reset" />} />

      <Route element={<ProtectedRoutes />}>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route
          path="/select-business"
          element={<BusinessSelection />}
        />
        <Route path="/dashboard/*" element={<Dashboard />} />
      </Route>

      <Route
        path="*"
        element={<Navigate to="/" replace />}
      />
    </Routes>
  );
}
