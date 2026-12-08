# Morozovgram

Неофициальный Android-клиент на базе [NimarkoGram](https://github.com/Ettacent/NimarkoGram).

## Что встроено

- Отдельное имя приложения **Morozovgram** и собственный Android package ID.
- Предустановленный плагин **Visual Gifts** — вкладка `visual` в штатном окне подарков Telegram.
- Плагин использует выбранный в Telegram подарок и создаёт его локальное визуальное сообщение в открытом личном чате.
- Обычная вкладка Telegram остаётся для штатной отправки подарков.

**Важно:** режим `visual` работает только локально в этом клиенте. Он не отправляет подарок собеседнику, не создаёт серверную транзакцию и не списывает Stars. Это визуальная запись в локальной истории чата. Для настоящей доставки нужно переключаться на обычную вкладку Telegram.

## Сборка APK

GitHub Actions собирает standalone APK из исходников NimarkoGram и встраивает Visual Gifts в приложение. Результат появляется в артефакте `morozovgram-android-apk` в запуске **Android APK build**.

Для сборки нужны Repository secrets:

- `TELEGRAM_API_ID` — API ID приложения с [my.telegram.org](https://my.telegram.org).
- `TELEGRAM_API_HASH` — API hash того же приложения.

Не публикуйте эти значения в коммитах, README или сообщениях.

## Лицензии и происхождение

NimarkoGram распространяется по GPL-2.0. Сохраняйте исходные уведомления об авторских правах и лицензиях. Morozovgram — независимый неофициальный клиент и не связан с Telegram Messenger Inc.
