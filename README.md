# Morozovgram

Неофициальный Android-клиент на базе [NimarkoGram](https://github.com/Ettacent/NimarkoGram).

## Что встроено

- Отдельное имя приложения **Morozovgram** и собственный Android package ID.
- Команды **Morozovgram Gifts** для личных чатов.
- Сообщение-команда отправляется обычным способом на сервер Telegram, поэтому оно синхронизируется у отправителя и получателя.
- Morozovgram распознаёт команду и показывает вместо текста анимированную карточку подарка с кнопкой-плашкой «Посмотреть».
- Старый плагин локальной отправки `Visual Gifts` отключается при запуске новой сборки.

## Команды подарков

В личном чате введи команду как обычное сообщение и отправь её:

```text
gift plushpepe-1
gift bear
gift ring
gift heart
gift rose
gift crown
gift diamond
gift bouquet
gift rocket
gift cup
gift champagne
```

Можно добавить подпись после названия, например: `gift bear Спасибо!`.\n\nДля стандартных подарков bear, heart, rose, ring, diamond и других поддерживаемых названий загружается оригинальная Lottie-анимация подарка. Для коллекционного slug, например `plushpepe-1`, загружается анимированная карточка NFT. Анимации кешируются на устройстве.

**Важно:** получатель увидит карточку, только если у него установлен Morozovgram со встроенным обработчиком этих команд. В официальном Telegram и других клиентах сообщение будет отображаться как обычный текст команды. Это синхронизируемая визуальная функция Morozovgram, а не настоящий Telegram Star Gift или NFT: звёзды не списываются, транзакция Telegram не создаётся.

## Сборка APK

GitHub Actions собирает standalone APK из исходников NimarkoGram и встраивает Visual Gifts в приложение. Результат появляется в артефакте `morozovgram-android-apk` в запуске **Android APK build**.

Для сборки нужны Repository secrets:

- `TELEGRAM_API_ID` — API ID приложения с [my.telegram.org](https://my.telegram.org).
- `TELEGRAM_API_HASH` — API hash того же приложения.

Не публикуйте эти значения в коммитах, README или сообщениях.

## Лицензии и происхождение

NimarkoGram распространяется по GPL-2.0. Сохраняйте исходные уведомления об авторских правах и лицензиях. Morozovgram — независимый неофициальный клиент и не связан с Telegram Messenger Inc.
