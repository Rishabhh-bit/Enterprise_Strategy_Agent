import { Download, Plus } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import './Topbar.css';

const Topbar = () => {
  const location = useLocation();
  const navigate = useNavigate();

  const getPageInfo = (): { title: string; subtitle: string } => {
    switch(location.pathname) {
      case '/chat': return { title: 'Strategy Chat', subtitle: 'Multi-Agent Intelligence' };
      case '/upload': return { title: 'Data Upload', subtitle: 'Manage Sources & Documents' };
      case '/reports': return { title: 'Reports Dashboard', subtitle: 'Generated Insights & Analytics' };
      case '/settings': return { title: 'Settings', subtitle: 'Platform Preferences' };
      default: return { title: 'ESA Platform', subtitle: 'Enterprise Dashboard' };
    }
  };

  const { title, subtitle } = getPageInfo();

  const handleNewChat = () => {
    navigate('/chat', { state: { reset: Date.now() } });
  };

  const handleExport = () => {
    alert('Export feature coming soon. Reports can be downloaded from the Reports page.');
  };

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div>
          <h1 className="page-title">{title}</h1>
          <div className="page-subtitle">{subtitle}</div>
        </div>
        
        {location.pathname === '/chat' && (
          <div className="agent-pills">
            <span className="agent-pill search">Search</span>
            <span className="agent-pill data-analyst">Data Analyst</span>
            <span className="agent-pill research">Research</span>
            <span className="agent-pill strategy">Strategy</span>
          </div>
        )}
      </div>
      
      <div className="topbar-actions">
        <button className="action-btn secondary" onClick={handleExport}>
          <Download size={16} />
          <span>Export</span>
        </button>
        <button className="action-btn primary" onClick={handleNewChat}>
          <Plus size={16} />
          <span>New Chat</span>
        </button>
      </div>
    </header>
  );
};

export default Topbar;
