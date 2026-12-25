import { useState, type FormEvent } from "react";

import { RoleBadge } from "../components/Badges";
import { Badge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingPanel } from "../components/LoadingPanel";
import { PageHeader } from "../components/PageHeader";
import { Pagination } from "../components/Pagination";
import { useApiData } from "../hooks/useApiData";
import { fetchUsers, updateUser } from "../services/resources";
import type { Role, User } from "../types/api";
import { formatDateTime, roleLabel } from "../utils/format";

const roleOptions: Role[] = ["admin", "field_user", "viewer"];

function UserRow({
  account,
  onSaved,
}: {
  account: User;
  onSaved: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [role, setRole] = useState<Role>(account.role);
  const [isActive, setIsActive] = useState(account.is_active);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startEditing = () => {
    setRole(account.role);
    setIsActive(account.is_active);
    setError(null);
    setEditing(true);
  };

  const cancel = () => {
    setEditing(false);
    setError(null);
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await updateUser(account.id, { role, is_active: isActive });
      setEditing(false);
      onSaved();
    } catch {
      setError(
        "The account could not be updated. You cannot change your own admin role or deactivate yourself, and at least one active admin must remain.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <tr>
        <td>
          <span className="primary-cell">{account.username}</span>
          <span className="secondary-cell mono">#{account.id}</span>
        </td>
        <td>
          <RoleBadge role={account.role} />
        </td>
        <td>
          <Badge tone={account.is_active ? "success" : "neutral"}>
            {account.is_active ? "Active" : "Inactive"}
          </Badge>
        </td>
        <td>{formatDateTime(account.last_login_at)}</td>
        <td>{formatDateTime(account.created_at)}</td>
        <td>
          <button
            className="button button-secondary button-small"
            type="button"
            onClick={startEditing}
            disabled={editing}
          >
            Edit
          </button>
        </td>
      </tr>
      {editing ? (
        <tr>
          <td colSpan={6}>
            <div className="inline-form">
              <div className="form-field" style={{ maxWidth: "12rem" }}>
                <label className="form-label" htmlFor={`user-role-${account.id}`}>
                  New role
                </label>
                <select
                  className="select"
                  id={`user-role-${account.id}`}
                  value={role}
                  onChange={(event) => setRole(event.target.value as Role)}
                >
                  {roleOptions.map((option) => (
                    <option key={option} value={option}>
                      {roleLabel(option)}
                    </option>
                  ))}
                </select>
              </div>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={isActive}
                  onChange={(event) => setIsActive(event.target.checked)}
                />
                Active account
              </label>
              <button
                className="button button-primary button-small"
                type="button"
                onClick={save}
                disabled={saving}
              >
                {saving ? "Saving…" : "Save changes"}
              </button>
              <button
                className="button button-ghost button-small"
                type="button"
                onClick={cancel}
                disabled={saving}
              >
                Cancel
              </button>
            </div>
            {error ? <span className="secondary-cell text-danger">{error}</span> : null}
          </td>
        </tr>
      ) : null}
    </>
  );
}

export function AdminUsersPage() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [active, setActive] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState<string | null>(null);

  const { data, error, loading, reload } = useApiData(
    () =>
      fetchUsers({
        page,
        page_size: 20,
        q: query || undefined,
        role: role || undefined,
        is_active: active === "" ? undefined : active === "true",
      }),
    [page, query, role, active],
  );

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setQuery(search.trim());
    setNotice(null);
  };

  return (
    <>
      <PageHeader
        title="User management"
        description="Admin-only view of accounts, roles, and activation state. Role changes are enforced by the server."
      />

      <form className="filter-bar" onSubmit={handleSearch}>
        <div className="form-field">
          <label className="form-label" htmlFor="user-search">
            Search users
          </label>
          <input
            className="input"
            id="user-search"
            placeholder="Username"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="form-field" style={{ maxWidth: "12rem" }}>
          <label className="form-label" htmlFor="user-role">
            Role
          </label>
          <select
            className="select"
            id="user-role"
            value={role}
            onChange={(event) => {
              setRole(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Any role</option>
            {roleOptions.map((option) => (
              <option key={option} value={option}>
                {roleLabel(option)}
              </option>
            ))}
          </select>
        </div>
        <div className="form-field" style={{ maxWidth: "12rem" }}>
          <label className="form-label" htmlFor="user-active">
            Account state
          </label>
          <select
            className="select"
            id="user-active"
            value={active}
            onChange={(event) => {
              setActive(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Any state</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </select>
        </div>
        <button className="button button-primary" type="submit">
          Apply filters
        </button>
        {query || role || active ? (
          <button
            className="button button-ghost"
            type="button"
            onClick={() => {
              setSearch("");
              setQuery("");
              setRole("");
              setActive("");
              setPage(1);
              setNotice(null);
            }}
          >
            Clear
          </button>
        ) : null}
      </form>

      {notice ? (
        <div className="alert alert-success" role="status">
          {notice}
        </div>
      ) : null}
      {loading ? <LoadingPanel label="Loading users" /> : null}
      {!loading && (error || !data) ? (
        <ErrorState message={error ?? "Users are unavailable."} onRetry={reload} />
      ) : null}

      {!loading && data ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Accounts</h2>
              <p className="card-subtitle">
                {data.total} account{data.total === 1 ? "" : "s"} matched.
              </p>
            </div>
          </div>
          {data.items.length === 0 ? (
            <EmptyState
              mark="⌕"
              title="No accounts found"
              description="Try a different username, role, or account state."
            />
          ) : (
            <>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Username</th>
                      <th>Role</th>
                      <th>Account state</th>
                      <th>Last login</th>
                      <th>Created</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((account) => (
                      <UserRow
                        key={account.id}
                        account={account}
                        onSaved={() => {
                          setNotice(`Updated ${account.username}.`);
                          reload();
                        }}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                onPageChange={setPage}
              />
            </>
          )}
        </section>
      ) : null}
    </>
  );
}
