import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { ChaptersPage } from './pages/ChaptersPage';
import { CreateVideoPage } from './pages/CreateVideoPage';
import { DashboardPage } from './pages/DashboardPage';
import { MediaLibraryPage } from './pages/MediaLibraryPage';
import { MonitorPage } from './pages/MonitorPage';
import { ProjectDetailsPage } from './pages/ProjectDetailsPage';
import { SettingsPage } from './pages/SettingsPage';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/create" element={<CreateVideoPage />} />
          <Route path="/projects/:id" element={<ProjectDetailsPage />} />
          <Route path="/chapters" element={<ChaptersPage />} />
          <Route path="/monitor" element={<MonitorPage />} />
          <Route path="/library" element={<MediaLibraryPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
