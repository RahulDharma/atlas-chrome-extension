import cors from 'cors';
import express from 'express';
import rateLimit from 'express-rate-limit';
import helmet from 'helmet';
import { env } from './config/env.js';
import { AppError, errorHandler, notFoundHandler } from './middleware/error.middleware.js';
import type { AIProvider, ProviderId } from './providers/AIProvider.js';
import {
  createDefaultProviderRegistry,
  ProviderRegistry,
} from './providers/ProviderRegistry.js';
import { createChatRouter } from './routes/chat.routes.js';
import { healthRouter } from './routes/health.routes.js';
import { createProvidersRouter } from './routes/providers.routes.js';

export interface AppDependencies {
  providerRegistry?: ProviderRegistry;
  aiProvider?: AIProvider;
}

function resolveRegistry(deps: AppDependencies): ProviderRegistry {
  if (deps.providerRegistry) {
    return deps.providerRegistry;
  }

  if (deps.aiProvider) {
    const providerId = deps.aiProvider.name as ProviderId;
    const registry = new ProviderRegistry(providerId);
    registry.register({
      metadata: {
        id: providerId,
        name: deps.aiProvider.name,
        configured: true,
        defaultModel: 'mock-model',
        type: 'cloud',
      },
      createProvider: () => deps.aiProvider!,
    });
    return registry;
  }

  return createDefaultProviderRegistry();
}

export function createApp(deps: AppDependencies = {}) {
  const app = express();
  const registry = resolveRegistry(deps);

  app.disable('x-powered-by');
  app.use(helmet());

  app.use(
    cors({
      origin: (origin, callback) => {
        // Allow non-browser / same-origin requests (e.g. curl, health checks)
        if (!origin) {
          callback(null, true);
          return;
        }
        if (env.corsOrigins.includes(origin)) {
          callback(null, true);
          return;
        }
        callback(new AppError('Origin not allowed by CORS policy', 403, 'CORS_FORBIDDEN'));
      },
      methods: ['GET', 'POST', 'OPTIONS'],
      allowedHeaders: ['Content-Type', 'Authorization'],
    }),
  );

  app.use(
    rateLimit({
      windowMs: env.rateLimitWindowMs,
      max: env.rateLimitMaxRequests,
      standardHeaders: 'draft-7',
      legacyHeaders: false,
      message: {
        status: 'error',
        code: 'RATE_LIMITED',
        message: 'Too many requests, please try again later.',
      },
    }),
  );

  app.use(express.json({ limit: '100kb' }));

  app.use('/api', healthRouter);
  app.use('/api', createProvidersRouter(registry));
  app.use('/api', createChatRouter(registry));

  app.use(notFoundHandler);
  app.use(errorHandler);

  return app;
}
