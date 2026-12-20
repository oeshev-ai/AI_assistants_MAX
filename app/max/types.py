"""Сообщения, кнопки и бот поверх клиента MAX."""

from __future__ import annotations

import asyncio
import io
from typing import Any, TypeGuard

import structlog

from app.max.client import MaxClient
from app.max.errors import MaxBadRequest, MaxNetworkError
from app.max.formatting import prepare_outgoing_text

logger = structlog.get_logger("max.types")

_UNSET = object()
_NOT_READY = "attachment.not.ready"
_UPLOAD_BACKOFF = (0.4, 0.8, 1.6, 3.2)


MessageId = str | int


def is_message_id(value: object) -> TypeGuard[MessageId]:
    """Id сообщения MAX — строка. Старые числовые id тоже считаем."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value > 0
    return isinstance(value, str) and bool(value)


class MaxObject:
    """База событий для middleware."""


class User:
    def __init__(
        self,
        id: int,
        *,
        first_name: str = "",
        is_bot: bool = False,
        username: str | None = None,
    ) -> None:
        self.id = id
        self.first_name = first_name
        self.is_bot = is_bot
        self.username = username


class Chat:
    def __init__(self, id: int, type: str = "dialog") -> None:
        self.id = id
        self.type = type


class File:
    """Вложение. ``file_id`` — URL, по которому бот скачивает байты."""

    def __init__(
        self,
        file_id: str,
        *,
        file_unique_id: str = "",
        file_size: int | None = None,
        file_name: str | None = None,
        mime_type: str | None = None,
        duration: int | None = None,
        width: int | None = None,
        height: int | None = None,
        length: int | None = None,
    ) -> None:
        self.file_id = file_id
        self.file_unique_id = file_unique_id
        self.file_size = file_size
        self.file_name = file_name
        self.mime_type = mime_type
        self.duration = duration
        self.width = width
        self.height = height
        self.length = length


class BufferedInputFile:
    def __init__(self, file: bytes, filename: str) -> None:
        self.data = file
        self.filename = filename


class InlineKeyboardButton:
    def __init__(
        self,
        text: str,
        callback_data: str | None = None,
        style: str | None = None,
        **_kwargs: object,
    ) -> None:
        self.text = text
        self.callback_data = callback_data
        self.style = style


class InlineKeyboardMarkup:
    def __init__(self, inline_keyboard: list[list[InlineKeyboardButton]]) -> None:
        self.inline_keyboard = inline_keyboard


class KeyboardButton:
    def __init__(self, text: str, **_kwargs: object) -> None:
        self.text = text


class ReplyKeyboardMarkup:
    """Сохранён как тип. В MAX уходит inline-клавиатурой с callback = текст."""

    def __init__(
        self,
        keyboard: list[list[KeyboardButton]],
        resize_keyboard: bool = True,
        is_persistent: bool = True,
        **_kwargs: object,
    ) -> None:
        self.keyboard = keyboard
        self.resize_keyboard = resize_keyboard
        self.is_persistent = is_persistent


class BotCommand:
    def __init__(self, command: str, description: str) -> None:
        self.command = command
        self.description = description


# Bot API MAX: intent = default | positive | negative. style у нас — success/danger.
_STYLE_TO_INTENT: dict[str, str] = {
    "success": "positive",
    "danger": "negative",
    "positive": "positive",
    "negative": "negative",
    "default": "default",
}


def _callback_intent(style: str | None) -> str | None:
    """MAX ``intent`` из локального ``style``. Неизвестный стиль не шлём."""
    if not style:
        return None
    return _STYLE_TO_INTENT.get(style.strip().lower())


def _text_body(text: str) -> dict[str, Any]:
    """Текст сообщения и ``format``, если в нём есть разметка MAX."""
    prepared, fmt = prepare_outgoing_text(text)
    body: dict[str, Any] = {"text": prepared}
    if fmt:
        body["format"] = fmt
    return body


def keyboard_attachment(markup: object | None) -> dict[str, Any] | None:
    """Вложение ``inline_keyboard``. Пустая клавиатура — ``None``."""
    rows: list[list[dict[str, str]]] = []
    if isinstance(markup, InlineKeyboardMarkup):
        source = markup.inline_keyboard
        for inline_row in source:
            buttons: list[dict[str, str]] = []
            for button in inline_row:
                text = (button.text or "")[:128]
                payload = (button.callback_data or "")[:1024]
                if not text or not payload:
                    continue
                entry: dict[str, str] = {
                    "type": "callback",
                    "text": text,
                    "payload": payload,
                }
                intent = _callback_intent(getattr(button, "style", None))
                if intent is not None:
                    entry["intent"] = intent
                buttons.append(entry)
            if buttons:
                rows.append(buttons[:7])
    elif isinstance(markup, ReplyKeyboardMarkup):
        for reply_buttons in markup.keyboard:
            reply_row: list[dict[str, str]] = []
            for reply_button in reply_buttons:
                text = (reply_button.text or "")[:128]
                if not text:
                    continue
                reply_row.append(
                    {"type": "callback", "text": text, "payload": text[:1024]}
                )
            if reply_row:
                rows.append(reply_row[:7])
    if not rows:
        return None
    return {"type": "inline_keyboard", "payload": {"buttons": rows[:30]}}


class Message(MaxObject):
    def __init__(
        self,
        *,
        message_id: str | int = "",
        chat: Chat | None = None,
        from_user: User | None = None,
        text: str | None = None,
        caption: str | None = None,
        photo: list[File] | None = None,
        voice: File | None = None,
        audio: File | None = None,
        video: File | None = None,
        video_note: File | None = None,
        document: File | None = None,
        media_group_id: str | None = None,
        bot: Bot | None = None,
        date: object = None,
    ) -> None:
        self.message_id = message_id
        self.chat = chat or Chat(id=0)
        self.from_user = from_user
        self.text = text
        self.caption = caption
        self.photo = photo
        self.voice = voice
        self.audio = audio
        self.video = video
        self.video_note = video_note
        self.document = document
        self.media_group_id = media_group_id
        self.bot = bot
        self.date = date

    @classmethod
    def model_validate(cls, data: dict[str, Any]) -> Message:
        """Собирает сообщение из словаря (тесты и разбор апдейта)."""
        chat_raw = data.get("chat") or {"id": 0, "type": "dialog"}
        chat = (
            chat_raw
            if isinstance(chat_raw, Chat)
            else Chat(
                id=int(chat_raw["id"]), type=str(chat_raw.get("type") or "dialog")
            )
        )
        user_raw = data.get("from_user") or data.get("from")
        user = _user(user_raw)
        photos = data.get("photo")
        photo = None
        if isinstance(photos, list):
            photo = [
                item for item in (_file(raw) for raw in photos) if item is not None
            ]
        return cls(
            message_id=data.get("message_id", ""),
            chat=chat,
            from_user=user,
            text=data.get("text"),
            caption=data.get("caption"),
            photo=photo,
            voice=_file(data.get("voice")),
            audio=_file(data.get("audio")),
            video=_file(data.get("video")),
            video_note=_file(data.get("video_note")),
            document=_file(data.get("document")),
            media_group_id=data.get("media_group_id"),
            date=data.get("date"),
        )

    async def answer(
        self,
        text: str,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._bot().send_message(
            self.chat.id, text, reply_markup=reply_markup
        )

    async def edit_text(
        self,
        text: str,
        reply_markup: object = _UNSET,
        **_kwargs: object,
    ) -> Message:
        return await self._bot().edit_message_text(
            chat_id=self.chat.id,
            message_id=self.message_id,
            text=text,
            reply_markup=reply_markup,
        )

    async def edit_reply_markup(self, reply_markup: object | None = None) -> None:
        await self._bot().edit_message_reply_markup(
            chat_id=self.chat.id,
            message_id=self.message_id,
            reply_markup=reply_markup,
        )

    async def delete(self) -> None:
        await self._bot().delete_message(
            chat_id=self.chat.id, message_id=self.message_id
        )

    async def answer_photo(
        self,
        photo: object = None,
        caption: str | None = None,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._bot().send_photo(
            self.chat.id, photo, caption=caption, reply_markup=reply_markup
        )

    async def answer_document(
        self,
        document: object = None,
        caption: str | None = None,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._bot().send_document(
            self.chat.id, document, caption=caption, reply_markup=reply_markup
        )

    async def answer_video(
        self,
        video: object = None,
        caption: str | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._bot().send_video(self.chat.id, video, caption=caption)

    async def answer_voice(self, voice: object = None, **_kwargs: object) -> Message:
        return await self._bot().send_audio(self.chat.id, voice, as_voice=True)

    async def answer_audio(self, audio: object = None, **_kwargs: object) -> Message:
        return await self._bot().send_audio(self.chat.id, audio, as_voice=False)

    def _bot(self) -> Bot:
        if self.bot is None:
            raise RuntimeError("bot is not attached")
        return self.bot


class CallbackQuery(MaxObject):
    def __init__(
        self,
        *,
        id: str,
        data: str,
        from_user: User,
        message: Message | None,
        bot: Bot | None,
    ) -> None:
        self.id = id
        self.data = data
        self.from_user = from_user
        self.message = message
        self.bot = bot

    async def answer(
        self,
        text: str | None = None,
        show_alert: bool = False,
        **_kwargs: object,
    ) -> None:
        del show_alert
        if self.bot is None:
            return
        chat_id = (
            self.message.chat.id if self.message is not None else self.from_user.id
        )
        await self.bot.answer_callback(self.id, chat_id, text=text)


class Bot:
    """Отправка в чат. Остановленный диалог больше не получает сообщения."""

    def __init__(self, client: MaxClient) -> None:
        self.client = client
        self.stopped: set[int] = set()

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        if int(chat_id) in self.stopped:
            logger.info("max_send_skipped", chat_id=chat_id, reason="dialog_stopped")
            return Message(
                message_id="", chat=Chat(id=int(chat_id)), text=text, bot=self
            )
        body = _text_body(text)
        attachment = keyboard_attachment(reply_markup)
        if attachment is not None:
            body["attachments"] = [attachment]
        raw = await self.client.send_message(int(chat_id), body)
        return message_from_api(raw, self)

    async def edit_message_text(
        self,
        text: str,
        *,
        chat_id: int,
        message_id: str | int,
        reply_markup: object = _UNSET,
    ) -> Message:
        body = _text_body(text)
        if reply_markup is not _UNSET:
            attachment = keyboard_attachment(reply_markup)
            body["attachments"] = [attachment] if attachment else []
        await self.client.edit_message(str(message_id), body)
        return Message(
            message_id=str(message_id),
            chat=Chat(id=int(chat_id)),
            text=text,
            bot=self,
        )

    async def edit_message_reply_markup(
        self,
        *,
        chat_id: int,
        message_id: str | int,
        reply_markup: object | None = None,
    ) -> None:
        attachment = keyboard_attachment(reply_markup)
        await self.client.edit_message(
            str(message_id),
            {"attachments": [attachment] if attachment else []},
        )

    async def delete_message(self, *, chat_id: int, message_id: str | int) -> None:
        del chat_id
        if not is_message_id(message_id):
            return
        await self.client.delete_message(str(message_id))

    async def send_chat_action(self, *, chat_id: int, action: str = "typing") -> None:
        name = "typing_on" if action in {"typing", "typing_on"} else action
        try:
            await self.client.send_action(int(chat_id), name)
        except (MaxBadRequest, MaxNetworkError):
            logger.debug("typing_failed", chat_id=chat_id)

    async def send_photo(
        self,
        chat_id: int,
        photo: object,
        caption: str | None = None,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._send_bytes(
            chat_id,
            kind="image",
            payload=photo,
            filename="photo.jpg",
            caption=caption,
            reply_markup=reply_markup,
        )

    async def send_document(
        self,
        chat_id: int,
        document: object = None,
        caption: str | None = None,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._send_bytes(
            chat_id,
            kind="file",
            payload=document,
            filename="file.bin",
            caption=caption,
            reply_markup=reply_markup,
        )

    async def send_video(
        self,
        chat_id: int,
        video: object,
        caption: str | None = None,
        **_kwargs: object,
    ) -> Message:
        return await self._send_bytes(
            chat_id,
            kind="video",
            payload=video,
            filename="video.mp4",
            caption=caption,
            reply_markup=None,
        )

    async def send_voice(
        self, chat_id: int, voice: object, **_kwargs: object
    ) -> Message:
        return await self.send_audio(chat_id, voice, as_voice=True)

    async def send_audio(
        self,
        chat_id: int,
        audio: object,
        *,
        as_voice: bool = False,
        **_kwargs: object,
    ) -> Message:
        # audio нельзя сочетать с клавиатурой — голос уходит отдельным сообщением.
        del as_voice
        return await self._send_bytes(
            chat_id,
            kind="audio",
            payload=audio,
            filename="audio.ogg",
            caption=None,
            reply_markup=None,
        )

    async def download(
        self,
        file: object,
        destination: io.BytesIO | None = None,
        *,
        max_bytes: int | None = None,
    ) -> io.BytesIO:
        file_id = (
            file if isinstance(file, str) else str(getattr(file, "file_id", "") or "")
        )
        known = getattr(file, "file_size", None)
        limit = max_bytes
        if limit is None and isinstance(known, int) and known > 0:
            # Чуть выше заявленного размера: запас на расхождение метаданных.
            limit = known
        data = await self.client.download_bytes(file_id, max_bytes=limit)
        buffer = destination if destination is not None else io.BytesIO()
        buffer.write(data)
        return buffer

    async def set_my_commands(self, commands: list[BotCommand]) -> None:
        payload = [
            {
                "name": item.command.lstrip("/")[:64],
                "description": item.description[:128],
            }
            for item in commands
            if item.command.strip()
        ]
        await self.client.set_commands(payload)

    async def answer_callback(
        self, callback_id: str, chat_id: int, text: str | None
    ) -> None:
        try:
            await self.client.answer_callback(callback_id, chat_id, notification=text)
        except (MaxBadRequest, MaxNetworkError) as exc:
            logger.debug("callback_answer_failed", error=str(exc))

    async def _send_bytes(
        self,
        chat_id: int,
        *,
        kind: str,
        payload: object,
        filename: str,
        caption: str | None,
        reply_markup: object | None,
    ) -> Message:
        if int(chat_id) in self.stopped:
            logger.info("max_send_skipped", chat_id=chat_id, reason="dialog_stopped")
            return Message(message_id="", chat=Chat(id=int(chat_id)), bot=self)
        data, name = _bytes_of(payload, filename)
        token = await self.client.upload(kind, data, name)
        attachment: dict[str, Any] = {"type": kind, "payload": {"token": token}}
        attachments = [attachment]
        if kind != "audio" and reply_markup is not None:
            keyboard = keyboard_attachment(reply_markup)
            if keyboard is not None:
                attachments.append(keyboard)
        body: dict[str, Any] = {"attachments": attachments}
        if caption:
            body.update(_text_body(caption))
        raw = await _send_when_ready(self.client, int(chat_id), body)
        return message_from_api(raw, self)


def _bytes_of(payload: object, fallback: str) -> tuple[bytes, str]:
    if isinstance(payload, BufferedInputFile):
        return payload.data, payload.filename or fallback
    data = getattr(payload, "data", None)
    name = getattr(payload, "filename", None) or fallback
    if isinstance(data, bytes):
        return data, str(name)
    raise MaxBadRequest("media payload has no bytes")


async def _send_when_ready(
    client: MaxClient, chat_id: int, body: dict[str, Any]
) -> dict[str, Any]:
    delays = (0.0, *_UPLOAD_BACKOFF)
    last: MaxBadRequest | None = None
    for delay in delays:
        if delay:
            await asyncio.sleep(delay)
        try:
            return await client.send_message(chat_id, body)
        except MaxBadRequest as exc:
            last = exc
            if exc.code != _NOT_READY and _NOT_READY not in exc.message:
                raise
            logger.info("attachment_not_ready", chat_id=chat_id)
    assert last is not None
    raise last


def _attachment_size(attachment: dict[str, Any], payload: dict[str, Any]) -> int | None:
    """Размер вложения: в Bot API бывает на корне или в payload."""
    for source in (
        attachment.get("size"),
        attachment.get("file_size"),
        payload.get("size"),
        payload.get("file_size"),
    ):
        if isinstance(source, int) and source >= 0:
            return source
    return None


def _mime_from_name(name: str) -> str:
    """MAX не присылает MIME у файла — его хватает по расширению."""
    lower = name.casefold()
    if lower.endswith(".pdf"):
        return "application/pdf"
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith(".gif"):
        return "image/gif"
    if lower.endswith((".mp4", ".m4v")):
        return "video/mp4"
    if lower.endswith(".webm"):
        return "video/webm"
    if lower.endswith((".mp3",)):
        return "audio/mpeg"
    if lower.endswith((".ogg", ".oga", ".opus")):
        return "audio/ogg"
    if lower.endswith(".wav"):
        return "audio/wav"
    return "application/octet-stream"


def _user(raw: object) -> User | None:
    if isinstance(raw, User):
        return raw
    if not isinstance(raw, dict):
        return None
    user_id = raw.get("user_id", raw.get("id"))
    if user_id is None:
        return None
    return User(
        id=int(user_id),
        first_name=str(raw.get("first_name") or ""),
        is_bot=bool(raw.get("is_bot") or False),
        username=raw.get("username"),
    )


def _file(raw: object) -> File | None:
    if isinstance(raw, File):
        return raw
    if not isinstance(raw, dict):
        return None
    file_id = raw.get("file_id") or raw.get("url") or raw.get("token") or ""
    size = raw.get("file_size", raw.get("size"))
    return File(
        file_id=str(file_id),
        file_unique_id=str(raw.get("file_unique_id") or ""),
        file_size=int(size) if isinstance(size, int) else None,
        file_name=raw.get("file_name") or raw.get("filename"),
        mime_type=raw.get("mime_type"),
        duration=raw.get("duration") if isinstance(raw.get("duration"), int) else None,
        width=raw.get("width") if isinstance(raw.get("width"), int) else None,
        height=raw.get("height") if isinstance(raw.get("height"), int) else None,
        length=raw.get("length") if isinstance(raw.get("length"), int) else None,
    )


def message_from_api(raw: dict[str, Any], bot: Bot) -> Message:
    """Сообщение из объекта Message Bot API."""
    sender = raw.get("sender") or {}
    recipient = raw.get("recipient") or {}
    body = raw.get("body") or {}
    chat_raw = recipient.get("chat_id")
    if chat_raw is None and isinstance(sender, dict):
        chat_raw = sender.get("user_id")
    chat_id = int(chat_raw or 0)
    user = (
        _user(sender) if isinstance(sender, dict) and not sender.get("is_bot") else None
    )
    text = body.get("text")
    text = text if isinstance(text, str) else None
    photos: list[File] = []
    voice: File | None = None
    video: File | None = None
    document: File | None = None
    for attachment in body.get("attachments") or []:
        if not isinstance(attachment, dict):
            continue
        kind = attachment.get("type")
        payload = attachment.get("payload") or {}
        if not isinstance(payload, dict):
            payload = {}
        url = str(payload.get("url") or "")
        token = str(payload.get("token") or "")
        file_id = url or token
        size = _attachment_size(attachment, payload)
        duration = (
            payload.get("duration")
            if isinstance(payload.get("duration"), int)
            else (
                attachment.get("duration")
                if isinstance(attachment.get("duration"), int)
                else None
            )
        )
        if kind == "image":
            photos.append(
                File(
                    file_id=file_id,
                    mime_type="image/jpeg",
                    file_name="photo.jpg",
                    file_size=size,
                )
            )
        elif kind == "audio":
            # В MAX голосовые приходят type=audio; отдельного voice нет.
            voice = File(
                file_id=file_id,
                mime_type="audio/ogg",
                file_name="voice.ogg",
                file_size=size,
                duration=duration,
            )
        elif kind == "video":
            video = File(
                file_id=file_id,
                mime_type="video/mp4",
                file_name="video.mp4",
                file_size=size,
                duration=duration,
            )
        elif kind == "file":
            filename = str(attachment.get("filename") or "file.bin")
            document = File(
                file_id=file_id,
                file_name=filename,
                file_size=size,
                mime_type=_mime_from_name(filename),
            )
    has_media = bool(photos or voice or video or document)
    return Message(
        message_id=str(body.get("mid") or ""),
        chat=Chat(id=chat_id, type=str(recipient.get("chat_type") or "dialog")),
        from_user=user,
        text=text,
        caption=text if has_media else None,
        photo=photos or None,
        voice=voice,
        video=video,
        document=document,
        bot=bot,
    )


def callback_from_api(update: dict[str, Any], bot: Bot) -> CallbackQuery:
    callback = update.get("callback") or {}
    user = _user(callback.get("user")) or User(id=0)
    raw_message = update.get("message")
    message = (
        message_from_api(raw_message, bot) if isinstance(raw_message, dict) else None
    )
    return CallbackQuery(
        id=str(callback.get("callback_id") or ""),
        data=str(callback.get("payload") or ""),
        from_user=user,
        message=message,
        bot=bot,
    )
