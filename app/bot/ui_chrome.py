"""Chrome/меню/busy/flow и middleware очистки чата."""

from __future__ import annotations

from app.bot.constants import (
    _CHROME,
    _CHROME_BUCKET,
    _FLOW_KEYS,
    _KEEP_OUTGOING,
    _MENU_ANCHOR,
    _MENU_STALE,
    _SCREEN_KEYS,
    _SCREEN_PICKER,
    Any,
    Awaitable,
    BaseMiddleware,
    Callable,
    CallbackQuery,
    FSMContext,
    InlineKeyboardMarkup,
    MaxBadRequest,
    MaxObject,
    Message,
    Token,
    logger,
)
from app.bot.models import (  # noqa: F401
    _chosen_model_line,
    _clip_label,
    _clip_tts_text,
    _compatible_tts_voice,
    _confirm_row,
    _default_image_size,
    _display_image_size,
    _fit_screen,
    _hints_block,
    _image_model_of,
    _menu_button,
    _model_keyboard,
    _optional_model,
    _page_bounds,
    _pager_row,
    _reply_menu,
    _resolve_profile_tts_voice,
    _should_send_voice_reply,
    _size_choices,
    _stored_image_size,
    _text_model_of,
    _topic_display_name,
    _tts_model_of,
    _tts_voices_for,
    _vision_model_of,
)
from app.bot.states import MemoryFileSG
from app.max.types import MessageId, is_message_id


def _query_message(query: CallbackQuery) -> Message | None:
    """Сообщение кнопки. Служебные callback без сообщения пропускаются."""
    message = query.message
    if isinstance(message, Message):
        return message
    return None


def _release_outgoing(token: Token[bool] | None) -> Token[bool] | None:
    """Снимает запрет учёта исходящих сообщений, если он ещё включён."""
    if token is not None:
        _KEEP_OUTGOING.reset(token)
    return None


async def _append_chrome(state: FSMContext, ids: list[MessageId]) -> None:
    """Запоминает служебные сообщения бота, чтобы позже убрать их из чата."""
    if not ids:
        return
    data = await state.get_data()
    current = data.get(_CHROME)
    merged: list[MessageId] = []
    if isinstance(current, list):
        merged.extend(item for item in current if is_message_id(item))
    for item in ids:
        if item not in merged:
            merged.append(item)
    if len(merged) > 50:
        merged = merged[-50:]
    await state.update_data({_CHROME: merged})


async def _reset_flow(state: FSMContext) -> None:
    """Сбрасывает шаг мастера и сохраняет id сообщения, которое держит меню."""
    data = await state.get_data()
    anchor = data.get(_MENU_ANCHOR)
    stale = data.get(_MENU_STALE)
    chrome = data.get(_CHROME)
    await state.clear()
    kept: dict[str, Any] = {}
    if is_message_id(anchor):
        kept[_MENU_ANCHOR] = anchor
    if isinstance(stale, list) and stale:
        kept[_MENU_STALE] = [item for item in stale if is_message_id(item)]
    if isinstance(chrome, list):
        kept[_CHROME] = chrome
    if kept:
        await state.update_data(kept)


async def _delete_bot_message(message: Message) -> None:
    """Удаляет сообщение бота. Сбой Telegram не пробрасываем — это уборка."""
    from app.max.errors import MaxNetworkError

    try:
        await message.delete()
    except MaxBadRequest as exc:
        if "message to delete not found" in str(exc):
            logger.debug("Сообщение уже удалено: %s", exc)
            return
        logger.warning("Не удалось удалить сообщение: %s", exc)
    except MaxNetworkError as exc:
        logger.warning("Не удалось удалить сообщение (сеть): %s", exc)
    except Exception as exc:
        logger.warning("Не удалось удалить сообщение: %s", exc)


def _menu_ids_to_delete(data: dict[str, Any]) -> list[MessageId]:
    """Текущий якорь меню и неотёсанные старые сообщения с кнопками."""
    found: list[MessageId] = []
    seen: set[MessageId] = set()
    for item in (data.get(_MENU_ANCHOR), *(data.get(_MENU_STALE) or ())):
        if not is_message_id(item) or item in seen:
            continue
        seen.add(item)
        found.append(item)
    return found


async def _delete_menu_messages(
    message: Message, message_ids: list[MessageId]
) -> list[MessageId]:
    """Удаляет сообщения меню. Возвращает id, которые убрать не удалось."""
    bot = message.bot
    if bot is None or not message_ids:
        return list(message_ids)
    leftover: list[MessageId] = []
    for item in message_ids:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=item)
        except MaxBadRequest as exc:
            logger.debug(
                "menu_message_already_gone",
                chat_id=message.chat.id,
                message_id=item,
                error=str(exc),
            )
        except Exception as exc:
            leftover.append(item)
            logger.warning(
                "menu_message_delete_failed",
                chat_id=message.chat.id,
                message_id=item,
                error=str(exc),
            )
    return leftover[-20:]


