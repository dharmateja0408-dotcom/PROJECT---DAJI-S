import { useEffect, useState, type FormEvent } from "react";
import axios from "axios";
import {
  UserPlus,
  Users,
  ShieldCheck,
  Shield,
  UserRound,
  RefreshCw,
  UserX,
} from "lucide-react";

import { api } from "../lib/api";
import { useAuth } from "../auth/AuthContext";
import "./TeamManagement.css";

type AssignableRole = "manager" | "analyst" | "viewer";

interface Membership {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: "owner" | AssignableRole;
  is_active: boolean;
  created_at: string;
}

const roles: AssignableRole[] = ["manager", "analyst", "viewer"];

function getErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    return typeof detail === "string" ? detail : fallback;
  }

  return fallback;
}

function formatRole(role: string) {
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function RoleIcon({ role }: { role: Membership["role"] }) {
  if (role === "owner") return <ShieldCheck size={17} />;
  if (role === "manager") return <Shield size={17} />;
  return <UserRound size={17} />;
}

export default function TeamManagement() {
  const { activeBusiness } = useAuth();

  const isOwner = activeBusiness?.membership_role === "owner";
  const canView =
    isOwner || activeBusiness?.membership_role === "manager";

  const [members, setMembers] = useState<Membership[]>([]);
  const [roleDrafts, setRoleDrafts] = useState<
    Record<string, AssignableRole>
  >({});

  const [email, setEmail] = useState("");
  const [newRole, setNewRole] =
    useState<AssignableRole>("analyst");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [actionId, setActionId] = useState<string | null>(null);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    let active = true;

    async function loadMembers() {
      if (!activeBusiness || !canView) {
        setMembers([]);
        setLoading(false);
        return;
      }

      setLoading(true);
      setError("");

      try {
        const response = await api.get<Membership[]>(
          `/businesses/${activeBusiness.id}/memberships`
        );

        if (active) {
          setMembers(response.data);
        }
      } catch (err) {
        if (active) {
          setError(
            getErrorMessage(err, "Unable to load business members.")
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadMembers();

    return () => {
      active = false;
    };
  }, [activeBusiness?.id, canView]);

  const activeMembers = members.filter((member) => member.is_active);
  const inactiveMembers = members.filter((member) => !member.is_active);

  async function handleAddMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!activeBusiness || !isOwner) return;

    setSubmitting(true);
    setError("");
    setSuccess("");

    try {
      const response = await api.post<Membership>(
        `/businesses/${activeBusiness.id}/memberships`,
        {
          email: email.trim(),
          role: newRole,
        }
      );

      setMembers((previous) => {
        const existing = previous.some(
          (member) => member.id === response.data.id
        );

        if (existing) {
          return previous.map((member) =>
            member.id === response.data.id ? response.data : member
          );
        }

        return [...previous, response.data];
      });

      setRoleDrafts((previous) => {
        const updated = { ...previous };
        delete updated[response.data.id];
        return updated;
      });

      setEmail("");

      setSuccess(
        "Team member added or existing membership reactivated successfully."
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Unable to add this team member. Please try again."
        )
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRoleUpdate(member: Membership) {
    if (!activeBusiness || !isOwner) return;

    const role = roleDrafts[member.id];

    if (!role || role === member.role) return;

    setActionId(member.id);
    setError("");
    setSuccess("");

    try {
      const response = await api.patch<Membership>(
        `/businesses/${activeBusiness.id}/memberships/${member.id}/role`,
        { role }
      );

      setMembers((previous) =>
        previous.map((item) =>
          item.id === member.id ? response.data : item
        )
      );

      setRoleDrafts((previous) => {
        const updated = { ...previous };
        delete updated[member.id];
        return updated;
      });

      setSuccess(`${member.full_name}'s role has been updated.`);
    } catch (err) {
      setError(
        getErrorMessage(err, "Unable to update the member's role.")
      );
    } finally {
      setActionId(null);
    }
  }

  async function handleDeactivate(member: Membership) {
    if (!activeBusiness || !isOwner) return;

    setActionId(member.id);
    setError("");
    setSuccess("");

    try {
      const response = await api.delete<Membership>(
        `/businesses/${activeBusiness.id}/memberships/${member.id}`
      );

      setMembers((previous) =>
        previous.map((item) =>
          item.id === member.id ? response.data : item
        )
      );

      setRoleDrafts((previous) => {
        const updated = { ...previous };
        delete updated[member.id];
        return updated;
      });

      setSuccess(`${member.full_name}'s access has been deactivated.`);
    } catch (err) {
      setError(
        getErrorMessage(err, "Unable to deactivate this member.")
      );
    } finally {
      setActionId(null);
    }
  }

  async function handleReactivate(member: Membership) {
    if (!activeBusiness || !isOwner) return;

    setActionId(member.id);
    setError("");
    setSuccess("");

    try {
      const response = await api.post<Membership>(
        `/businesses/${activeBusiness.id}/memberships`,
        {
          email: member.email,
          role: member.role,
        }
      );

      setMembers((previous) =>
        previous.map((item) =>
          item.id === member.id ? response.data : item
        )
      );

      setSuccess(`${member.full_name}'s access has been restored.`);
    } catch (err) {
      setError(
        getErrorMessage(err, "Unable to reactivate this member.")
      );
    } finally {
      setActionId(null);
    }
  }

  if (!activeBusiness) {
    return (
      <section className="team-page">
        <div className="team-empty">
          No business workspace is selected.
        </div>
      </section>
    );
  }

  if (!canView) {
    return (
      <section className="team-page">
        <div className="team-header">
          <div>
            <span className="team-eyebrow">BUSINESS SETTINGS</span>
            <h1>Team Management</h1>
          </div>
        </div>

        <div className="team-access-card">
          <Shield size={30} />
          <h2>Access restricted</h2>
          <p>
            Only business owners and managers can view team membership.
            Contact your business owner if you need access.
          </p>
          <span>Your current role: {formatRole(activeBusiness.membership_role)}</span>
        </div>
      </section>
    );
  }

  return (
    <section className="team-page">
      <div className="team-header">
        <div>
          <span className="team-eyebrow">BUSINESS SETTINGS</span>
          <h1>Team Management</h1>
          <p>
            Manage who can access {activeBusiness.name} and control
            their permissions.
          </p>
        </div>

        <div className="team-role-indicator">
          <ShieldCheck size={17} />
          {formatRole(activeBusiness.membership_role)}
        </div>
      </div>

      <div className="team-summary-grid">
        <article className="team-summary-card">
          <span>Active members</span>
          <strong>{activeMembers.length}</strong>
          <Users size={21} />
        </article>

        <article className="team-summary-card">
          <span>Inactive members</span>
          <strong>{inactiveMembers.length}</strong>
          <UserX size={21} />
        </article>

        <article className="team-summary-card">
          <span>Business</span>
          <strong className="team-business-name">
            {activeBusiness.name}
          </strong>
          <ShieldCheck size={21} />
        </article>
      </div>

      {error && (
        <div className="team-message team-message-error" role="alert">
          {error}
        </div>
      )}

      {success && (
        <div className="team-message team-message-success" role="status">
          {success}
        </div>
      )}

      {isOwner && (
        <article className="team-panel team-add-panel">
          <div className="team-panel-heading">
            <div className="team-section-icon">
              <UserPlus size={20} />
            </div>
            <div>
              <h2>Add a team member</h2>
              <p>
                The user must already have a registered DAJIS account.
              </p>
            </div>
          </div>

          <form className="team-add-form" onSubmit={handleAddMember}>
            <div className="team-form-field">
              <label htmlFor="team-email">Member email address</label>
              <input
                id="team-email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="colleague@example.com"
                required
              />
            </div>

            <div className="team-form-field">
              <label htmlFor="team-role">Assign role</label>
              <select
                id="team-role"
                value={newRole}
                onChange={(event) =>
                  setNewRole(event.target.value as AssignableRole)
                }
              >
                {roles.map((role) => (
                  <option key={role} value={role}>
                    {formatRole(role)}
                  </option>
                ))}
              </select>
            </div>

            <button
              className="team-primary-button"
              type="submit"
              disabled={submitting || !email.trim()}
            >
              <UserPlus size={16} />
              {submitting ? "Adding..." : "Add member"}
            </button>
          </form>
        </article>
      )}

      <article className="team-panel">
        <div className="team-panel-heading team-list-heading">
          <div>
            <h2>Business members</h2>
            <p>
              {activeMembers.length} active member
              {activeMembers.length === 1 ? "" : "s"} in this workspace
            </p>
          </div>

          <button
            className="team-refresh-button"
            type="button"
            disabled={loading}
            onClick={() => window.location.reload()}
            aria-label="Refresh team list"
          >
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="team-empty">Loading team members...</div>
        ) : members.length === 0 ? (
          <div className="team-empty">
            No team memberships were found.
          </div>
        ) : (
          <div className="team-member-list">
            {members.map((member) => (
              <div className="team-member-row" key={member.id}>
                <div className="team-member-avatar">
                  {member.full_name.charAt(0).toUpperCase()}
                </div>

                <div className="team-member-details">
                  <strong>{member.full_name}</strong>
                  <span>{member.email}</span>
                  <small>
                    Joined{" "}
                    {new Date(member.created_at).toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </small>
                </div>

                <div className="team-member-role">
                  {member.role === "owner" ? (
                    <span className="team-role-badge owner">
                      <ShieldCheck size={14} />
                      Owner
                    </span>
                  ) : isOwner && member.is_active ? (
                    <select
                      aria-label={`Role for ${member.full_name}`}
                      value={roleDrafts[member.id] ?? member.role}
                      onChange={(event) =>
                        setRoleDrafts((previous) => ({
                          ...previous,
                          [member.id]: event.target.value as AssignableRole,
                        }))
                      }
                    >
                      {roles.map((role) => (
                        <option key={role} value={role}>
                          {formatRole(role)}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className={`team-role-badge ${member.role}`}>
                      <RoleIcon role={member.role} />
                      {formatRole(member.role)}
                    </span>
                  )}
                </div>

                <div className="team-member-status">
                  <span
                    className={
                      member.is_active
                        ? "team-status-active"
                        : "team-status-inactive"
                    }
                  >
                    {member.is_active ? "Active" : "Inactive"}
                  </span>
                </div>

                {isOwner && member.role !== "owner" && (
                  <div className="team-member-actions">
                    {member.is_active ? (
                      <>
                        {roleDrafts[member.id] &&
                          roleDrafts[member.id] !== member.role && (
                            <button
                              type="button"
                              className="team-save-button"
                              disabled={actionId === member.id}
                              onClick={() => handleRoleUpdate(member)}
                            >
                              {actionId === member.id ? "Saving..." : "Save"}
                            </button>
                          )}

                        <button
                          type="button"
                          className="team-deactivate-button"
                          disabled={actionId === member.id}
                          onClick={() => handleDeactivate(member)}
                        >
                          Deactivate
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="team-save-button"
                        disabled={actionId === member.id}
                        onClick={() => handleReactivate(member)}
                      >
                        {actionId === member.id
                          ? "Restoring..."
                          : "Reactivate"}
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </article>

      <div className="team-security-note">
        <ShieldCheck size={17} />
        <p>
          Membership permissions are enforced by the DAJIS backend.
          Owners have full team-management privileges. Managers have
          read-only access to the member list.
        </p>
      </div>
    </section>
  );
}
