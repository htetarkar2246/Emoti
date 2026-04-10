"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { apiBase } from "@/lib/api";
import { authenticatedFetch, fetchMe, logoutToLogin } from "@/lib/authClient";
import ThemeSwitcher from "@/components/theme/ThemeSwitcher";
import { useTheme } from "@/components/theme/useTheme";
import { buildThemeConfig, fetchDashboardThemeConfig, saveDashboardThemeConfig } from "@/lib/themePreference";
import { ThemeName } from "@/lib/theme";

type AdminUser = {
  id: number;
  username: string;
  is_admin: boolean;
  is_locked: boolean;
  created_at: string;
};

type AdminUsersResponse = {
  total_users: number;
  admin_usernames: string[];
  users: AdminUser[];
};

export default function AdminPage() {
  const router = useRouter();
  const { theme, setUserTheme, resetToGuestTheme } = useTheme();
  const [username, setUsername] = useState("");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [totalUsers, setTotalUsers] = useState(0);
  const [adminUsernames, setAdminUsernames] = useState<string[]>([]);
  const [status, setStatus] = useState("Initializing...");
  const [loadError, setLoadError] = useState("");
  const [loadedOnce, setLoadedOnce] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [query, setQuery] = useState("");
  const [rowAction, setRowAction] = useState<string>("");
  const [themeSaving, setThemeSaving] = useState(false);
  const [themeConfig, setThemeConfig] = useState<ReturnType<typeof buildThemeConfig> | null>(null);

  const filteredUsers = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return users;
    return users.filter((u) => u.username.toLowerCase().includes(q));
  }, [query, users]);

  const adminCount = useMemo(() => users.filter((u) => u.is_admin).length, [users]);
  const lockedCount = useMemo(() => users.filter((u) => u.is_locked).length, [users]);
  const dangerEnabled = confirmText === "DELETE ALL" && totalUsers > 0 && !deleting;
  const statusTone = loadError
    ? "bad"
    : status === "Ready"
      ? "good"
      : status.includes("Loading") || status.includes("Refreshing") || status.includes("Initializing")
        ? "loading"
        : "";

  function handleLogout() {
    resetToGuestTheme();
    logoutToLogin();
  }

  const loadUsers = useCallback(async (showRefreshing = false) => {
    if (showRefreshing) {
      setStatus("Refreshing users...");
    } else {
      setStatus("Loading users...");
    }
    setLoadError("");
    const res = await authenticatedFetch(`${apiBase()}/admin/users`);
    if (!res.ok) {
      if (res.status === 403) {
        setLoadError("Admin access required. Your current user is not an admin.");
        setUsers([]);
        setTotalUsers(0);
        setStatus("Access denied");
        return;
      }
      if (res.status === 401) {
        handleLogout();
        return;
      }
      setLoadError(`Failed to load users from API (${res.status}).`);
      setStatus("Load failed");
      return;
    }
    const data = (await res.json()) as AdminUsersResponse;
    setUsers(data.users);
    setTotalUsers(data.total_users);
    setAdminUsernames(data.admin_usernames || []);
    setLoadedOnce(true);
    setStatus("Ready");
  }, []);

  useEffect(() => {
    async function init() {
      const me = await fetchMe();
      if (!me) {
        handleLogout();
        return;
      }
      setUsername(me.username);
      const cfg = await fetchDashboardThemeConfig();
      if (cfg) {
        setThemeConfig(cfg);
        setUserTheme(cfg.theme as ThemeName);
      }
      if (!me.is_admin) {
        router.push("/dashboard");
        return;
      }
      await loadUsers();
    }
    init().catch(() => setStatus("Unable to load admin data"));
  }, [loadUsers, router]);

  async function handleDeleteAllUsers() {
    if (confirmText !== "DELETE ALL") {
      setLoadError('Type "DELETE ALL" to confirm deletion.');
      return;
    }
    setLoadError("");
    setDeleting(true);
    try {
      const res = await authenticatedFetch(`${apiBase()}/admin/users`, {
        method: "DELETE",
      });
      if (!res.ok) {
        if (res.status === 401) {
          handleLogout();
          return;
        }
        setLoadError(`Delete failed (${res.status}).`);
        setStatus("Delete failed");
        return;
      }
      const data = (await res.json()) as { deleted_users: number; deleted_related_rows: number };
      setConfirmText("");
      setStatus(`Deleted ${data.deleted_users} non-admin users and ${data.deleted_related_rows} related rows.`);
      await loadUsers(true);
    } catch {
      setStatus("Delete request failed");
    } finally {
      setDeleting(false);
    }
  }

  async function handleSetLock(target: AdminUser, locked: boolean) {
    setLoadError("");
    setRowAction(`${target.id}:${locked ? "lock" : "unlock"}`);
    try {
      const res = await authenticatedFetch(`${apiBase()}/admin/users/${target.id}/lock?locked=${locked}`, {
        method: "PATCH",
      });
      if (!res.ok) {
        if (res.status === 401) {
          handleLogout();
          return;
        }
        const body = await res.json().catch(() => ({}));
        const detail = typeof body?.detail === "string" ? body.detail : "Unable to update lock state";
        setLoadError(detail);
        return;
      }
      setStatus(`${locked ? "Locked" : "Unlocked"} user: ${target.username}`);
      await loadUsers(true);
    } catch {
      setLoadError("Failed to update user lock state.");
    } finally {
      setRowAction("");
    }
  }

  async function handleResetFace(target: AdminUser) {
    setLoadError("");
    setRowAction(`${target.id}:reset-face`);
    try {
      const res = await authenticatedFetch(`${apiBase()}/admin/users/${target.id}/reset-face`, {
        method: "POST",
      });
      if (!res.ok) {
        if (res.status === 401) {
          handleLogout();
          return;
        }
        const body = await res.json().catch(() => ({}));
        const detail = typeof body?.detail === "string" ? body.detail : "Unable to reset face profile";
        setLoadError(detail);
        return;
      }
      setStatus(`Reset face profile: ${target.username}`);
    } catch {
      setLoadError("Failed to reset face profile.");
    } finally {
      setRowAction("");
    }
  }

  async function handleDeleteUser(target: AdminUser) {
    const confirmed = window.confirm(`Delete user "${target.username}"? This cannot be undone.`);
    if (!confirmed) return;

    setLoadError("");
    setRowAction(`${target.id}:delete`);
    try {
      const res = await authenticatedFetch(`${apiBase()}/admin/users/${target.id}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        if (res.status === 401) {
          handleLogout();
          return;
        }
        const body = await res.json().catch(() => ({}));
        const detail = typeof body?.detail === "string" ? body.detail : "Unable to delete user";
        setLoadError(detail);
        return;
      }
      setStatus(`Deleted user: ${target.username}`);
      await loadUsers(true);
    } catch {
      setLoadError("Failed to delete user.");
    } finally {
      setRowAction("");
    }
  }

  async function handleThemeChange(nextTheme: ThemeName) {
    if (nextTheme === theme || themeSaving) return;
    const previousTheme = theme;
    const nextConfig = buildThemeConfig(themeConfig, nextTheme);
    setUserTheme(nextTheme);
    setThemeSaving(true);
    try {
      const saved = await saveDashboardThemeConfig(nextConfig);
      setThemeConfig(saved);
    } catch {
      setUserTheme(previousTheme);
    } finally {
      setThemeSaving(false);
    }
  }

  function formatCreatedAt(value: string) {
    return new Date(value).toLocaleString([], {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  }

  return (
    <main className="shell page-stack admin-page">
      <section className="panel page-section admin-hero">
        <div className="panel-header admin-hero-top">
          <div className="admin-hero-copy">
            <p className="admin-eyebrow">Control Center</p>
            <h1 className="dashboard-title admin-title">Admin User Management</h1>
            <p className="lead admin-hero-lead">
              Review account status, handle lock and reset actions, and keep destructive cleanup isolated.
            </p>
          </div>
          <ThemeSwitcher theme={theme} onChange={handleThemeChange} disabled={themeSaving} />
        </div>
        <div className="admin-hero-grid">
          <article className="admin-metric-card admin-metric-card-primary">
            <p className="admin-metric-label">Signed In Admin</p>
            <h3 className="admin-metric-value">{username || "..."}</h3>
            <p className="admin-metric-note">Current operator session.</p>
          </article>
          <article className="admin-metric-card">
            <p className="admin-metric-label">Users In Database</p>
            <h3 className="admin-metric-value">{totalUsers}</h3>
            <p className="admin-metric-note">{filteredUsers.length} currently visible.</p>
          </article>
          <article className="admin-metric-card">
            <p className="admin-metric-label">Admin Accounts</p>
            <h3 className="admin-metric-value">{adminCount}</h3>
            <p className="admin-metric-note">{adminUsernames.length} admin accounts in the database.</p>
          </article>
          <article className="admin-metric-card">
            <p className="admin-metric-label">Locked Accounts</p>
            <h3 className="admin-metric-value">{lockedCount}</h3>
            <p className="admin-metric-note">Review before cleanup.</p>
          </article>
        </div>
        <div className="admin-hero-meta">
          <div className="status-chips">
            <span className={`status-chip ${statusTone}`.trim()}>State: {status}</span>
            <span className="status-chip">Search View: {filteredUsers.length}</span>
            {rowAction ? <span className="status-chip loading">Action Running</span> : null}
          </div>
          <div className="actions-row admin-hero-actions">
            <button className="btn btn-primary" onClick={() => loadUsers(true).catch(() => setLoadError("Unable to reload users"))}>
              Refresh
            </button>
            <Link className="btn btn-ghost" href="/dashboard">
              Back to Dashboard
            </Link>
            <button className="btn btn-warn" type="button" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </div>
        <div className="admin-subsection admin-chip-block">
          <p className="lead section-title">Admin Accounts</p>
          <div className="status-chips">
            {adminUsernames.length > 0 ? (
              adminUsernames.map((name) => (
                <span key={name} className="status-chip good">{name}</span>
              ))
            ) : (
              <span className="status-chip bad">No admin accounts found</span>
            )}
          </div>
        </div>
        {loadError ? <p className="mono admin-error">{loadError}</p> : null}
      </section>

      <section className="panel page-section admin-danger-panel">
        <div className="admin-section-head">
          <div>
            <p className="admin-eyebrow admin-eyebrow-danger">Restricted</p>
            <h3>Delete Non-Admin Users</h3>
          </div>
          <span className={`status-chip ${dangerEnabled ? "bad" : ""}`.trim()}>
            {deleting ? "Deleting..." : totalUsers === 0 ? "No users available" : "Requires explicit confirmation"}
          </span>
        </div>
        <p className="lead admin-danger-lead">This removes non-admin users and their related records while preserving the bootstrap admin account.</p>
        <div className="admin-danger-grid">
          <div className="admin-danger-callout">
            <p className="admin-danger-callout-label">Safety Notes</p>
            <div className="admin-danger-inline-notes">
              <span className="status-chip bad">Deletes non-admin users</span>
              <span className="status-chip bad">Deletes related records</span>
              <span className="status-chip">Preserves admin</span>
            </div>
            <p className="lead admin-danger-brief">
              Review the directory first, then enter the exact phrase to unlock the action.
            </p>
          </div>
          <div className="admin-danger-form">
            <label>
              Confirmation
              <input
                placeholder='Type "DELETE ALL"'
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                className="full-width"
              />
            </label>
            <div className="admin-danger-footer">
              <p className="lead admin-danger-hint">Phrase required: `DELETE ALL`</p>
              <button className="btn btn-warn" onClick={handleDeleteAllUsers} disabled={!dangerEnabled}>
                {deleting ? "Deleting..." : "Delete Non-Admin Users"}
              </button>
            </div>
          </div>
        </div>
      </section>

      <section className="panel page-section admin-users-panel">
        <div className="admin-section-head">
          <div>
            <p className="admin-eyebrow">Directory</p>
            <h3>Current Users</h3>
          </div>
          <div className="status-chips">
            <span className="status-chip">Visible: {filteredUsers.length}</span>
            <span className="status-chip">Total: {users.length}</span>
          </div>
        </div>
        <div className="admin-users-toolbar">
          <label className="admin-search-field">
            Search by username
            <input
              placeholder="Type username..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="full-width"
            />
          </label>
          <p className="lead admin-search-note">Per-user actions remain available in the table below.</p>
        </div>
        {!loadedOnce && !loadError ? (
          <p className="mono">Loading user table...</p>
        ) : (
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>User</th>
                  <th>Role</th>
                  <th>Access</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u) => (
                  <tr key={u.id}>
                    <td className="admin-cell-id">#{u.id}</td>
                    <td>
                      <div className="admin-user-cell">
                        <span className="admin-user-name">{u.username}</span>
                        <span className="admin-user-meta">{u.is_admin ? "Privileged account" : "Standard account"}</span>
                      </div>
                    </td>
                    <td>
                      <span className={`status-chip ${u.is_admin ? "good" : ""}`.trim()}>
                        {u.is_admin ? "Admin" : "User"}
                      </span>
                    </td>
                    <td>
                      <span className={`status-chip ${u.is_locked ? "bad" : "good"}`.trim()}>
                        {u.is_locked ? "Locked" : "Active"}
                      </span>
                    </td>
                    <td>{formatCreatedAt(u.created_at)}</td>
                    <td>
                      <div className="admin-table-actions">
                        <button
                          type="button"
                          className="btn btn-ghost"
                          disabled={
                            rowAction === `${u.id}:lock` ||
                            rowAction === `${u.id}:unlock` ||
                            rowAction === `${u.id}:delete` ||
                            deleting
                          }
                          onClick={() => handleSetLock(u, !u.is_locked)}
                        >
                          {u.is_locked ? "Unlock" : "Lock"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost"
                          disabled={rowAction === `${u.id}:reset-face` || rowAction === `${u.id}:delete` || deleting}
                          onClick={() => handleResetFace(u)}
                        >
                          Reset Face
                        </button>
                        <button
                          type="button"
                          className="btn btn-warn"
                          disabled={rowAction === `${u.id}:delete` || deleting}
                          onClick={() => handleDeleteUser(u)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {loadedOnce && users.length === 0 && !loadError && (
                  <tr>
                    <td colSpan={6}>No users found in `users` table.</td>
                  </tr>
                )}
                {loadedOnce && users.length > 0 && filteredUsers.length === 0 && !loadError && (
                  <tr>
                    <td colSpan={6}>No users match your search.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
