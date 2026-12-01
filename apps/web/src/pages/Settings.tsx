import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { useSession } from '../lib/auth.ts';
import { applyTheme, getStoredTheme, type ThemeChoice } from '../lib/theme.ts';

const Settings = () => {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: user } = useSession();
  const [theme, setTheme] = useState<ThemeChoice>(() => getStoredTheme());

  const handleThemeChange = (next: ThemeChoice) => {
    setTheme(next);
    applyTheme(next);
  };

  const handleLogoutAll = async () => {
    await apiFetch<{ ok: boolean }>('/auth/logout-all', { method: 'POST' });
    qc.clear();
    navigate('/login');
  };

  return (
    <div className="settings-page">
      <div className="settings-content">
        <h2 className="section-title">Settings</h2>
        <p className="section-subtitle">Workspace and appearance preferences.</p>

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

          <div className="form-group">
            <button type="button" className="btn-ghost" onClick={handleLogoutAll}>
              Sign out of all devices
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Settings;
