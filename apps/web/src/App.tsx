import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import type { ReactNode } from 'react';
import AppLayout from './components/layout/AppLayout.tsx';
import Login from './pages/Login.tsx';
import Chat from './pages/Chat.tsx';
import Upload from './pages/Upload.tsx';
import Reports from './pages/Reports.tsx';
import Settings from './pages/Settings.tsx';
import Watches from './pages/Watches.tsx';
import { useSession } from './lib/auth.ts';

const PrivateRoute = ({ children }: { children: ReactNode }) => {
  const { data: user, isLoading } = useSession();
  if (isLoading) return null;
  return user ? <>{children}</> : <Navigate to="/login" replace />;
};

const PublicOnlyRoute = ({ children }: { children: ReactNode }) => {
  const { data: user, isLoading } = useSession();
  if (isLoading) return null;
  return user ? <Navigate to="/chat" replace /> : <>{children}</>;
};

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={
            <PublicOnlyRoute>
              <Login />
            </PublicOnlyRoute>
          }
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
          <Route path="chat/:threadId?" element={<Chat />} />
          <Route path="upload" element={<Upload />} />
          <Route path="reports" element={<Reports />} />
          <Route path="watches" element={<Watches />} />
          <Route path="settings/*" element={<Settings />} />
        </Route>

        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