async def _drop_menu_anchor(message: Message, state: FSMContext) -> None:
    """Убирает текущее меню из чата, чтобы оно не торчало среди реплик."""
    data = await state.get_data()
    leftover = await _delete_menu_messages(message, _menu_ids_to_delete(data))
    payload: dict[str, Any] = {_MENU_ANCHOR: None, _MENU_STALE: leftover}
    await state.update_data(payload)


async def _apply_reply_menu(
    message: Message, menu: InlineKeyboardMarkup, state: FSMContext
) -> None:
    """Отправляет меню отдельным сообщением и убирает предыдущую копию.

    В чате меню не держится: его вызывает /menu. Повторная команда
    заменяет старое сообщение, чтобы кнопки не копились.
    """
    data = await state.get_data()
    old_ids = _menu_ids_to_delete(data)
    token = _KEEP_OUTGOING.set(True)
    try:
        sent = await message.answer("Главное меню", reply_markup=menu)
    finally:
        _KEEP_OUTGOING.reset(token)
    leftover = await _delete_menu_messages(
        message, [item for item in old_ids if item != sent.message_id]
    )
    await state.update_data({_MENU_ANCHOR: sent.message_id, _MENU_STALE: leftover})


async def _sweep_chrome(message: Message, state: FSMContext) -> None:
    """Удаляет настройки и прочие служебные реплики.

    Сообщение /menu не входит в служебные и здесь не удаляется.
    """
    stored = await state.get_data()
    raw_ids = stored.get(_CHROME)
    if not isinstance(raw_ids, list) or not raw_ids:
        return
    anchor = stored.get(_MENU_ANCHOR)
    bot = message.bot
    if bot is not None:
        from app.max.errors import MaxNetworkError

        for item in raw_ids:
            if not is_message_id(item) or item == anchor:
                continue
            try:
                await bot.delete_message(chat_id=message.chat.id, message_id=item)
            except MaxBadRequest:
                logger.debug(
                    "Служебное сообщение уже удалено chat_id=%s message_id=%s",
                    message.chat.id,
                    item,
                )
            except (MaxNetworkError, Exception) as exc:
                logger.warning(
                    "chrome_delete_failed",
                    chat_id=message.chat.id,
                    message_id=item,
                    error=str(exc),
                )
    refreshed = await state.get_data()
    for key in _SCREEN_KEYS:
        refreshed.pop(key, None)
    refreshed[_CHROME] = []
    await state.set_data(refreshed)


async def _cleanup_wizard_ui(
    message: Message,
    state: FSMContext,
    *,
    also_delete: list[MessageId] | None = None,
) -> None:
    """Сразу убирает UI мастера. Нужно после шагов, которые заканчиваются callback.

    Обычная очистка срабатывает только на Message; «Готово» при создании
    персоны — callback, поэтому экран моделей иначе остаётся в чате.
    """
    stored = await state.get_data()
    merged: list[MessageId] = []
    raw_ids = stored.get(_CHROME)
    if isinstance(raw_ids, list):
        merged.extend(item for item in raw_ids if is_message_id(item))
    for item in also_delete or []:
        if item not in merged:
            merged.append(item)
    await state.update_data({_CHROME: merged})
    await _sweep_chrome(message, state)


class _CleanChat(BaseMiddleware):
    """Убирает служебные реплики бота и прежнее меню /menu.

    Сообщения пользователя MAX удалить не даёт. Новое меню ставит только
    команда /menu, уже после того как старое снято.
    """

    async def __call__(
        self,
        handler: Callable[[MaxObject, dict[str, Any]], Awaitable[Any]],
        event: MaxObject,
        data: dict[str, Any],
    ) -> Any:
        state = data.get("state")
        bucket: list[MessageId] = []
        token = _CHROME_BUCKET.set(bucket)
        try:
            if isinstance(event, Message) and isinstance(state, FSMContext):
                current = await state.get_state()
                # «Добавить файл» как раз ждёт фото или документ.
                waiting_file = current == MemoryFileSG.upload.state
                if (
                    current is not None
                    and not waiting_file
                    and (event.photo or event.document)
                ):
                    keep = _KEEP_OUTGOING.set(True)
                    try:
                        await event.answer(
                            "Сначала завершите текущий шаг или нажмите /cancel."
                        )
                    finally:
                        _release_outgoing(keep)
                    return None
                # Прежнее /menu уходит до ответа; команда /menu ставит новое.
                await _drop_menu_anchor(event, state)
                await _sweep_chrome(event, state)
            return await handler(event, data)
        finally:
            if isinstance(state, FSMContext):
                await _append_chrome(state, bucket)
            _CHROME_BUCKET.reset(token)


