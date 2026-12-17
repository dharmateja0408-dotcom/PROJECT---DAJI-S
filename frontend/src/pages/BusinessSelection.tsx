import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import "./Auth.css";

export default function BusinessSelection() {
  const { businesses, selectBusiness } = useAuth();
  const navigate = useNavigate();

  function handleSelect(business: (typeof businesses)[number]) {
    selectBusiness(business);
    navigate("/dashboard");
  }

  return (
    <div className="auth-page">
      <div className="auth-card business-selection-card">
        <div className="auth-brand">DAJIS<span>.</span></div>

        <h1>Select your business</h1>
        <p className="auth-subtitle">
          Choose the business workspace you want to access.
        </p>

        <div className="business-list">
          {businesses.map((business) => (
            <button
              key={business.id}
              type="button"
              className="business-option"
              onClick={() => handleSelect(business)}
            >
              <span className="business-option-icon">B</span>

              <span className="business-option-details">
                <strong>{business.name}</strong>
                <small>
                  {business.business_type.replace("_", " ")}
                </small>
              </span>

              <span className="business-option-arrow">→</span>
            </button>
          ))}
        </div>

        <button
          type="button"
          className="add-business-button"
          onClick={() => navigate("/onboarding")}
        >
          + Add another business
        </button>
      </div>
    </div>
  );
}
