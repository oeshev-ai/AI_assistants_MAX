"""Handler, help/start, FSM, and persona gates from the capability snapshot."""

from __future__ import annotations

from typing import Any

from app.bot.constants import help_text, welcome_text
from app.bot.states import MemoryFileSG, RememberSG
from app.infra.settings import get_settings
from app.max.dispatcher import BaseMiddleware
from app.max.fsm import FSMContext
from app.max.types import CallbackQuery, Message
from app.storage.assistant_presets import get_preset
from app.storage.assistant_storage import AssistantProfile

_MEMORY_STATES = frozenset(
    {
        RememberSG.text.state,
        MemoryFileSG.upload.state,
        MemoryFileSG.facts_number.state,
    }
)
_NOTICE_SEEN: set[tuple[int, str, str]] = set()
_UNAVAILABLE_CALLBACK = "Это действие сейчас недоступно."
_ORPHAN_FSM = "Этот шаг больше недоступен. Состояние сброшено."
_ATTACHMENT_OFF = {
    "stt": "Расшифровка аудио сейчас выключена.",
    "vision_in": "Разбор изображений сейчас выключен.",
}


def caps() -> Any:
    return get_settings().capabilities


def capability_on(name: str) -> bool:
    try:
        return bool(caps().enabled(name))
    except Exception:
        return False


def welcome_for_capabilities() -> str:
    """All-on text stays the current greeting. Off slices drop the matching clause."""
    snapshot = caps()
    search_on = snapshot.enabled("web_search")
    media_on = all(
        snapshot.enabled(name) for name in ("image_gen", "video", "stt", "tts")
    )
    data_on = snapshot.enabled("weather") and snapshot.enabled("currency")
    if media_on and data_on:
        return welcome_text(search_enabled=search_on)
    parts = ["Привет! Я AI-персона: отвечаю на вопросы"]
    if snapshot.enabled("image_gen"):
        parts.append("рисую")
    if snapshot.enabled("video"):
        parts.append("делаю короткие видео")
    if snapshot.enabled("stt"):
        parts.append("расшифровываю аудио")
    if snapshot.enabled("tts"):
        parts.append("озвучиваю")
    closing: list[str] = []
    if snapshot.enabled("weather"):
        closing.append("показываю погоду")
    if snapshot.enabled("currency"):
        closing.append("курсы валют")
    if search_on:
        closing.append("ищу в интернете")
    body = ", ".join(parts)
    if closing:
        body = f"{body}, {', '.join(closing)}"
    return (
        f"{body}.\n\n"
        "Просто напишите или пришлите файл — я сам пойму, что нужно.\n"
        "Главное меню — /menu: персоны, темы и настройки.\n\n"
        "Подробности — /help."
    )


