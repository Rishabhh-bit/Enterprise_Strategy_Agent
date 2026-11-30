import { useState } from 'react';
import { User, Bell, Shield, Database, LayoutPanelLeft, CheckCircle } from 'lucide-react';
import type { ReactNode } from 'react';
import './Settings.css';

interface ToggleProps {
  active: boolean;
  onToggle: () => void;
}

const Toggle = ({ active, onToggle }: ToggleProps) => (
  <button
    className={`toggle ${active ? 'active' : ''}`}
    onClick={onToggle}
    aria-pressed={active}
    type="button"
  />
);

interface Prefs {
  detailedAnalysis: boolean;
  autoCharts: boolean;
  conservativeMode: boolean;
}

interface NavItem {
  key: string;
  icon: ReactNode;
  label: string;
}

const Settings = () => {
  const saved = JSON.parse(localStorage.getItem('esa_user') || '{}');

  const [name, setName] = useState<string>(saved.name || '');
  const [role, setRole] = useState<string>(saved.role || '');
  const [email] = useState<string>(saved.email || '');
  const [savedOk, setSavedOk] = useState(false);
  const [error, setError] = useState('');
  const [activeSection, setActiveSection] = useState('profile');

  const [prefs, setPrefs] = useState<Prefs>({
    detailedAnalysis: true,
    autoCharts: true,
    conservativeMode: false,
  });

  const togglePref = (key: keyof Prefs) => setPrefs(p => ({ ...p, [key]: !p[key] }));

  const handleSave = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!name.trim()) { setError('Name cannot be empty.'); return; }
    setError('');
    const updated = { ...saved, name: name.trim(), role: role.trim() };
    localStorage.setItem('esa_user', JSON.stringify(updated));
    setSavedOk(true);
    setTimeout(() => setSavedOk(false), 3000);
    window.dispatchEvent(new Event('storage'));
  };

  const handleDiscard = () => {
    setName(saved.name || '');
    setRole(saved.role || '');
    setError('');
    setSavedOk(false);
  };

  const navItems: NavItem[] = [
    { key: 'profile', icon: <User size={16} />, label: 'Profile Information' },
    { key: 'display', icon: <LayoutPanelLeft size={16} />, label: 'Display & Preferences' },
    { key: 'agents', icon: <Database size={16} />, label: 'Agent Capabilities' },
    { key: 'notifications', icon: <Bell size={16} />, label: 'Notifications' },
    { key: 'security', icon: <Shield size={16} />, label: 'Security & SSO' },
  ];

  const initials = name.split(' ').map((w: string) => w[0]).join('').toUpperCase().slice(0, 2);

  return (
    <div className="settings-page">
      <div className="settings-sidebar">
        <h2 className="settings-title">Configuration</h2>
        <div className="settings-nav">
          {navItems.map(item => (
            <div
              key={item.key}
              className={`settings-nav-item ${activeSection === item.key ? 'active' : ''}`}
              onClick={() => setActiveSection(item.key)}
            >
              {item.icon} {item.label}
            </div>
          ))}
        </div>
      </div>

      <div className="settings-content">
        {activeSection === 'profile' && (
          <>
            <h2 className="section-title">Profile Information</h2>
            <p className="section-subtitle">Update your name and role. Changes are saved locally.</p>

            <div className="settings-form-group profile-section">
              <div className="profile-avatar-lg">
                <span>{initials || '?'}</span>
              </div>
              <div>
                <div className="form-hint mt-1">Your initials are used as your avatar.</div>
              </div>
            </div>

            <form className="settings-form" onSubmit={handleSave}>
              <div className="form-row">
                <div className="form-group flex-1">
                  <label>Full Name</label>
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => { setName(e.target.value); setError(''); setSavedOk(false); }}
                    placeholder="Your full name"
                  />
                </div>
                <div className="form-group flex-1">
                  <label>Role / Title</label>
                  <input
                    type="text"
                    value={role}
                    onChange={(e) => { setRole(e.target.value); setSavedOk(false); }}
                    placeholder="e.g. Strategy Lead"
                  />
                </div>
              </div>

              <div className="form-group">
                <label>Email Address</label>
                <input type="email" value={email} readOnly />
                <div className="form-hint mt-1">Email cannot be changed here. Log out and re-register to use a different email.</div>
              </div>

              {error && <p className="settings-error">{error}</p>}

              {savedOk && (
                <div className="settings-success">
                  <CheckCircle size={15} /> Profile saved successfully
                </div>
              )}

              <div className="settings-actions">
                <button type="submit" className="btn-primary">Save Changes</button>
                <button type="button" className="btn-outline" onClick={handleDiscard}>Discard</button>
              </div>
            </form>
          </>
        )}

        {activeSection === 'agents' && (
          <>
            <h2 className="section-title">Agent Capabilities</h2>
            <p className="section-subtitle">Control how ESA's AI agents behave during analysis.</p>

            <form className="settings-form">
              <div className="preference-item">
                <div className="preference-info">
                  <div className="preference-name">Detailed Analytical Responses</div>
                  <div className="preference-desc">Data Analyst agent will always provide raw statistical data alongside its summaries.</div>
                </div>
                <Toggle active={prefs.detailedAnalysis} onToggle={() => togglePref('detailedAnalysis')} />
              </div>

              <div className="preference-item">
                <div className="preference-info">
                  <div className="preference-name">Auto-generate Charts</div>
                  <div className="preference-desc">Automatically render Bar and Line charts when structured tabular data is returned.</div>
                </div>
                <Toggle active={prefs.autoCharts} onToggle={() => togglePref('autoCharts')} />
              </div>

              <div className="preference-item">
                <div className="preference-info">
                  <div className="preference-name">Conservative Strategy Mode</div>
                  <div className="preference-desc">Strategy agent will prioritize risk-mitigation over aggressive growth tactics.</div>
                </div>
                <Toggle active={prefs.conservativeMode} onToggle={() => togglePref('conservativeMode')} />
              </div>

              <div className="settings-actions">
                <button type="button" className="btn-primary" onClick={() => { localStorage.setItem('esa_prefs', JSON.stringify(prefs)); setSavedOk(true); setTimeout(()=>setSavedOk(false),2000); }}>Save Preferences</button>
              </div>
              {savedOk && (
                <div className="settings-success">
                  <CheckCircle size={15} /> Preferences saved
                </div>
              )}
            </form>
          </>
        )}

        {activeSection === 'display' && (
          <>
            <h2 className="section-title">Display &amp; Preferences</h2>
            <p className="section-subtitle">Customize the look and feel of the platform.</p>
            <div className="settings-form">
              <div className="preference-item">
                <div className="preference-info">
                  <div className="preference-name">Dark Mode</div>
                  <div className="preference-desc">The platform uses a dark theme by default.</div>
                </div>
                <Toggle active={true} onToggle={() => {}} />
              </div>
              <div className="preference-item">
                <div className="preference-info">
                  <div className="preference-name">Compact Sidebar</div>
                  <div className="preference-desc">Collapse sidebar to icon-only mode.</div>
                </div>
                <Toggle active={false} onToggle={() => {}} />
              </div>
            </div>
          </>
        )}

        {(activeSection === 'notifications' || activeSection === 'security') && (
          <>
            <h2 className="section-title">{navItems.find(n => n.key === activeSection)?.label}</h2>
            <p className="section-subtitle">This section is coming soon.</p>
            <div className="settings-placeholder">
              <Shield size={40} />
              <p>Configuration options for this section will be available in a future update.</p>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default Settings;
