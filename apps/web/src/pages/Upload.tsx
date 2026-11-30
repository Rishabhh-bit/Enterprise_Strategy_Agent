import { useNavigate } from 'react-router-dom';

const Upload = () => {
  const navigate = useNavigate();

  return (
    <div>
      <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s2)' }}>Sources</h1>
      <p className="muted" style={{ marginBottom: 'var(--s4)' }}>
        No sources yet.
      </p>
      <button type="button" className="btn-primary" onClick={() => navigate('/chat')}>
        Back to Threads
      </button>
    </div>
  );
};

export default Upload;