def help_for_capabilities() -> str:
    """All-on text stays the current help. Off slices drop the matching lines."""
    snapshot = caps()
    memory_on = snapshot.enabled("memory_store")
    search_on = snapshot.enabled("web_search")
    file_facts_on = snapshot.enabled("memory_file_facts")
    media_on = all(
        snapshot.enabled(name)
        for name in ("image_gen", "image_edit", "video", "stt", "tts", "vision_in")
    )
    data_on = snapshot.enabled("weather") and snapshot.enabled("currency")
    upload_on = snapshot.enabled("large_upload")
    albums_on = snapshot.enabled("albums")
    personal_on = snapshot.enabled("memory_personal")
    rag_on = snapshot.enabled("memory_rag")
    offer_on = snapshot.enabled("save_offer")
    extract_on = snapshot.enabled("memory_auto_extract")
    memory_slices_on = (not memory_on) or (
        personal_on and rag_on and offer_on and extract_on
    )
    if media_on and data_on and upload_on and albums_on and memory_slices_on:
        return help_text(memory_on, search_on, file_facts_on)
    abilities = [
        "📖 Что я умею",
        "",
        "🗣 Диалог — текст"
        + (" и голосовые" if snapshot.enabled("stt") else "")
        + ". Отвечаю потоком, помню контекст темы. "
        "Если ответ оборвался по длине — напишите „продолжи“.",
        "Длина истории задаётся в настройках персоны; "
        "понижение обрезает старые сообщения.",
    ]
    if snapshot.enabled("image_gen") and snapshot.enabled("image_edit"):
        abilities.append(
            "🎨 Картинки — «нарисуй закат над морем» или фото с подписью «убери фон»."
        )
    elif snapshot.enabled("image_gen"):
        abilities.append("🎨 Картинки — «нарисуй закат над морем».")
    elif snapshot.enabled("image_edit"):
        abilities.append("🎨 Картинки — фото с подписью «убери фон».")
    if snapshot.enabled("video"):
        abilities.append("🎬 Видео — короткий ролик по описанию.")
    if snapshot.enabled("stt") and snapshot.enabled("tts"):
        abilities.append(
            "🎧 Аудио — пришлите запись, верну расшифровку .txt; ответ могу озвучить."
        )
    elif snapshot.enabled("stt"):
        abilities.append("🎧 Аудио — пришлите запись, верну расшифровку .txt.")
    elif snapshot.enabled("tts"):
        abilities.append("🎧 Аудио — ответ могу озвучить.")
    data_bits: list[str] = []
    if snapshot.enabled("weather"):
        data_bits.append("погода, прогноз, качество воздуха, сравнение городов")
    if snapshot.enabled("currency"):
        data_bits.append("курсы валют")
    if data_bits:
        abilities.append("🌦 Данные — " + ", ".join(data_bits) + ".")
    if snapshot.enabled("vision_in") or snapshot.enabled("text_chat"):
        abilities.append(
            "📄 Документы — разбираю PDF, DOCX, текст, код, фото и сканы, отвечаю по ним."
        )
    if search_on:
        abilities.append("🔎 Поиск — ищу в интернете свежие сведения.")
    sections = ["\n".join(abilities)]
    if memory_on:
        memory_lines = [
            "🧠 Память",
            "Память общая для всех персон.",
            "Управление: Настройки → Память.",
        ]
        if extract_on:
            memory_lines.insert(1, "Запоминаю важное о вас из диалога автоматически.")
        if personal_on:
            memory_lines.append(
                "• Факты — список, кнопка «Запомни» для явной фразы, "
                "удаление по одному, «Забудь всё»."
            )
        if rag_on:
            files_line = (
                "• Файлы — сохраняются по кнопке под ответом или «Добавить файл»: "
                "PDF, DOCX, текст, расшифровки, фото и сканы."
                if offer_on
                else "• Файлы — «Добавить файл»: "
                "PDF, DOCX, текст, расшифровки, фото и сканы."
            )
            if file_facts_on:
                files_line += (
                    " Кнопка «Выделить факты» извлекает факты из готового файла."
                )
            memory_lines.append(files_line)
            memory_lines.append("По сохранённым файлам ищу сам, когда вопрос про них.")
        memory_lines.append("• Сводка — счётчики, объём, статус очистки.")
        sections.append("\n".join(memory_lines))
    sections.append("Команды учить не надо: я сам выбираю нужное действие.")
    navigation = [
        "🧭 Навигация",
        "Главное меню — /menu, в чате само не остаётся.",
        "🎭 «Персоны» — характер, модель и голос. Каталог готовых — в «Настройках».",
        "💬 «Темы» — отдельные диалоги со своей историей.",
        "⚙️ «Настройки» — параметры персоны.",
    ]
    if memory_on:
        navigation.append("🧠 «Память» — факты, файлы и сводка (внутри «Настроек»).")
    navigation.append(
        "/start — приветствие, /cancel — отменить ввод или ожидающее фото."
    )
    sections.append("\n".join(navigation))
    if snapshot.enabled("tts"):
        sections.append(
            "🎚 Озвучка ответа (задаётся в персоне): off — выключена, "
            "auto — только если вы прислали голос, always — всегда."
        )
    limits = [
        "📏 Лимиты",
        "• Сообщение — до 4000 символов, промпт картинки — до 3000.",
    ]
    if snapshot.enabled("stt"):
        limits.append("• Голосовое — до 10 минут и 20 МБ.")
    if albums_on:
        limits.append("• Альбом — до 5 фото и 20 МБ суммарно.")
    if upload_on:
        limits.append(
            "• Файл больше лимита обработки — пришлю одноразовую ссылку "
            "на загрузку в облако (до 512 МБ), затем сам расшифрую."
        )
    if snapshot.enabled("image_gen"):
        limits.append(
            "• Картинки: до 15 за раз, запас восстанавливается ~1 каждые 2 мин; "
            "одновременно до 3 на пользователя."
        )
    limits.append("• Текст — 10/мин, аудио/видео — 10/час на пользователя.")
    if memory_on:
        settings = get_settings()
        limits.append(
            "• Память: до "
            f"{settings.memory_files_limit} файлов "
            f"(≤{settings.memory_file_max_mb} МБ каждый), "
            f"до {settings.memory_facts_limit} активных фактов."
        )
    sections.append("\n".join(limits))
    samples: list[str] = []
    if snapshot.enabled("weather"):
        samples.append("«Какая погода в Москве на выходные?»")
    if snapshot.enabled("currency"):
        samples.append("«Переведи 200 евро в рубли»")
    if search_on:
        samples.append("«Найди свежие новости о …»")
    if snapshot.enabled("memory_personal"):
        samples.append("«Запомни, что мой проект на Postgres»")
    if samples:
        if len(samples) == 1:
            sections.append(f"Попробуйте: {samples[0]}.")
        elif len(samples) == 2:
            sections.append(f"Попробуйте: {samples[0]} или {samples[1]}.")
        else:
            sections.append(
                f"Попробуйте: {samples[0]} или {samples[1]}, "
                + ", ".join(samples[2:])
                + "."
            )
    return "\n\n".join(sections)


