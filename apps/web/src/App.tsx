import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from './components/layout/AppLayout.tsx';
import Login from './pages/Login.tsx';
import Chat from './pages/Chat.tsx';
import Upload from './pages/Upload.tsx';
import Reports from './pages/Reports.tsx';
import Settings from './pages/Settings.tsx';
import type { ReactNode } from 'react';

const isLoggedIn = (): boolean => !!localStorage.getItem('esa_user');

const PrivateRoute = ({ children }: { children: ReactNode }) => {
  return isLoggedIn() ? <>{children}</> : <Navigate to="/login" replace />;
};

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={isLoggedIn() ? <Navigate to="/chat" replace /> : <Login />}
        />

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

        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