async def _forget_message_screens(
    state: FSMContext, message_id: MessageId, *extra_keys: str
) -> None:
    """Сбрасывает screen_* (и доп. ключи), если они указывают на это сообщение."""
    data = await state.get_data()
    changed = False
    for key in (*_SCREEN_KEYS, *extra_keys):
        if data.get(key) == message_id:
            data.pop(key, None)
            changed = True
    if changed:
        await state.set_data(data)


async def _dismiss_open_picker(message: Message, state: FSMContext) -> None:
    """Удаляет отдельный экран выбора, если он ещё висит в чате."""
    data = await state.get_data()
    picker_id = data.get(_SCREEN_PICKER)
    bot = message.bot
    if not is_message_id(picker_id) or bot is None or picker_id == message.message_id:
        return
    try:
        await bot.delete_message(chat_id=message.chat.id, message_id=picker_id)
    except MaxBadRequest as exc:
        logger.warning("Не удалось закрыть выбор модели: %s", exc)
    data.pop(_SCREEN_PICKER, None)
    await state.set_data(data)


async def _close_screen(message: Message, state: FSMContext, key: str) -> None:
    """Удаляет экран с кнопками и забывает его id, чтобы не править пустое место."""
    from app.max.errors import MaxNetworkError

    try:
        await message.delete()
    except (MaxBadRequest, MaxNetworkError) as exc:
        logger.warning("Не удалось удалить экран: %s", exc)
    await _forget_message_screens(state, message.message_id, key)


async def _edit_inline(
    message: Message, text: str, markup: InlineKeyboardMarkup | None
) -> None:
    """Правит текст и кнопки. Повтор того же текста Telegram не считает ошибкой."""
    try:
        await message.edit_text(text, reply_markup=markup)
    except MaxBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.warning("Не удалось обновить сообщение: %s", exc)


_BUSY_STEP = (
    "Сначала завершите текущий шаг или нажмите «Отмена», затем пришлите файл ещё раз."
)


async def _reject_if_busy(message: Message, state: FSMContext) -> bool:
    """True, если открыт wizard: медиа/голос не берём и говорим об этом."""
    if await state.get_state() is None:
        return False
    await message.answer(_BUSY_STEP)
    return True


async def _drop_flow(state: FSMContext) -> None:
    """Выходит из пошагового ввода и сохраняет id уже открытых экранов."""
    data = await state.get_data()
    kept = {key: value for key, value in data.items() if key not in _FLOW_KEYS}
    await state.set_state(None)
    await state.set_data(kept)


async def _promote_menu_to_screen(
    message: Message,
    state: FSMContext,
    key: str,
    data: dict[str, Any],
    message_id: MessageId,
) -> None:
    """Меню стало экраном: якорь снимаем, id идёт в chrome для поздней уборки."""
    bucket = _CHROME_BUCKET.get()
    if bucket is not None and message_id not in bucket:
        bucket.append(message_id)
    stale = [item for item in _menu_ids_to_delete(data) if item != message_id]
    leftover = await _delete_menu_messages(message, stale)
    await state.update_data(
        {key: message_id, _MENU_ANCHOR: None, _MENU_STALE: leftover}
    )


async def _upsert_screen(
    message: Message,
    state: FSMContext,
    key: str,
    text: str,
    markup: InlineKeyboardMarkup,
) -> None:
    """Правит текущий экран или сообщение /menu. Новое — только если править нечего.

    Удаление /menu и сразу sendMessage клиент MAX показывает как мигание:
    пузырь появляется, пропадает и рисуется снова. Вложенные кнопки уже
    только edit, поэтому не мигают.
    """
    data = await state.get_data()
    bot = message.bot
    screen_id = data.get(key)
    menu_id = data.get(_MENU_ANCHOR)
    pressed = getattr(message, "message_id", None)
    # Кнопка на уже открытом экране заменяет этот пузырь, даже если ключ другой.
    owns_screen = is_message_id(pressed) and any(
        data.get(item) == pressed for item in _SCREEN_KEYS
    )
    target: MessageId | None = None
    reused_menu = False
    if owns_screen:
        target = pressed
    elif is_message_id(screen_id):
        target = screen_id
    elif is_message_id(menu_id):
        target = menu_id
        reused_menu = True

    if target is not None and bot is not None:
        try:
            await bot.edit_message_text(
                text,
                chat_id=message.chat.id,
                message_id=target,
                reply_markup=markup,
            )
        except MaxBadRequest as exc:
            lowered = str(exc).lower()
            if "message is not modified" in lowered:
                if reused_menu:
                    await _promote_menu_to_screen(message, state, key, data, target)
                elif owns_screen and data.get(key) != target:
                    await state.update_data({key: target})
                return
            logger.warning("Не удалось обновить экран: %s", exc)
        else:
            if reused_menu:
                await _promote_menu_to_screen(message, state, key, data, target)
            elif owns_screen and data.get(key) != target:
                await state.update_data({key: target})
            return

    await _drop_menu_anchor(message, state)
    sent = await message.answer(text, reply_markup=markup)
    await state.update_data({key: sent.message_id})
