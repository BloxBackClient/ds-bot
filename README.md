# BloxMOD + BloxSUP + BloxLOG (Python / discord.py)

## Быстрый старт локально
1. Установите зависимости:
   `pip install -r requirements.txt`
2. Откройте `config.py` и вставьте токены трёх ботов в `TOKENS`, а также укажите IP/порт сервера `BloxBack` в `BLOXBACK_SERVERS`.
3. В Discord Developer Portal для каждого бота включите **Server Members Intent** (нужен для `BloxMOD` и `BloxSUP`), а для `BloxLOG` выдайте боту права на просмотр журнала аудита (`View Audit Log`) и отправку сообщений в каналы статуса и логов.
4. Запустите всех трёх ботов одним скриптом:
   `python main.py`

## Важно про хостинг: Cloudflare vs Alwaysdata
- **Cloudflare Workers / Pages** для постоянного запуска трёх Discord-ботов через WebSocket (`discord.py`) **не подходит**: Workers — это serverless-функции с ограниченным временем выполнения запросов и без поддержки долгоживущих фоновых процессов/WebSocket-сессий для трёх ботов 24/7.
- **Alwaysdata** подходит намного лучше для Python-скрипта с `discord.py`, так как там можно запускать постоянные процессы/воркеры (на бесплатном тарифе есть лимиты по ресурсам и времени жизни процессов, поэтому скрипт нужно перезапускать по крону/watchdog, если процесс остановится).
