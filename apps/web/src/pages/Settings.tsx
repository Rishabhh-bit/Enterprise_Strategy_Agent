import { useState } from 'react';
import { User, CheckCircle } from 'lucide-react';
import type { ReactNode } from 'react';
import './Settings.css';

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
      </div>
    </div>
  );
};

export default Settings;
