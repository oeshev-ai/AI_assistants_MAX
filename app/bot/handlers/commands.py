"""Aiogram handlers."""

from __future__ import annotations

from app.bot import runtime as R
from app.bot.album import get_album_hub
from app.bot.constants import (
    Any,
    AssistantStorage,
    Awaitable,
    BaseMiddleware,
    Callable,
    FSMContext,
    MaxObject,
    Message,
    TopicHistoryStorage,
    help_text,
    logger,
    welcome_text,
)
from app.bot.handlers.memory import open_memory
from app.bot.handlers.memory_files import open_files
from app.bot.states import (
    EditAssistantSG,
    MemoryFileSG,
    NewAssistantSG,
    NewTopicSG,
    RememberSG,
    RenameTopicSG,
)
from app.infra.settings import get_settings
from app.memory.file_storage import FileStore
from app.memory.storage import FactStore
from app.storage.pending_media import PendingMediaStorage


async def cmd_start(
    message: Message,
    state: FSMContext,
    assistant_storage: AssistantStorage,
    topic_storage: TopicHistoryStorage,
) -> None:
    """Приветствие. Тему диалога создаёт, меню в чат не ставит."""
    await R._reset_flow(state)
    await R._menu_for(
        message.chat.id,
        assistant_storage,
        topic_storage,
        ensure_topic=True,
    )
    settings = get_settings()
    await message.answer(welcome_text(search_enabled=bool(settings.tavily_api_key)))


async def cmd_help(
    message: Message,
    assistant_storage: AssistantStorage,
    topic_storage: TopicHistoryStorage,
) -> None:
    """Справка. Тему справка не создаёт и меню не показывает."""
    await R._menu_for(message.chat.id, assistant_storage, topic_storage)
    settings = get_settings()
    await message.answer(
        help_text(
            memory_enabled=settings.memory_enabled,
            search_enabled=bool(settings.tavily_api_key),
            file_facts_enabled=settings.memory_file_facts_enabled,
        )
    )


async def cmd_menu(
    message: Message,
    state: FSMContext,
    assistant_storage: AssistantStorage,
    topic_storage: TopicHistoryStorage,
) -> None:
    """Главное меню: персоны, темы и настройки. Повтор заменяет прежнее сообщение."""
    await R._drop_flow(state)
    menu = await R._menu_for(
        message.chat.id,
        assistant_storage,
        topic_storage,
        ensure_topic=True,
    )
    await R._apply_reply_menu(message, menu, state)


async def cmd_cancel(
    message: Message,
    state: FSMContext,
    assistant_storage: AssistantStorage,
    topic_storage: TopicHistoryStorage,
    pending_media: PendingMediaStorage,
    memory_store: FactStore | None = None,
    memory_files: FileStore | None = None,
) -> None:
    """Сбрасывает текущий пошаговый ввод. Без шага отвечает, что отменять нечего."""
    user_id = message.from_user.id if message.from_user else message.chat.id
    had_album = await get_album_hub().cancel_chat(message.chat.id, user_id)
    had_pending = False
    try:
        # Pending ключуется по persona — чистим все слоты пользователя в чате.
        had_pending = await pending_media.clear_user(message.chat.id, user_id)
    except Exception:
        logger.exception(
            "cancel_pending_clear_failed",
            chat_id=message.chat.id,
            user_id=user_id,
        )
        had_pending = False
    from app.bot.held_av import drop_held_av

    if drop_held_av(message.chat.id, user_id):
        had_pending = True
    current = await state.get_state()
    if current is None and not had_album and not had_pending:
        await message.answer("Нечего отменять.")
        return
    if current is None:
        await message.answer("Отменено.")
        return
    return_to_settings = current in {
        EditAssistantSG.name.state,
        EditAssistantSG.prompt.state,
        NewAssistantSG.name.state,
        NewAssistantSG.prompt.state,
        NewAssistantSG.models.state,
    }
    return_to_topics = current in {
        RenameTopicSG.name.state,
        NewTopicSG.name.state,
    }
    return_to_memory = current == RememberSG.text.state
    return_to_files = current in {
        MemoryFileSG.upload.state,
        MemoryFileSG.facts_number.state,
    }
    await R._reset_flow(state)
    if return_to_settings:
        await R._open_settings(message, assistant_storage, state)
    elif return_to_topics:
        await R._open_topics(message, topic_storage, assistant_storage, state)
    elif return_to_memory:
        opened = await open_memory(message, state, memory_store)
        if not opened:
            await message.answer("Отменено.")
    elif return_to_files:
        user_id = message.from_user.id if message.from_user else message.chat.id
        if memory_files is not None and memory_store is not None:
            await open_files(message, state, memory_files, user_id=user_id)
        else:
            await message.answer("Отменено.")


async def cmd_unknown(message: Message) -> None:
    """Отвечает на команду, для которой нет отдельного хендлера."""
    await message.answer("Такой команды нет. Откройте /help или /menu.")


class _CommandLeavesWizard(BaseMiddleware):
    """Любая команда, кроме /cancel, выходит из мастера до своего хендлера."""

    async def __call__(
        self,
        handler: Callable[[MaxObject, dict[str, Any]], Awaitable[Any]],
        event: MaxObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            text = event.text or ""
            state = data.get("state")
            if (
                isinstance(state, FSMContext)
                and text.startswith("/")
                and not text.startswith("/cancel")
            ):
                await R._drop_flow(state)
        return await handler(event, data)
