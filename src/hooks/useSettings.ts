import { useCallback, useEffect, useState } from 'react';
import { DEFAULT_SETTINGS, STORAGE_KEYS } from '@/configuration/appConfig';
import { storageService } from '@/services/storageService';
import type { AtlasSettings } from '@/types';

export function useSettings() {
  const [settings, setSettings] = useState<AtlasSettings>(DEFAULT_SETTINGS);
  const [isLoaded, setIsLoaded] = useState(false);

  useEffect(() => {
    let mounted = true;
    void storageService.get<AtlasSettings>(STORAGE_KEYS.SETTINGS, DEFAULT_SETTINGS).then((stored) => {
      if (mounted) {
        setSettings({ ...DEFAULT_SETTINGS, ...stored });
        setIsLoaded(true);
      }
    });
    return () => {
      mounted = false;
    };
  }, []);

  const updateSettings = useCallback((patch: Partial<AtlasSettings>) => {
    setSettings((prev) => {
      const next = { ...prev, ...patch };
      void storageService.set(STORAGE_KEYS.SETTINGS, next);
      return next;
    });
  }, []);

  const resetSettings = useCallback(() => {
    setSettings(DEFAULT_SETTINGS);
    void storageService.set(STORAGE_KEYS.SETTINGS, DEFAULT_SETTINGS);
  }, []);

  return { settings, isLoaded, updateSettings, resetSettings };
}
