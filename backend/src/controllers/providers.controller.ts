import type { Request, Response } from 'express';
import type { ProviderRegistry } from '../providers/ProviderRegistry.js';

export function createProvidersController(registry: ProviderRegistry) {
  return function providersController(_req: Request, res: Response): void {
    res.status(200).json({
      success: true,
      providers: registry.listProviders(),
    });
  };
}
