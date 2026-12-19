import React, { useState } from 'react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { ThemeProvider } from './contexts/ThemeContext';
import { PreferencesProvider } from './contexts/PreferencesContext';
import { Navbar } from './components/layout/Navbar';
import { Sidebar } from './components/layout/Sidebar';
import { LandingPage } from './pages/LandingPage';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { DocumentsPage } from './pages/DocumentsPage';
import { ChatPage } from './pages/ChatPage';
import { WorkspacesPage } from './pages/WorkspacesPage';
import { SettingsPage } from './pages/SettingsPage';
import { Loader2 } from 'lucide-react';

const MainApp: React.FC = () => {
  const { isAuthenticated, isLoading } = useAuth();
  const [showAuth, setShowAuth] = useState(false);
  const [currentTab, setCurrentTab] = useState('dashboard');
  const [chatScopedDocIds, setChatScopedDocIds] = useState<string[]>([]);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleOpenChatWithDoc = (docId?: string) => {
    if (docId) {
      setChatScopedDocIds([docId]);
    }
    setCurrentTab('chat');
  };

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center gap-3 text-slate-400">
        <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
        <span className="text-xs font-mono">Initializing DocMind AI vault...</span>
      </div>
    );
  }

  if (!isAuthenticated) {
    if (showAuth) {
      return (
        <AuthPage
          onBackToLanding={() => setShowAuth(false)}
          onSuccess={() => setShowAuth(false)}
        />
      );
    }
    return <LandingPage onGetStarted={() => setShowAuth(true)} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-emerald-500 selection:text-slate-950">
      <Navbar
        onToggleMobileNav={() => setMobileMenuOpen((prev) => !prev)}
      />

      <div className="flex-1 flex max-w-7xl w-full mx-auto relative">
        <Sidebar
          currentTab={currentTab}
          onTabChange={(tab) => {
            setCurrentTab(tab);
            setMobileMenuOpen(false);
          }}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto min-w-0">
          {currentTab === 'dashboard' && <DashboardPage onNavigateTab={setCurrentTab} />}
          {currentTab === 'documents' && (
            <DocumentsPage onAskDocument={(docId) => handleOpenChatWithDoc(docId)} />
          )}
          {currentTab === 'chat' && (
            <ChatPage
              initialDocIds={chatScopedDocIds}
              onClearInitialDocs={() => setChatScopedDocIds([])}
            />
          )}
          {currentTab === 'workspaces' && <WorkspacesPage />}
          {currentTab === 'settings' && <SettingsPage />}
        </main>
      </div>
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <PreferencesProvider>
        <AuthProvider>
          <MainApp />
        </AuthProvider>
      </PreferencesProvider>
    </ThemeProvider>
  );
};

export default App;
