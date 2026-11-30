import { NavLink, useNavigate } from 'react-router-dom';
import { MessageSquare, UploadCloud, FileBarChart, Settings, User, LogOut } from 'lucide-react';
import './Sidebar.css';

interface EsaUser {
  name?: string;
  email?: string;
}

const Sidebar = () => {
  const navigate = useNavigate();
  const user: EsaUser = JSON.parse(localStorage.getItem('esa_user') || '{}');
  const displayName = user.name || 'User';
  const displayEmail = user.email || '';
  const initials = displayName
    .split(' ')
    .map((w: string) => w[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

  const handleLogout = () => {
    localStorage.removeItem('esa_user');
    navigate('/login');
  };

  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <div className="logo-box">ESA</div>
        <div className="logo-text">Enterprise Strategy</div>
      </div>
      
      <div className="sidebar-nav primary-nav">
        <NavLink to="/chat" className={({isActive}) => isActive ? "nav-item active" : "nav-item"}>
          <MessageSquare size={20} />
          <span>Chats</span>
        </NavLink>
        <NavLink to="/upload" className={({isActive}) => isActive ? "nav-item active" : "nav-item"}>
          <UploadCloud size={20} />
          <span>Data Upload</span>
        </NavLink>
        <NavLink to="/reports" className={({isActive}) => isActive ? "nav-item active" : "nav-item"}>
          <FileBarChart size={20} />
          <span>Reports</span>
        </NavLink>
      </div>

      <div className="sidebar-history">
        <div className="nav-section-title">Recent Chats</div>
        <div className="history-list">
          <div className="history-item">Q3 Market Analysis</div>
          <div className="history-item">Competitor Pricing Strat</div>
          <div className="history-item">Customer Churn Insights</div>
        </div>
      </div>

      <div className="sidebar-footer">
        <NavLink to="/settings" className={({isActive}) => isActive ? "nav-item active" : "nav-item"}>
          <Settings size={20} />
          <span>Settings</span>
        </NavLink>
        <div className="user-profile">
          <div className="user-avatar">
            {initials || <User size={16} />}
          </div>
          <div className="user-info">
            <div className="user-name">{displayName}</div>
            <div className="user-role">{displayEmail}</div>
          </div>
          <button className="logout-btn" aria-label="Log Out" onClick={handleLogout} title="Log out">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
  );
};

export default Sidebar;
