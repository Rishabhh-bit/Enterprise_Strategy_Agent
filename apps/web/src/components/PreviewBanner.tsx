const REPO_URL = 'https://github.com/Rishabhh-bit/Enterprise_Strategy_Agent';

const PreviewBanner = () => (
  <div
    role="note"
    style={{
      background: 'var(--surface)',
      borderBottom: '1px solid var(--rule)',
      color: 'var(--ink-2)',
      fontSize: '13px',
      padding: 'var(--s2) var(--s5)',
      textAlign: 'center',
    }}
  >
    Static preview of the ESA interface. Sign-in and live workspaces need the backend, which is not hosted on GitHub Pages.{' '}
    <a href={REPO_URL} target="_blank" rel="noreferrer">
      View the source
    </a>
    .
  </div>
);

export default PreviewBanner;
