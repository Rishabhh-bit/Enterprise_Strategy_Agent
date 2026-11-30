import { useSession } from '../lib/auth.ts';
import './Settings.css';

const Settings = () => {
  const { data: user } = useSession();

  return (
    <div className="settings-page">
      <div className="settings-content">
        <h2 className="section-title">Account</h2>
        <p className="section-subtitle">Session details managed by the server.</p>

        <div className="settings-form">
          <div className="form-group">
            <label>Email</label>
            <input type="email" value={user?.email || ''} readOnly />
          </div>
          <div className="form-group">
            <label>Role</label>
            <input type="text" value={user?.role || ''} readOnly />
          </div>
          <div className="form-group">
            <label>Tenant ID</label>
            <input type="text" value={user?.tenant_id || ''} readOnly />
          </div>
        </div>
      </div>
    </div>
  );
};

export default Settings;
