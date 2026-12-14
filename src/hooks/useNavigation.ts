import { useCallback, useEffect, useRef, useState } from 'react';
import { STORAGE_KEYS } from '@/configuration/appConfig';
import { storageService } from '@/services/storageService';
import type { NavigationTab } from '@/types';

const VALID_TABS: NavigationTab[] = ['chat', 'analytics', 'settings'];

export function useNavigation(initialTab: NavigationTab = 'chat') {
  const [activeTab, setActiveTabState] = useState<NavigationTab>(initialTab);
  const hasInteractedRef = useRef(false);

  useEffect(() => {
    let mounted = true;
    void storageService.get<NavigationTab>(STORAGE_KEYS.ACTIVE_TAB, initialTab).then((stored) => {
      if (mounted && !hasInteractedRef.current && VALID_TABS.includes(stored)) {
        setActiveTabState(stored);
      }
    });
    return () => {
      mounted = false;
    };
  }, [initialTab]);

  const setActiveTab = useCallback((tab: NavigationTab) => {
    hasInteractedRef.current = true;
    setActiveTabState(tab);
    void storageService.set(STORAGE_KEYS.ACTIVE_TAB, tab);
  }, []);

  return { activeTab, setActiveTab };
}
