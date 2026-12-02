import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import type { ReactNode } from 'react';
import AppLayout from './components/layout/AppLayout.tsx';
import Landing from './pages/Landing.tsx';
import Pricing from './pages/Pricing.tsx';
import Security from './pages/Security.tsx';
import Legal from './pages/Legal.tsx';
import Demo from './pages/Demo.tsx';
import Login from './pages/Login.tsx';
import Chat from './pages/Chat.tsx';
import Upload from './pages/Upload.tsx';
import Reports from './pages/Reports.tsx';
import Settings from './pages/Settings.tsx';
import Watches from './pages/Watches.tsx';
import PreviewBanner from './components/PreviewBanner.tsx';
import { useSession } from './lib/auth.ts';
import { ROUTER_BASENAME, STATIC_PREVIEW } from './lib/preview.ts';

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
    <BrowserRouter basename={ROUTER_BASENAME}>
      {STATIC_PREVIEW && <PreviewBanner />}
      <Routes>
        <Route
          path="/"
          element={
            <PublicOnlyRoute>
              <Landing />
            </PublicOnlyRoute>
          }
        />
        <Route path="/pricing" element={<Pricing />} />
        <Route path="/security" element={<Security />} />
        <Route path="/terms" element={<Legal kind="terms" />} />
        <Route path="/privacy" element={<Legal kind="privacy" />} />
        <Route path="/demo" element={<Demo />} />

        <Route
          path="/login"
          element={
            <PublicOnlyRoute>
              <Login />
            </PublicOnlyRoute>
          }
        />
        <Route
          path="/signup"
          element={
            <PublicOnlyRoute>
              <Login />
            </PublicOnlyRoute>
          }
        />
        <Route path="/forgot" element={<Login />} />
        <Route path="/reset" element={<Login />} />
        <Route path="/verify" element={<Login />} />

        <Route
          path="/"
          element={
            <PrivateRoute>
              <AppLayout />
            </PrivateRoute>
          }
        >
          <Route path="chat/:threadId?" element={<Chat />} />
          <Route path="upload" element={<Upload />} />
          <Route path="reports" element={<Reports />} />
          <Route path="watches" element={<Watches />} />
          <Route path="settings/*" element={<Settings />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
