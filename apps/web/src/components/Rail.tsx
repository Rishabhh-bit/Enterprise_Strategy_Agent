import { NavLink, useNavigate } from 'react-router-dom';
import { useLogout, useSession } from '../lib/auth.ts';
import { useUiStore } from '../lib/uiStore.ts';
import { CloseIcon, MenuIcon } from '../ui/icons.tsx';

const NAV_ITEMS = [
  { to: '/chat', label: 'Threads' },
  { to: '/upload', label: 'Sources' },
  { to: '/reports', label: 'Briefs' },
  { to: '/watches', label: 'Watches' },
  { to: '/settings', label: 'Settings' },
];

const Rail = () => {
  const navigate = useNavigate();
  const { data: user } = useSession();
  const logout = useLogout();
  const { mobileMenuOpen, setMobileMenuOpen } = useUiStore();

  const handleSignOut = async () => {
    await logout.mutateAsync();
    navigate('/login');
  };

  return (
    <aside className="ledger-rail" aria-label="Primary navigation">
      <div className="rail-top">
        <span className="rail-wordmark">ESA</span>
        <button
          type="button"
          className="rail-menu-toggle"
          aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileMenuOpen}
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
        >
          {mobileMenuOpen ? <CloseIcon size={16} /> : <MenuIcon size={16} />}
        </button>
      </div>

      <nav className={`rail-nav ${mobileMenuOpen ? 'open' : ''}`}>
        <ul className="rail-links">
          {NAV_ITEMS.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                className={({ isActive }) => (isActive ? 'rail-link active' : 'rail-link')}
                onClick={() => setMobileMenuOpen(false)}
              >
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>

        <div className="rail-footer">
          <div className="rail-user-email" title={user?.email || ''}>
            {user?.email || ''}
          </div>
          <button type="button" className="rail-signout" onClick={handleSignOut}>
            Sign out
          </button>
        </div>
      </nav>
    </aside>
  );
};

export default Rail;
