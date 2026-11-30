import { NavLink, useNavigate } from 'react-router-dom';
import { MessageSquare, UploadCloud, FileBarChart, Settings, LogOut } from 'lucide-react';
import { useLogout, useSession } from '../../lib/auth.ts';
import './Sidebar.css';

const Sidebar = () => {
  const navigate = useNavigate();
  const { data: user } = useSession();
  const logout = useLogout();
  const displayEmail = user?.email || '';
  const displayRole = user?.role || '';

  const handleLogout = async () => {
    await logout.mutateAsync();
    navigate('/login');
  };

  return (
    <div className="sidebar">
      <div className="sidebar-header">
        <div className="logo-box">ESA</div>
        <div className="logo-text">Enterprise Strategy</div>
      </div>

      <div className="sidebar-nav primary-nav">
        <NavLink to="/chat" className={({ isActive }) => (isActive ? 'nav-item active' : 'nav-item')}>
          <MessageSquare size={20} />
          <span>Chats</span>
        </NavLink>
        <NavLink to="/upload" className={({ isActive }) => (isActive ? 'nav-item active' : 'nav-item')}>
          <UploadCloud size={20} />
          <span>Data Upload</span>
        </NavLink>
        <NavLink to="/reports" className={({ isActive }) => (isActive ? 'nav-item active' : 'nav-item')}>
          <FileBarChart size={20} />
          <span>Reports</span>
        </NavLink>
      </div>

      <div className="sidebar-footer">
        <NavLink to="/settings" className={({ isActive }) => (isActive ? 'nav-item active' : 'nav-item')}>
          <Settings size={20} />
          <span>Settings</span>
        </NavLink>
        <div className="user-profile">
          <div className="user-info">
            <div className="user-name">{displayEmail}</div>
            <div className="user-role">{displayRole}</div>
          </div>
          <button
            className="logout-btn"
            aria-label="Sign out"
            onClick={handleLogout}
            title="Sign out"
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
  );
};

export default Sidebar;
