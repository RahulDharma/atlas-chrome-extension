import { describe, expect, it, beforeEach } from 'vitest';
import { storageService } from '@/services/storageService';

describe('storageService', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it('returns fallback when key is not present', async () => {
    const result = await storageService.get('missing.key', { enabled: true });
    expect(result).toEqual({ enabled: true });
  });

  it('persists and retrieves values via fallback storage', async () => {
    await storageService.set('atlas.test', { theme: 'dark', count: 1 });
    const result = await storageService.get('atlas.test', { theme: 'system', count: 0 });
    expect(result).toEqual({ theme: 'dark', count: 1 });
  });
});
