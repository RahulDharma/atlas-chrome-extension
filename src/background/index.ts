import { DEFAULT_SETTINGS, STORAGE_KEYS } from '@/configuration/appConfig';

/**
 * ATLAS Manifest V3 Background Service Worker (Phase 1 Foundation).
 *
 * Handles extension lifecycle events and initializes default storage state.
 * AI provider API calls and model routing logic are intentionally excluded in Phase 1.
 */

chrome.runtime.onInstalled.addListener((details) => {
  if (details.reason === 'install') {
    void chrome.storage.local.get([STORAGE_KEYS.SETTINGS], (result) => {
      if (!result[STORAGE_KEYS.SETTINGS]) {
        void chrome.storage.local.set({
          [STORAGE_KEYS.SETTINGS]: DEFAULT_SETTINGS,
        });
      }
    });
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'ATLAS_PING') {
    sendResponse({
      status: 'ok',
      phase: 1,
      version: chrome.runtime.getManifest().version,
    });
    return true;
  }

  return false;
});
