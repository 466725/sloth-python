import type React from 'react';
import { lazy, useEffect } from 'react';
import { BrowserRouter as Router, Route, Routes, useLocation } from 'react-router-dom';
import { Shell } from './components/common';
import { RouteOutletBoundary } from './components/layout/route-boundary';
import { UiLanguageProvider } from './contexts/ui-language-context';
import { useAgentChatStore } from './stores/agent-chat-store';
import './App.css';

const HomePage = lazy(() => import('./pages/home-page'));
const BacktestPage = lazy(() => import('./pages/back-test-page'));
const SettingsPage = lazy(() => import('./pages/settings-page'));
const NotFoundPage = lazy(() => import('./pages/not-found-page'));
const ChatPage = lazy(() => import('./pages/chat-page'));
const DecisionSignalsPage = lazy(() => import('./pages/decision-signals-page'));
const AlertsPage = lazy(() => import('./pages/alerts-page'));
const TokenUsagePage = lazy(() => import('./pages/token-usage-page'));

const AppContent: React.FC = () => {
  const location = useLocation();

  useEffect(() => {
    useAgentChatStore.getState().setCurrentRoute(location.pathname);
  }, [location.pathname]);

  return (
    <Routes>
      <Route
        element={
          <Shell>
            <RouteOutletBoundary />
          </Shell>
        }
      >
        <Route path="/" element={<HomePage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/decision-signals" element={<DecisionSignalsPage />} />
        <Route path="/backtest" element={<BacktestPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/usage" element={<TokenUsagePage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
};

const App: React.FC = () => {
  return (
    <UiLanguageProvider syncWithServer>
      <Router>
        <AppContent />
      </Router>
    </UiLanguageProvider>
  );
};

export default App;
