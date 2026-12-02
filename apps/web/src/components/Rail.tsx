import { useEffect, useState } from 'react';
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
  const [showShortcuts, setShowShortcuts] = useState(false);

  useEffect(() => {
    let lastKey = '';
    let lastAt = 0;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput =
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable);
      if (e.key === 'Escape' && showShortcuts) {
        setShowShortcuts(false);
        return;
      }
      if (inInput || e.metaKey || e.ctrlKey || e.altKey) return;
      const now = Date.now();
      if (e.key === '?') {
        e.preventDefault();
        setShowShortcuts((v) => !v);
        return;
      }
      if (e.key === 'n') {
        e.preventDefault();
        navigate('/chat');
        return;
      }
      if (e.key === '/') {
        const box = document.querySelector<HTMLTextAreaElement>('.ledger-composer textarea');
        if (box) {
          e.preventDefault();
          box.focus();
        }
        return;
      }
      if (lastKey === 'g' && now - lastAt < 800) {
        if (e.key === 't') {
          e.preventDefault();
          navigate('/chat');
        } else if (e.key === 's') {
          e.preventDefault();
          navigate('/upload');
        }
        lastKey = '';
        return;
      }
      lastKey = e.key;
      lastAt = now;
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [navigate, showShortcuts]);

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
        <div>
          <span className="rail-wordmark">ESA</span>
          {user?.tenant_name && (
            <div className="muted" style={{ fontSize: '11px', marginTop: '2px' }}>
              {user.tenant_name}
            </div>
          )}
        </div>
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

      {showShortcuts && (
        <div
          role="dialog"
          aria-label="Keyboard shortcuts"
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.4)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 50,
          }}
          onClick={() => setShowShortcuts(false)}
        >
          <div
            style={{
              background: 'var(--surface)',
              border: '1px solid var(--rule)',
              borderRadius: 'var(--radius)',
              padding: 'var(--s5)',
              width: '320px',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3 style={{ fontSize: '15px', fontWeight: 600, marginBottom: 'var(--s3)' }}>
              Keyboard shortcuts
            </h3>
            <ul style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '13px' }}>
              <li><span className="mono">g t</span> — Go to Threads</li>
              <li><span className="mono">g s</span> — Go to Sources</li>
              <li><span className="mono">n</span> — New thread</li>
              <li><span className="mono">/</span> — Focus composer</li>
              <li><span className="mono">?</span> — Toggle shortcuts</li>
            </ul>
          </div>
        </div>
      )}
    </aside>
  );
};

export default Rail;
