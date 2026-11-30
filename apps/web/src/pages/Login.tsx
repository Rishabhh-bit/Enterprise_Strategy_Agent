import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import './Login.css';

const Login = () => {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!name.trim() || !email.trim()) {
      setError('Please enter both your name and email.');
      return;
    }
    if (!email.includes('@') || !email.includes('.')) {
      setError('Please enter a valid email address.');
      return;
    }
    // Store user info in localStorage
    localStorage.setItem('esa_user', JSON.stringify({ name: name.trim(), email: email.trim() }));
    navigate('/chat');
  };

  return (
    <div className="login-container">
      <div className="login-card">
        <div className="login-header">
          <div className="logo-box lg">ESA</div>
          <h1>Welcome</h1>
          <p>Enter your details to access Enterprise Strategy Agent</p>
        </div>

        <form className="login-form" onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="name">Full Name</label>
            <input
              type="text"
              id="name"
              placeholder="e.g. Sarah Johnson"
              value={name}
              onChange={(e) => { setName(e.target.value); setError(''); }}
            />
          </div>

          <div className="form-group">
            <label htmlFor="email">Work Email</label>
            <input
              type="email"
              id="email"
              placeholder="name@enterprise.com"
              value={email}
              onChange={(e) => { setEmail(e.target.value); setError(''); }}
            />
          </div>

          {error && <p className="login-error">{error}</p>}

          <button type="submit" className="btn-primary full-width">
            Get Started →
          </button>
        </form>
      </div>
    </div>
  );
};

export default Login;
