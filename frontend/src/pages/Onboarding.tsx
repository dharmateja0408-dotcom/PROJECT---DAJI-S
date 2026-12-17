import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";
import { useAuth } from "../auth/AuthContext";
import "./Auth.css";

export default function Onboarding() {
  const { createBusiness } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [businessType, setBusinessType] = useState("supermarket");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);

    try {
      await createBusiness({
        name,
        business_type: businessType,
        timezone: "Asia/Kolkata",
      });

      navigate("/dashboard");
    } catch (err) {
      if (axios.isAxiosError(err)) {
        const detail = err.response?.data?.detail;
        setError(
          typeof detail === "string"
            ? detail
            : "Could not register your business. Please try again."
        );
      } else {
        setError("Something went wrong. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">DAJIS<span>.</span></div>

        <h1>Set up your business</h1>
        <p className="auth-subtitle">
          Tell us about your store so DAJIS can organise your business data.
        </p>

        <form onSubmit={handleSubmit}>
          <label htmlFor="businessName">Business name</label>
          <input
            id="businessName"
            type="text"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. GreenBasket Supermarket"
            minLength={2}
            maxLength={160}
            required
          />

          <label htmlFor="businessType">Business type</label>
          <select
            id="businessType"
            value={businessType}
            onChange={(event) => setBusinessType(event.target.value)}
          >
            <option value="supermarket">Supermarket</option>
            <option value="grocery_store">Grocery store</option>
          </select>

          <label htmlFor="timezone">Business timezone</label>
          <input
            id="timezone"
            type="text"
            value="Asia/Kolkata (IST)"
            disabled
          />

          {error && <div className="auth-error">{error}</div>}

          <button type="submit" disabled={loading}>
            {loading ? "Setting up business..." : "Create business"}
          </button>
        </form>
      </div>
    </div>
  );
}
