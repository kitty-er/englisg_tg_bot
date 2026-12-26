Проект состоит из нескольких основных частей:

- Telegram Bot — принимает сообщения и команды пользователя.
- Handlers — обрабатывают действия пользователя и связывают интерфейс с сервисами.
- TaskService — выбирает упражнения и проверяет ответы Listening/Reading по ключам.
- Evaluator — формирует промпты для языковой модели.
- GroqService — отправляет запросы во внешний API Groq и получает ответы.
- Dataset Loader — загружает JSON-задания и преобразует их в объекты Python.
- Progress Store — сохраняет историю попыток основного бота.
- Mini App — веб-интерфейс внутри Telegram.
- Mini App Backend — отдельный Python HTTP-сервер, обрабатывающий запросы Mini App.
- SQLite — база данных для хранения результатов Mini App.

2. ЗАПУСК ОСНОВНОГО TELEGRAM-БОТА

Порядок запуска:

1. Запускается функция run() в src/english_exam_bot/bot/main.py.
2. load_settings() загружает конфигурацию из переменных окружения.
3. load_exercises() читает JSON-файлы датасета.
4. Загруженные упражнения передаются в TaskService.
5. Создаётся GroqService с API-ключом, моделью и адресом API.
6. Создаётся Evaluator, которому передаётся GroqService.
7. Создаются остальные компоненты, регистрируются обработчики.
8. dispatcher.start_polling(bot) начинает получать обновления Telegram.

3. ПОТОК A: WRITING — ОТ ЭССЕ ДО ОТВЕТА LLM

СХЕМА:

Пользователь
    |
    | отправляет эссе в Telegram
    v
Telegram Bot / aiogram
    |
    v
handlers.py
writing_answer()
    |
    | получает текст и текущее состояние FSM
    | получает упражнение через tasks.get()
    | сохраняет попытку через progress.add()
    v
Evaluator
evaluate_writing(exercise, essay)
    |
    | проверяет, что упражнение относится к Writing
    | определяет Task 1 или Task 2
    | получает критерии и данные упражнения
    | формирует подробный prompt
    v
GroqService
complete(prompt)
    |
    | отправляет асинхронный запрос
    v
Groq API
    |
    | модель анализирует эссе
    | формирует обратную связь
    v
GroqService
    |
    | получает и возвращает текст ответа
    v
Evaluator
    |
    | возвращает результат обработчику
    v
writing_answer()
    |
    | разбивает длинный текст на части при необходимости
    | отправляет ответ через message.answer()
    v
Пользователь получает разбор Writing

5. ПОТОК B: LISTENING И READING — ПРОГРАММНАЯ ПРОВЕРКА И ОБЪЯСНЕНИЕ

В этом сценарии правильность ответов сначала определяет не нейросеть, а TaskService.

СХЕМА:

Пользователь
    |
    | отправляет ответы
    v
Telegram Bot / aiogram
    |
    v
handlers.py
objective_answer()
    |
    | получает упражнение и ответы
    v
TaskService
grade()
    |
    v
grade_details()
    |
    | нормализует ответы
    | сравнивает с answers и accepted_answers
    | определяет correct / incorrect
    v
Результат программной проверки
    |
    | сохраняется в истории
    | отправляется пользователю
    v
Evaluator
explain_objective_result()
    |
    | получает ответы пользователя и готовые details
    | формирует prompt с просьбой объяснить ошибки
    v
GroqService
complete(prompt)
    |
    v
Groq API
    |
    | генерирует объяснение
    v
Telegram Bot
    |
    | отправляет объяснение пользователю
    v
Пользователь получает результат и пояснения
