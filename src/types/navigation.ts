export type NavigationTab = 'chat' | 'analytics' | 'settings';

export interface NavigationItem {
  id: NavigationTab;
  label: string;
  description: string;
}
