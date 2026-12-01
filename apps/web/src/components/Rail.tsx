import { useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLogout, useSession } from '../lib/auth.ts';
import { deleteThread, listThreads, renameThread, type ThreadSummary } from '../lib/runs.ts';
import { useUiStore } from '../lib/uiStore.ts';
import { CloseIcon, MenuIcon, TrashIcon } from '../ui/icons.tsx';

const NAV_ITEMS = [
  { to: '/chat', label: 'Threads' },
  { to: '/upload', label: 'Sources' },
  { to: '/reports', label: 'Briefs' },
  { to: '/watches', label: 'Watches' },
  { to: '/settings', label: 'Settings' },
];

function formatActivity(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toISOString().slice(5, 16).replace('T', ' ');
}

const Rail = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const { data: user } = useSession();
  const logout = useLogout();
  const { mobileMenuOpen, setMobileMenuOpen } = useUiStore();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');

  const { data: threads = [] } = useQuery<ThreadSummary[]>({
    queryKey: ['threads'],
    queryFn: listThreads,
    enabled: Boolean(user),
  });

  const renameMut = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => renameThread(id, title),
    onSuccess: () => {
      setEditingId(null);
      qc.invalidateQueries({ queryKey: ['threads'] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteThread(id),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: ['threads'] });
      if (location.pathname === `/chat/${id}`) {
        navigate('/chat');
      }
    },
  });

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
                end={item.to === '/chat'}
                className={({ isActive }) => (isActive ? 'rail-link active' : 'rail-link')}
                onClick={() => setMobileMenuOpen(false)}
              >
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>

        <div
          style={{
            marginTop: 'var(--s3)',
            paddingTop: 'var(--s3)',
            borderTop: '1px solid var(--rule)',
            display: 'flex',
            flexDirection: 'column',
            gap: 'var(--s1)',
            flex: 1,
            overflowY: 'auto',
          }}
        >
          <button
            type="button"
            className="btn-ghost"
            style={{ textAlign: 'left', fontSize: '12px', padding: '4px 6px' }}
            onClick={() => {
              setMobileMenuOpen(false);
              navigate('/chat');
            }}
          >
            + New thread
          </button>

          <ul
            aria-label="Recent threads"
            style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '4px' }}
          >
            {threads.map((t) => {
              const active = location.pathname === `/chat/${t.id}`;
              return (
                <li
                  key={t.id}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '2px',
                    padding: '4px 6px',
                    borderRadius: 'var(--radius)',
                    background: active ? 'var(--bg)' : 'transparent',
                  }}
                >
                  {editingId === t.id ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (editTitle.trim()) {
                          renameMut.mutate({ id: t.id, title: editTitle.trim() });
                        }
                      }}
                    >
                      <input
                        type="text"
                        aria-label="Thread title"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        onBlur={() => setEditingId(null)}
                        autoFocus
                        style={{ width: '100%', fontSize: '12px', padding: '2px 4px' }}
                      />
                    </form>
                  ) : (
                    <>
                      <NavLink
                        to={`/chat/${t.id}`}
                        onClick={() => setMobileMenuOpen(false)}
                        style={{
                          fontSize: '12px',
                          fontWeight: active ? 600 : 400,
                          color: 'var(--ink)',
                          textDecoration: 'none',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                        title={t.title}
                      >
                        {t.title}
                      </NavLink>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '4px',
                        }}
                      >
                        <span className="mono muted" style={{ fontSize: '10px' }}>
                          {formatActivity(t.updated_at)}
                        </span>
                        <div style={{ display: 'flex', gap: '4px' }}>
                          <button
                            type="button"
                            className="btn-ghost"
                            aria-label={`Rename ${t.title}`}
                            style={{ fontSize: '10px', padding: '0 3px' }}
                            onClick={() => {
                              setEditingId(t.id);
                              setEditTitle(t.title);
                            }}
                          >
                            Rename
                          </button>
                          <button
                            type="button"
                            className="btn-ghost"
                            aria-label={`Delete ${t.title}`}
                            style={{ padding: '0 2px' }}
                            onClick={() => deleteMut.mutate(t.id)}
                          >
                            <TrashIcon size={11} />
                          </button>
                        </div>
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        </div>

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
