import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { PublicRoute } from "./components/PublicRoute";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ChannelsPage } from "./pages/ChannelsPage";
import { EpisodesPage } from "./pages/EpisodesPage";
import { EpisodePlayerPage } from "./pages/EpisodePlayerPage";
import { FeedsPage } from "./pages/FeedsPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";
import { CrossPodcastSearchPage } from "./pages/CrossPodcastSearchPage";
import { EmailPreferencesPage } from "./pages/EmailPreferencesPage";
import { UnsubscribePage } from "./pages/UnsubscribePage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/login"
            element={
              <PublicRoute>
                <LoginPage />
              </PublicRoute>
            }
          />
          <Route
            path="/register"
            element={
              <PublicRoute>
                <RegisterPage />
              </PublicRoute>
            }
          />
          <Route path="/unsubscribe" element={<UnsubscribePage />} />
          <Route
            path="/onboarding"
            element={
              <ProtectedRoute>
                <OnboardingPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/channels"
            element={
              <ProtectedRoute>
                <ChannelsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/recommendations"
            element={
              <ProtectedRoute>
                <RecommendationsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/cross-search"
            element={
              <ProtectedRoute>
                <CrossPodcastSearchPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/episodes"
            element={
              <ProtectedRoute>
                <EpisodesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/episodes/:episodeId/play"
            element={
              <ProtectedRoute>
                <EpisodePlayerPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/feeds"
            element={
              <ProtectedRoute>
                <FeedsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/email-preferences"
            element={
              <ProtectedRoute>
                <EmailPreferencesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/settings"
            element={
              <ProtectedRoute>
                <SettingsPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
