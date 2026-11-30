import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from './components/layout/AppLayout';
import Login from './pages/Login';
import Chat from './pages/Chat';
import Upload from './pages/Upload';
import Reports from './pages/Reports';
import Settings from './pages/Settings';

// Simple auth check — user must have set their name via the login page
const isLoggedIn = () => !!localStorage.getItem('esa_user');

const PrivateRoute = ({ children }) => {
  return isLoggedIn() ? children : <Navigate to="/login" replace />;
};

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* If already logged in, redirect away from login */}
        <Route
          path="/login"
          element={isLoggedIn() ? <Navigate to="/chat" replace /> : <Login />}
        />

        {/* Protected layout */}
        <Route
          path="/"
          element={
            <PrivateRoute>
              <AppLayout />
            </PrivateRoute>
          }
        >
          <Route index element={<Navigate to="/chat" replace />} />
          <Route path="chat" element={<Chat />} />
          <Route path="upload" element={<Upload />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings/*" element={<Settings />} />
        </Route>

        {/* Fallback */}
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
