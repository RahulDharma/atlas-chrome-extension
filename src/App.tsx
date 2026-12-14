import { ExtensionLayout } from '@/layouts/ExtensionLayout';
import { useNavigation } from '@/hooks/useNavigation';
import { useSettings } from '@/hooks/useSettings';
import { AnalyticsPage } from '@/pages/AnalyticsPage';
import { ChatPage } from '@/pages/ChatPage';
import { SettingsPage } from '@/pages/SettingsPage';

export function App() {
  const { activeTab, setActiveTab } = useNavigation('chat');
  const { settings, updateSettings, resetSettings } = useSettings();

  return (
    <ExtensionLayout activeTab={activeTab} onSelectTab={setActiveTab}>
      {activeTab === 'chat' ? (
        <ChatPage settings={settings} onUpdateSettings={updateSettings} />
      ) : null}
      {activeTab === 'analytics' ? <AnalyticsPage /> : null}
      {activeTab === 'settings' ? (
        <SettingsPage
          settings={settings}
          onUpdateSettings={updateSettings}
          onResetSettings={resetSettings}
        />
      ) : null}
    </ExtensionLayout>
  );
}

export default App;
