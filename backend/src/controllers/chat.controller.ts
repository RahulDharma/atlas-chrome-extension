import type { NextFunction, Request, Response } from 'express';
import { z } from 'zod';
import { AppError } from '../middleware/error.middleware.js';
import type { ChatService } from '../services/chat.service.js';

const MAX_MESSAGE_LENGTH = 10_000;
const MAX_MODEL_LENGTH = 120;

const chatRequestSchema = z.object({
  message: z
    .string({
      required_error: 'Message is required',
      invalid_type_error: 'Message must be a string',
    })
    .trim()
    .min(1, 'Message cannot be empty')
    .max(
      MAX_MESSAGE_LENGTH,
      `Message exceeds maximum length of ${MAX_MESSAGE_LENGTH} characters`,
    ),
  provider: z
    .enum(['gemini', 'openai', 'anthropic', 'ollama', 'auto'])
    .optional(),
  model: z
    .string()
    .trim()
    .min(1, 'Model cannot be empty')
    .max(MAX_MODEL_LENGTH, `Model exceeds maximum length of ${MAX_MODEL_LENGTH} characters`)
    .optional(),
});

export function createChatController(chatService: ChatService) {
  return async function chatController(
    req: Request,
    res: Response,
    next: NextFunction,
  ): Promise<void> {
    try {
      const parsed = chatRequestSchema.safeParse(req.body);
      if (!parsed.success) {
        const message = parsed.error.issues[0]?.message ?? 'Invalid request body';
        throw new AppError(message, 400, 'VALIDATION_ERROR');
      }

      const result = await chatService.generateReply({
        message: parsed.data.message,
        provider: parsed.data.provider,
        model: parsed.data.model,
      });

      res.status(200).json({
        success: true,
        provider: result.provider,
        model: result.model,
        response: result.response,
      });
    } catch (err) {
      next(err);
    }
  };
}
