from fastapi import APIRouter, Request

from app.db.database import Database
from app.providers.base import GenerateTextInput
from app.providers.registry import ProviderRegistry
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def post_chat(payload: ChatRequest, request: Request) -> ChatResponse:
    registry: ProviderRegistry = request.app.state.registry
    db: Database = request.app.state.db

    provider = (
        registry.get(payload.provider)
        if payload.provider is not None
        else registry.get_default()
    )
    result = await provider.generate_text(
        GenerateTextInput(
            message=payload.message,
            model=payload.model,
        )
    )

    conversation_id = await db.ensure_conversation(payload.conversation_id)
    await db.add_message(
        conversation_id=conversation_id,
        role="user",
        content=payload.message,
    )
    await db.add_message(
        conversation_id=conversation_id,
        role="assistant",
        content=result.response,
        provider=result.provider,
        model=result.model,
    )

    return ChatResponse(
        success=True,
        provider=result.provider,
        model=result.model,
        conversation_id=conversation_id,
        response=result.response,
    )
