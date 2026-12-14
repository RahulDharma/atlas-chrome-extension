import { Router } from 'express';
import { createProvidersController } from '../controllers/providers.controller.js';
import type { ProviderRegistry } from '../providers/ProviderRegistry.js';

export function createProvidersRouter(registry: ProviderRegistry): Router {
  const providersRouter = Router();
  const providersController = createProvidersController(registry);

  providersRouter.get('/providers', providersController);

  return providersRouter;
}
