import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { useSession } from '../lib/auth.ts';
import { applyTheme, getStoredTheme, type ThemeChoice } from '../lib/theme.ts';

interface BillingUsage {
  plan_id: 'free' | 'pro' | 'enterprise';
  plan_name: string;
  subscription_status: string | null;
  grace_period_ends_at: string | null;
  runs_today: number;
  runs_per_day: number;
  llm_spend_month_usd: number;
  llm_budget_usd_month: number;
  storage_bytes: number;
  storage_limit_bytes: number;
  files_count: number;
  max_files: number;
  seats_used: number;
  max_seats: number;
  alert_level: string | null;
}

function formatMb(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

interface TeamMember {
  id: string;
  email: string;
  role: 'Owner' | 'Admin' | 'Analyst' | 'Viewer';
  email_verified: boolean;
  created_at: string;
}

interface AuditEntry {
  id: string;
  actor: string;
  action: string;
  target: string;
  at: string;
}

const Settings = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const qc = useQueryClient();
  const { data: user } = useSession();
  const [theme, setTheme] = useState<ThemeChoice>(() => getStoredTheme());
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'Admin' | 'Analyst' | 'Viewer'>('Analyst');
  const [teamMsg, setTeamMsg] = useState<string | null>(null);
  const [billingMsg, setBillingMsg] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const isAdmin = user?.role === 'Owner' || user?.role === 'Admin';
  const isOwner = user?.role === 'Owner';

  const { data: usage } = useQuery<BillingUsage>({
    queryKey: ['billing', 'usage'],
    queryFn: () => apiFetch<BillingUsage>('/billing/usage'),
  });

  const { data: workspace } = useQuery<{
    id: string;
    name: string;
    plan: string;
    workspace_context: string;
    disable_external_research: boolean;
  }>({
    queryKey: ['workspace'],
    queryFn: () => apiFetch('/workspace'),
    enabled: !!user,
  });

  const toggleResearch = useMutation({
    mutationFn: (disable: boolean) =>
      apiFetch('/workspace', {
        method: 'PATCH',
        body: JSON.stringify({ disable_external_research: disable }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['workspace'] });
    },
  });

  useEffect(() => {
    if (searchParams.get('checkout') === 'success') {
      setBillingMsg('Plan updated. All features are now active.');
      qc.invalidateQueries({ queryKey: ['billing', 'usage'] });
      qc.invalidateQueries({ queryKey: ['me'] });
    }
  }, [searchParams, qc]);

  const startCheckout = async (plan: 'pro' | 'enterprise') => {
    setBillingMsg(null);
    try {
      const res = await apiFetch<{ url: string }>('/billing/checkout', {
        method: 'POST',
        body: JSON.stringify({ plan }),
      });
      window.location.assign(res.url);
    } catch (err) {
      setBillingMsg(err instanceof Error ? err.message : 'Unable to start checkout.');
    }
  };

  const openPortal = async () => {
    setBillingMsg(null);
    try {
      const res = await apiFetch<{ url: string }>('/billing/portal', { method: 'POST' });
      window.location.assign(res.url);
    } catch (err) {
      setBillingMsg(err instanceof Error ? err.message : 'Unable to open billing portal.');
    }
  };

  const { data: members = [] } = useQuery<TeamMember[]>({
    queryKey: ['admin', 'users'],
    queryFn: () => apiFetch<TeamMember[]>('/admin/users'),
    enabled: isAdmin,
  });

  const { data: auditRows = [] } = useQuery<AuditEntry[]>({
    queryKey: ['admin', 'audit'],
    queryFn: () => apiFetch<AuditEntry[]>('/admin/audit'),
    enabled: isAdmin,
  });

  const inviteMut = useMutation({
    mutationFn: () =>
      apiFetch('/admin/invitations', {
        method: 'POST',
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      }),
    onSuccess: () => {
      setTeamMsg(`Invitation sent to ${inviteEmail}.`);
      setInviteEmail('');
      qc.invalidateQueries({ queryKey: ['admin', 'users'] });
      qc.invalidateQueries({ queryKey: ['admin', 'audit'] });
    },
    onError: (err) => {
      setTeamMsg(err instanceof Error ? err.message : 'Failed to invite member.');
    },
  });

  const roleMut = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) =>
      apiFetch(`/admin/users/${id}/role`, {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin', 'users'] });
      qc.invalidateQueries({ queryKey: ['admin', 'audit'] });
    },
  });

  const removeMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/admin/users/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin', 'users'] });
      qc.invalidateQueries({ queryKey: ['admin', 'audit'] });
    },
  });

  const transferMut = useMutation({
    mutationFn: (target_user_id: string) =>
      apiFetch('/admin/transfer-ownership', {
        method: 'POST',
        body: JSON.stringify({ target_user_id }),
      }),
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });

  const handleThemeChange = (next: ThemeChoice) => {
    setTheme(next);
    applyTheme(next);
  };

  const handleLogoutAll = async () => {
    await apiFetch<{ ok: boolean }>('/auth/logout-all', { method: 'POST' });
    qc.clear();
    navigate('/login');
  };

  const handleDeleteWorkspace = async () => {
    await apiFetch('/workspace/delete', { method: 'POST' });
    qc.clear();
    navigate('/login');
  };

  return (
    <div className="settings-page">
      <div className="settings-content" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--s6)' }}>
        <div>
          <h2 className="section-title">Settings</h2>
          <p className="section-subtitle">Workspace, security, team, and data preferences.</p>

          <div className="settings-form">
            <div className="form-group">
              <label htmlFor="theme-select">Theme</label>
              <select
                id="theme-select"
                value={theme}
                onChange={(e) => handleThemeChange(e.target.value as ThemeChoice)}
              >
                <option value="system">System</option>
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="account-role">Role</label>
              <input id="account-role" type="text" value={user?.role || ''} readOnly />
            </div>
            <div className="form-group">
              <label htmlFor="account-workspace">Workspace name</label>
              <input
                id="account-workspace"
                type="text"
                value={user?.tenant_name || user?.tenant_id || ''}
                readOnly
              />
            </div>

            {isAdmin && workspace && (
              <div className="form-group">
                <label style={{ display: 'flex', alignItems: 'center', gap: 'var(--s2)', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={workspace.disable_external_research}
                    disabled={toggleResearch.isPending}
                    onChange={(e) => toggleResearch.mutate(e.target.checked)}
                    style={{ width: 'auto' }}
                  />
                  <span>Disable external research agent (keep analysis strictly within workspace files)</span>
                </label>
              </div>
            )}

            <div className="form-group" style={{ display: 'flex', gap: 'var(--s3)', flexWrap: 'wrap' }}>
              <button type="button" className="btn-ghost" onClick={handleLogoutAll}>
                Sign out of all devices
              </button>
              <a className="btn-ghost" href="/workspace/export" download="esa-export.zip">
                Export my data
              </a>
            </div>
          </div>
        </div>

        {usage && (
          <section aria-label="Plan and usage">
            <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: 'var(--s2)' }}>
              Plan and usage
            </h3>
            {billingMsg && (
              <p className="muted" style={{ fontSize: '13px', marginBottom: 'var(--s2)' }}>
                {billingMsg}
              </p>
            )}
            {usage.alert_level && (
              <p style={{ color: 'var(--down)', fontSize: '13px', marginBottom: 'var(--s2)' }}>
                Usage has reached {usage.alert_level} of your plan limit.
              </p>
            )}
            <div style={{ overflowX: 'auto', marginBottom: 'var(--s3)' }}>
              <table>
                <tbody>
                  <tr>
                    <td>Plan</td>
                    <td className="mono">{usage.plan_name}</td>
                  </tr>
                  <tr>
                    <td>Runs today</td>
                    <td className="mono">
                      {usage.runs_today} / {usage.runs_per_day}
                    </td>
                  </tr>
                  <tr>
                    <td>Monthly LLM spend</td>
                    <td className="mono">
                      ${usage.llm_spend_month_usd.toFixed(2)} / $
                      {usage.llm_budget_usd_month.toFixed(2)}
                    </td>
                  </tr>
                  <tr>
                    <td>Storage</td>
                    <td className="mono">
                      {formatMb(usage.storage_bytes)} / {formatMb(usage.storage_limit_bytes)} (
                      {usage.files_count} / {usage.max_files} files)
                    </td>
                  </tr>
                  <tr>
                    <td>Seats</td>
                    <td className="mono">
                      {usage.seats_used} / {usage.max_seats}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            {isOwner && (
              <div style={{ display: 'flex', gap: 'var(--s2)', flexWrap: 'wrap' }}>
                {usage.plan_id === 'free' ? (
                  <>
                    <button
                      type="button"
                      className="btn-primary"
                      onClick={() => startCheckout('pro')}
                    >
                      Upgrade to Pro
                    </button>
                    <button
                      type="button"
                      className="btn-ghost"
                      onClick={() => startCheckout('enterprise')}
                    >
                      Upgrade to Enterprise
                    </button>
                  </>
                ) : (
                  <button type="button" className="btn-ghost" onClick={openPortal}>
                    Manage billing
                  </button>
                )}
              </div>
            )}
          </section>
        )}

        {isAdmin && (
          <section aria-label="Team members">
            <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: 'var(--s2)' }}>Team</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (inviteEmail.trim()) inviteMut.mutate();
              }}
              style={{ display: 'flex', gap: 'var(--s2)', flexWrap: 'wrap', marginBottom: 'var(--s3)' }}
            >
              <input
                type="email"
                aria-label="Invite email"
                placeholder="colleague@company.com"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                required
              />
              <select
                aria-label="Invite role"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value as 'Admin' | 'Analyst' | 'Viewer')}
              >
                <option value="Admin">Admin</option>
                <option value="Analyst">Analyst</option>
                <option value="Viewer">Viewer</option>
              </select>
              <button type="submit" className="btn-primary" disabled={inviteMut.isPending}>
                Invite
              </button>
            </form>
            {teamMsg && <p className="muted" style={{ fontSize: '13px', marginBottom: 'var(--s2)' }}>{teamMsg}</p>}
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Role</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td>{m.email}</td>
                      <td>
                        {isOwner && m.role !== 'Owner' ? (
                          <select
                            aria-label={`Role for ${m.email}`}
                            value={m.role}
                            onChange={(e) => roleMut.mutate({ id: m.id, role: e.target.value })}
                          >
                            <option value="Admin">Admin</option>
                            <option value="Analyst">Analyst</option>
                            <option value="Viewer">Viewer</option>
                          </select>
                        ) : (
                          m.role
                        )}
                      </td>
                      <td>
                        {m.role !== 'Owner' && m.id !== user?.id && (
                          <div style={{ display: 'flex', gap: 'var(--s2)' }}>
                            {isOwner && (
                              <button
                                type="button"
                                className="btn-ghost"
                                onClick={() => transferMut.mutate(m.id)}
                              >
                                Transfer ownership
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn-ghost"
                              onClick={() => removeMut.mutate(m.id)}
                            >
                              Remove
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {isAdmin && (
          <section aria-label="Audit log">
            <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: 'var(--s2)' }}>
              Audit log
            </h3>
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Target</th>
                  </tr>
                </thead>
                <tbody>
                  {auditRows.slice(0, 25).map((a) => (
                    <tr key={a.id}>
                      <td className="mono" style={{ fontSize: '12px' }}>{a.at.slice(0, 19)}</td>
                      <td>{a.actor}</td>
                      <td className="mono" style={{ fontSize: '12px' }}>{a.action}</td>
                      <td className="mono" style={{ fontSize: '12px' }}>{a.target}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {isOwner && (
          <section aria-label="Danger zone" style={{ borderTop: '1px solid var(--rule)', paddingTop: 'var(--s4)' }}>
            <h3 style={{ fontSize: '16px', fontWeight: 600, marginBottom: 'var(--s2)' }}>
              Delete workspace
            </h3>
            <p className="muted" style={{ fontSize: '13px', marginBottom: 'var(--s3)' }}>
              Workspace is soft-deleted for 7 days, then all files, chunks, and data are purged.
            </p>
            {!confirmDelete ? (
              <button type="button" className="btn-ghost" onClick={() => setConfirmDelete(true)}>
                Delete workspace
              </button>
            ) : (
              <div style={{ display: 'flex', gap: 'var(--s2)' }}>
                <button type="button" className="btn-primary" onClick={handleDeleteWorkspace}>
                  Confirm workspace deletion
                </button>
                <button type="button" className="btn-ghost" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </button>
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  );
};

export default Settings;
