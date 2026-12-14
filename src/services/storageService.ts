/**
 * Abstraction over chrome.storage.local with a safe localStorage fallback
 * for local Vite preview and unit/E2E test environments.
 */

function hasChromeStorage(): boolean {
  return (
    typeof chrome !== 'undefined' &&
    typeof chrome.storage !== 'undefined' &&
    typeof chrome.storage.local !== 'undefined'
  );
}

export const storageService = {
  async get<T>(key: string, fallback: T): Promise<T> {
    if (hasChromeStorage()) {
      return new Promise<T>((resolve) => {
        chrome.storage.local.get([key], (result) => {
          if (chrome.runtime?.lastError) {
            resolve(fallback);
            return;
          }
          const value = result[key] as T | undefined;
          resolve(value !== undefined ? value : fallback);
        });
      });
    }

    try {
      const raw = window.localStorage.getItem(key);
      if (!raw) {
        return fallback;
      }
      return JSON.parse(raw) as T;
    } catch {
      return fallback;
    }
  },

  async set<T>(key: string, value: T): Promise<void> {
    if (hasChromeStorage()) {
      return new Promise<void>((resolve) => {
        chrome.storage.local.set({ [key]: value }, () => {
          resolve();
        });
      });
    }

    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // Ignore storage quota or serialization errors in fallback mode.
    }
  },
};
