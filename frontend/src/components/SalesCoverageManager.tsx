import { useEffect, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  FileCheck2,
  History,
  LoaderCircle,
  LockKeyhole,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  createSalesCoverageDeclaration,
  getSalesCoverageDeclarations,
  revokeSalesCoverageDeclaration,
  type SalesCoverageDeclaration,
} from "../lib/salesCoverage";
import "./SalesCoverageManager.css";

type MembershipRole = "owner" | "manager" | "analyst" | "viewer";

interface SalesCoverageManagerProps {
  businessId: string;
  businessTimezone: string;
  membershipRole: MembershipRole;
  onCoverageChanged: () => void;
}

function errorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (error.response?.status === 401) {
      return "Your session has expired. Please sign in again.";
    }

    if (error.response?.status === 403) {
      return "Your business role does not permit this coverage operation.";
    }

    if (error.response?.status === 409) {
      return "This declaration has already been revoked. Refresh the history.";
    }

    if (error.response?.status === 422) {
      return "The server rejected the dates or declaration details. Check the selected period.";
    }

    if (!error.response) {
      return "Could not connect to the DAJIS backend.";
    }
  }

  return error instanceof Error
    ? error.message
    : "An unexpected error occurred.";
}

function dateInTimezone(timezone: string): string {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date());

    const values = Object.fromEntries(
      parts.map((part) => [part.type, part.value]),
    );

    return `${values.year}-${values.month}-${values.day}`;
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function formatDate(value: string): string {
  const [year, month, day] = value.split("-").map(Number);

  if (!year || !month || !day) {
    return value;
  }

  return new Date(year, month - 1, day).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function formatDateTime(value: string): string {
  const parsed = new Date(value);

  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function declarationStatus(
  declaration: SalesCoverageDeclaration,
  businessTimezone: string,
): "Active" | "Revoked" | "Timezone mismatch" {
  if (declaration.revoked_at) {
    return "Revoked";
  }

  if (declaration.business_timezone !== businessTimezone) {
    return "Timezone mismatch";
  }

  return "Active";
}

export default function SalesCoverageManager({
  businessId,
  businessTimezone,
  membershipRole,
  onCoverageChanged,
}: SalesCoverageManagerProps) {
  const canManage =
    membershipRole === "owner" || membershipRole === "manager";

  const businessToday = dateInTimezone(businessTimezone);

  const [declarations, setDeclarations] = useState<
    SalesCoverageDeclaration[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [revoking, setRevoking] = useState(false);

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [note, setNote] = useState("");
  const [attested, setAttested] = useState(false);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);

  const [revokeTarget, setRevokeTarget] = useState<string | null>(null);
  const [revokeReason, setRevokeReason] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadDeclarations() {
      setLoading(true);
      setError("");

      try {
        const result = await getSalesCoverageDeclarations(
          businessId,
          controller.signal,
        );

        if (!controller.signal.aborted) {
          setDeclarations(result);
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(errorMessage(requestError));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadDeclarations();

    return () => controller.abort();
  }, [businessId, refreshVersion]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!canManage) {
      setError("Only business owners and managers can declare sales coverage.");
      return;
    }

    if (!startDate || !endDate) {
      setError("Select both a start date and an end date.");
      return;
    }

    if (startDate > endDate) {
      setError("Start date must be on or before end date.");
      return;
    }

    if (endDate > businessToday) {
      setError("Sales coverage cannot extend into a future business date.");
      return;
    }

    if (!attested) {
      setError("Confirm the completeness statement before submitting.");
      return;
    }

    setSubmitting(true);

    try {
      await createSalesCoverageDeclaration(businessId, {
        start_date: startDate,
        end_date: endDate,
        declaration_note: note.trim() || undefined,
      });

      setStartDate("");
      setEndDate("");
      setNote("");
      setAttested(false);
      setSuccess("Sales coverage declaration recorded successfully.");

      setRefreshVersion((value) => value + 1);
      onCoverageChanged();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevoke(
    event: FormEvent<HTMLFormElement>,
    declarationId: string,
  ) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const reason = revokeReason.trim();

    if (!reason) {
      setError("Enter a reason for revoking this declaration.");
      return;
    }

    setRevoking(true);

    try {
      await revokeSalesCoverageDeclaration(
        businessId,
        declarationId,
        reason,
      );

      setRevokeTarget(null);
      setRevokeReason("");
      setSuccess("Sales coverage declaration revoked successfully.");

      setRefreshVersion((value) => value + 1);
      onCoverageChanged();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setRevoking(false);
    }
  }

  function openRevokeForm(declarationId: string) {
    setError("");
    setSuccess("");
    setRevokeTarget(declarationId);
    setRevokeReason("");
  }

  function closeRevokeForm() {
    setRevokeTarget(null);
    setRevokeReason("");
  }

  const activeCount = declarations.filter(
    (item) => !item.revoked_at,
  ).length;

  return (
    <section className="coverage-manager">
      <header className="coverage-manager-heading">
        <div className="coverage-manager-title">
          <div className="coverage-manager-icon">
            <ShieldCheck size={19} />
          </div>
          <div>
            <h2>Sales Coverage Management</h2>
            <p>
              Declare which historical dates have complete point-of-sale
              records, including dates with zero sales.
            </p>
          </div>
        </div>

        <div className="coverage-manager-count">
          <strong>{activeCount}</strong>
          <span>Active declarations</span>
        </div>
      </header>

      {error && (
        <div className="coverage-manager-message error" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="coverage-manager-message success" role="status">
          <CheckCircle2 size={16} />
          <span>{success}</span>
        </div>
      )}

      {canManage ? (
        <form className="coverage-create-form" onSubmit={handleCreate}>
          <div className="coverage-form-heading">
            <div>
              <h3>Declare a complete sales period</h3>
              <p>
                Use this only after checking the source POS exports and
                confirming the selected period is complete.
              </p>
            </div>
            <FileCheck2 size={19} />
          </div>

          <div className="coverage-date-fields">
            <label>
              <span>Start date</span>
              <input
                type="date"
                value={startDate}
                max={endDate || businessToday}
                onChange={(event) => setStartDate(event.target.value)}
                required
                disabled={submitting}
              />
            </label>

            <label>
              <span>End date</span>
              <input
                type="date"
                value={endDate}
                min={startDate || undefined}
                max={businessToday}
                onChange={(event) => setEndDate(event.target.value)}
                required
                disabled={submitting}
              />
            </label>

            <label className="coverage-note-field">
              <span>Declaration note <small>(optional)</small></span>
              <input
                type="text"
                value={note}
                maxLength={500}
                placeholder="e.g. Reconciled against complete POS export"
                onChange={(event) => setNote(event.target.value)}
                disabled={submitting}
              />
            </label>
          </div>

          <label className="coverage-attestation">
            <input
              type="checkbox"
              checked={attested}
              onChange={(event) => setAttested(event.target.checked)}
              disabled={submitting}
            />
            <span>
              I confirm that the sales records for this entire period are
              complete, including dates with zero sales, and that I have
              checked for missing POS exports or records.
            </span>
          </label>

          <div className="coverage-form-footer">
            <span>
              <Clock3 size={13} />
              Business timezone: {businessTimezone}
            </span>

            <button
              type="submit"
              className="coverage-primary-button"
              disabled={submitting || loading || !attested}
            >
              {submitting ? (
                <>
                  <LoaderCircle size={15} className="coverage-spin" />
                  Recording...
                </>
              ) : (
                <>
                  <ShieldCheck size={15} />
                  Record declaration
                </>
              )}
            </button>
          </div>
        </form>
      ) : (
        <div className="coverage-readonly-notice">
          <LockKeyhole size={16} />
          <span>
            Your {membershipRole} role can view coverage history. Only
            business owners and managers can create or revoke declarations.
          </span>
        </div>
      )}

      <section className="coverage-history">
        <div className="coverage-history-heading">
          <div>
            <h3>Declaration history</h3>
            <p>Active and revoked sales coverage statements.</p>
          </div>
          <History size={18} />
        </div>

        {loading ? (
          <div className="coverage-history-loading">
            <LoaderCircle size={18} className="coverage-spin" />
            Loading declaration history...
          </div>
        ) : declarations.length === 0 ? (
          <div className="coverage-history-empty">
            <FileCheck2 size={22} />
            <strong>No sales coverage declarations yet</strong>
            <span>
              After reviewing your historical POS data, an owner or manager
              can record the complete date range above.
            </span>
          </div>
        ) : (
          <div className="coverage-declaration-list">
            {declarations.map((declaration) => {
              const status = declarationStatus(
                declaration,
                businessTimezone,
              );
              const isRevoked = Boolean(declaration.revoked_at);

              return (
                <article
                  className="coverage-declaration"
                  key={declaration.id}
                >
                  <div className="coverage-declaration-top">
                    <div className="coverage-declaration-date">
                      <strong>
                        {formatDate(declaration.start_date)}
                        {" – "}
                        {formatDate(declaration.end_date)}
                      </strong>
                      <span>
                        Declared {formatDateTime(declaration.declared_at)}
                      </span>
                    </div>

                    <span
                      className={`coverage-declaration-status ${
                        status === "Active"
                          ? "active"
                          : status === "Revoked"
                            ? "revoked"
                            : "mismatch"
                      }`}
                    >
                      {status === "Active" ? (
                        <CheckCircle2 size={12} />
                      ) : status === "Revoked" ? (
                        <XCircle size={12} />
                      ) : (
                        <AlertCircle size={12} />
                      )}
                      {status}
                    </span>
                  </div>

                  <div className="coverage-declaration-meta">
                    <span>
                      Timezone: {declaration.business_timezone}
                    </span>
                    {declaration.declaration_note && (
                      <span>Note: {declaration.declaration_note}</span>
                    )}
                  </div>

                  {status === "Timezone mismatch" && (
                    <p className="coverage-declaration-warning">
                      This declaration was made under a different business
                      timezone and does not count toward current coverage.
                    </p>
                  )}

                  {isRevoked && declaration.revoked_at && (
                    <div className="coverage-revocation-details">
                      <strong>
                        Revoked {formatDateTime(declaration.revoked_at)}
                      </strong>
                      <span>
                        Reason: {declaration.revocation_reason || "Not provided"}
                      </span>
                    </div>
                  )}

                  {canManage && !isRevoked && (
                    <div className="coverage-declaration-actions">
                      {revokeTarget === declaration.id ? (
                        <form
                          className="coverage-revoke-form"
                          onSubmit={(event) =>
                            handleRevoke(event, declaration.id)
                          }
                        >
                          <label>
                            <span>Reason for revocation</span>
                            <textarea
                              value={revokeReason}
                              maxLength={500}
                              rows={2}
                              placeholder="Explain why this coverage declaration is incorrect..."
                              onChange={(event) =>
                                setRevokeReason(event.target.value)
                              }
                              required
                              disabled={revoking}
                            />
                          </label>

                          <div>
                            <button
                              type="button"
                              className="coverage-secondary-button"
                              onClick={closeRevokeForm}
                              disabled={revoking}
                            >
                              Cancel
                            </button>
                            <button
                              type="submit"
                              className="coverage-revoke-button"
                              disabled={revoking || !revokeReason.trim()}
                            >
                              {revoking ? "Revoking..." : "Confirm revocation"}
                            </button>
                          </div>
                        </form>
                      ) : (
                        <button
                          type="button"
                          className="coverage-revoke-link"
                          onClick={() => openRevokeForm(declaration.id)}
                        >
                          <RotateCcw size={13} />
                          Revoke declaration
                        </button>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>

      <p className="coverage-manager-footnote">
        Declarations are recorded for audit purposes. They represent an
        owner/manager statement and are not independently verified by DAJIS.
        Revoking a declaration removes it from active forecasting coverage.
      </p>
    </section>
  );
}
