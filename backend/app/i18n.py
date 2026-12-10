"""Minimal backend i18n for bot/API messages.

Interface language is user-selectable; English is the *learned* language and
independent of interface language. Frontend has its own complete string tables
(frontend/src/i18n). Backend ships full `en` + `ru`, partial `uz`; missing keys
fall back to `en`.
"""

from __future__ import annotations

DEFAULT_LANG = "en"
SUPPORTED = ("en", "ru", "uz")

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": "👋 Welcome! Let's learn English together.\n\n"
        "Learning starts with a short placement check. Open the app to begin.",
        "welcome_back": "Welcome back! Continue where you left off.",
        "open_app": "Open app",
        "open_app_fallback": "If the button doesn't work, open the app in Telegram or use this link:\n{url}",
        "help": "Commands:\n"
        "/start — start onboarding\n/app — open the app\n/progress — quick progress\n"
        "/settings — settings\n/reminders — reminder settings\n/vocab — vocabulary review\n"
        "/level — current level profile\n/speak — practice speaking with a voice note\n"
        "/help — this help\n\nSupport: {support}",
        "progress": "Streak: {streak} day(s)\nXP: {xp}\nWords learned: {learned}\nDue reviews: {due}\nLevel: {level}",
        "level": "Estimated level: {level}\nConfidence: {confidence}\nThis is a preliminary estimate, not an official certificate.",
        "no_data": "No data yet. Open the app to begin.",
        "unknown_command": "I don't know that command. Try /help.",
        "error_generic": "Something went wrong. Please try again.",
        "reminders_on": "Reminders enabled. You can adjust time, days, quiet hours and types in settings.",
        "reminders_off": "Reminders disabled.",
        "not_authorized": "Please open this inside Telegram.",
        "support": "Support: {support}",
        # notifications
        "notif_daily": "📚 Time for today's short English practice! {due} review(s) due.",
        "notif_review": "🔁 You have {due} word(s) to review. A quick session keeps them.",
        "notif_goal": "🎯 Close to your daily goal! {done}/{target} today.",
        "notif_inactivity": "👋 We miss you! A 5-minute session today keeps your streak.",
        "notif_lesson": "▶️ You started a lesson. Want to finish it?",
        "notif_new_content": "✨ New material for your level is available.",
        "notif_milestone": "🏆 Nice progress! {detail}",
        # speaking
        "speak_prompt": "🎙 {prompt}\n\nRecord a voice message and send it here (about {seconds} seconds).",
        "speak_feedback": "🗣 Speaking feedback: {score}/{scale}",
        "speak_task_completion": "Task completion",
        "speak_fluency": "Fluency",
        "speak_coherence": "Coherence",
        "speak_grammar": "Grammar",
        "speak_vocabulary": "Vocabulary",
        "speak_pronunciation_unmeasured": "Pronunciation: not measured (only text is transcribed).",
        "speak_disclaimer": "This is teaching feedback, not an official CEFR certificate.",
        "speak_failed": "🎙 Your voice message was received, but automatic feedback is unavailable right now (speech transcription is not configured or failed). Please try again later.",
        "speak_too_large": "🎙 That voice message is too large. Please send a shorter one.",
    },
    "ru": {
        "welcome": "👋 Добро пожаловать! Учим английский вместе.\n\n"
        "Начнём с короткой проверки уровня. Откройте приложение.",
        "welcome_back": "С возвращением! Продолжаем с того места.",
        "open_app": "Открыть приложение",
        "open_app_fallback": "Если кнопка не работает, откройте приложение в Telegram или по ссылке:\n{url}",
        "help": "Команды:\n"
        "/start — начать онбординг\n/app — открыть приложение\n/progress — краткий прогресс\n"
        "/settings — настройки\n/reminders — напоминания\n/vocab — повторение слов\n"
        "/level — профиль уровня\n/speak — говорить: голосовое сообщение\n"
        "/help — помощь\n\nПоддержка: {support}",
        "progress": "Серия: {streak} дн.\nXP: {xp}\nВыучено слов: {learned}\nК повторению: {due}\nУровень: {level}",
        "level": "Оценочный уровень: {level}\nУверенность: {confidence}\nЭто предварительная оценка, не официальный сертификат.",
        "no_data": "Пока нет данных. Откройте приложение, чтобы начать.",
        "unknown_command": "Не знаю такой команды. Попробуйте /help.",
        "error_generic": "Что-то пошло не так. Попробуйте ещё раз.",
        "reminders_on": "Напоминания включены. Настройте время, дни, тихие часы и типы в настройках.",
        "reminders_off": "Напоминания отключены.",
        "not_authorized": "Откройте это внутри Telegram.",
        "support": "Поддержка: {support}",
        "notif_daily": "📚 Время для короткой практики! К повторению: {due}.",
        "notif_review": "🔁 К повторению {due} слов(а). Короткая сессия закрепит их.",
        "notif_goal": "🎯 Почти у цели! {done}/{target} сегодня.",
        "notif_inactivity": "👋 Скучаем! 5 минут сегодня сохранят серию.",
        "notif_lesson": "▶️ Вы начали урок. Хотите завершить?",
        "notif_new_content": "✨ Доступен новый материал вашего уровня.",
        "notif_milestone": "🏆 Отличный прогресс! {detail}",
        # speaking
        "speak_prompt": "🎙 {prompt}\n\nЗапишите голосовое сообщение и отправьте его сюда (около {seconds} секунд).",
        "speak_feedback": "🗣 Обратная связь по говорению: {score}/{scale}",
        "speak_task_completion": "Выполнение задания",
        "speak_fluency": "Беглость",
        "speak_coherence": "Связность",
        "speak_grammar": "Грамматика",
        "speak_vocabulary": "Лексика",
        "speak_pronunciation_unmeasured": "Произношение: не измеряется (распознан только текст).",
        "speak_disclaimer": "Это обратная связь для обучения, а не официальный сертификат CEFR.",
        "speak_failed": "🎙 Голосовое сообщение получено, но автоматическая обратная связь сейчас недоступна (сервис распознавания речи не настроен или не сработал). Попробуйте позже.",
        "speak_too_large": "🎙 Это голосовое сообщение слишком большое. Отправьте покороче.",
    },
    "uz": {
        # partial; falls back to en
        "welcome": "👋 Xush kelibsiz! Ingliz tilini birga o'rganamiz.",
        "open_app": "Ilovani ochish",
        "no_data": "Hozircha ma'lumot yo'q. Boshlash uchun ilovani oching.",
        "unknown_command": "Bunday buyruqni bilmayman. /help ni sinab ko'ring.",
        "error_generic": "Nimadir noto'g'ri ketdi. Qayta urinib ko'ring.",
    },
}


def t(lang: str | None, key: str, **kwargs: object) -> str:
    lang = (lang or DEFAULT_LANG).split("-")[0].lower()
    table = STRINGS.get(lang, {})
    fallback = STRINGS[DEFAULT_LANG]
    template = table.get(key) or fallback.get(key) or key
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError):
        return template


def normalize_lang(lang: str | None, default: str = DEFAULT_LANG) -> str:
    if not lang:
        return default
    code = lang.split("-")[0].lower()
    return code if code in SUPPORTED else default
