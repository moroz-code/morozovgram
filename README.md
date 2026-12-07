# Morozovgram

Android-клиент на базе открытого проекта [NimarkoGram](https://github.com/Ettacent/NimarkoGram).

## Статус

Репозиторий настроен для автоматической сборки исходной версии NimarkoGram. Это пока **базовая сборка upstream**, а не готовый Morozovgram: брендирование и пользовательские функции ещё не внесены в Android-исходники.

## Получение APK

1. В настройках репозитория откройте **Settings → Secrets and variables → Actions**.
2. Добавьте два Repository secrets:
   - `TELEGRAM_API_ID` — API ID из [my.telegram.org](https://my.telegram.org).
   - `TELEGRAM_API_HASH` — API hash из того же приложения.
3. Откройте **Actions → Android APK build → Run workflow**.
4. После успешной сборки скачайте артефакт `nimarkogram-upstream-baseline`.

Секреты не нужно публиковать в README, коммитах или сообщениях.

## План Morozovgram

- Название, иконка и оформление Morozovgram.
- Локальная корона/значок рядом с именем.
- Карточки кастомных подарков по команде `gift <slug> <caption>`, включая мишек, кольца, сердечки и собственные подарки.
- Сохранение обычных Telegram Gifts без подмены настоящих платежей и отправок.

Кастомные карточки — визуальная функция только для клиентов Morozovgram; они не являются настоящими Telegram Gifts и не переводят Stars.

## Лицензии и происхождение

Исходная база NimarkoGram распространяется по GPL-2.0; сохраняйте исходные уведомления об авторских правах и лицензиях. Morozovgram не является официальным приложением Telegram.
