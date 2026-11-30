import { useNavigate } from 'react-router-dom';

const Reports = () => {
  const navigate = useNavigate();

  return (
    <div>
      <h1 style={{ fontSize: '20px', fontWeight: 600, marginBottom: 'var(--s2)' }}>Briefs</h1>
      <p className="muted" style={{ marginBottom: 'var(--s4)' }}>
        No exported briefs yet.
      </p>
      <button type="button" className="btn-primary" onClick={() => navigate('/chat')}>
        Go to Threads
      </button>
    </div>
  );
};

export default Reports;
