import { Router } from 'express';
import { createChatController } from '../controllers/chat.controller.js';
import type { ProviderRegistry } from '../providers/ProviderRegistry.js';
import { ChatService } from '../services/chat.service.js';

export function createChatRouter(registry: ProviderRegistry): Router {
  const chatRouter = Router();
  const chatService = new ChatService(registry);
  const chatController = createChatController(chatService);

  chatRouter.post('/chat', chatController);

  return chatRouter;
}