def persona_required_capabilities(profile: AssistantProfile) -> tuple[str, ...]:
    """Capabilities a saved persona needs. Catalog presets use ``requires``."""
    preset = get_preset(profile.id)
    if preset is not None:
        return tuple(preset.requires)
    needed: list[str] = []
    if getattr(profile, "image_model", None):
        needed.append("image_gen")
    if getattr(profile, "vision_model", None):
        needed.append("vision_in")
    if getattr(profile, "voice_mode", "off") != "off":
        needed.append("tts")
    if (
        getattr(profile, "video_aspect_ratio", None)
        or getattr(profile, "video_duration", None)
        or getattr(profile, "video_resolution", None)
    ):
        needed.append("video")
    return tuple(needed)


def hidden_catalog_preset(profile: AssistantProfile) -> bool:
    preset = get_preset(profile.id)
    if preset is None:
        return False
    known = set(caps().names)
    return any(name in known and not capability_on(name) for name in preset.requires)


def missing_persona_capabilities(profile: AssistantProfile) -> tuple[str, ...]:
    return tuple(
        name
        for name in persona_required_capabilities(profile)
        if not capability_on(name)
    )


async def maybe_notify_persona_capability(
    message: Message,
    chat_id: int,
    profile: AssistantProfile,
) -> None:
    """One notice per chat, persona, and profile. Does not print persona text."""
    if hidden_catalog_preset(profile):
        return
    missing = missing_persona_capabilities(profile)
    if not missing:
        return
    key = (chat_id, profile.id, caps().profile)
    if key in _NOTICE_SEEN:
        return
    _NOTICE_SEEN.add(key)
    await message.answer(
        "Сохранённая персона опирается на возможности, которые сейчас выключены. "
        "Текст персоны не менялся."
    )


def reset_persona_notices() -> None:
    _NOTICE_SEEN.clear()


async def reply_unknown_callback(query: CallbackQuery) -> None:
    await query.answer(_UNAVAILABLE_CALLBACK)


async def reply_disabled_attachment(message: Message, capability: str) -> None:
    await message.answer(_ATTACHMENT_OFF[capability])


async def reply_stt_disabled(message: Message) -> None:
    await reply_disabled_attachment(message, "stt")


async def reply_vision_disabled(message: Message) -> None:
    await reply_disabled_attachment(message, "vision_in")


class _OrphanCapabilityState(BaseMiddleware):
    """Drop FSM that belongs to a capability that is now off."""

    async def __call__(self, handler, event, data):  # type: ignore[no-untyped-def]
        state = data.get("state")
        if isinstance(state, FSMContext):
            current = await state.get_state()
            personal_orphan = current == RememberSG.text.state and not capability_on(
                "memory_personal"
            )
            store_orphan = current in _MEMORY_STATES and not capability_on(
                "memory_store"
            )
            if personal_orphan or store_orphan:
                await state.clear()
                if isinstance(event, Message):
                    await event.answer(_ORPHAN_FSM)
                    return None
                if isinstance(event, CallbackQuery):
                    await event.answer(_ORPHAN_FSM)
                    return None
        return await handler(event, data)
