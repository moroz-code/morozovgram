from pathlib import Path

path = Path("TMessagesProj/src/main/java/org/telegram/ui/Gifts/SendGiftSheet.java")
source = path.read_text()

imports_anchor = "import org.telegram.messenger.MessageObject;\n"
imports_replacement = imports_anchor + "import org.telegram.messenger.MorozGiftCodec;\nimport org.telegram.messenger.MorozGiftRelayClient;\n"
if source.count(imports_anchor) != 1:
    raise SystemExit("SendGiftSheet import anchor changed")
source = source.replace(imports_anchor, imports_replacement, 1)

anchor = """        button.setOnClickListener(v -> {
"""
if source.count(anchor) != 1:
    raise SystemExit("SendGiftSheet button listener anchor changed")

end_anchor = """        });

        layoutManager.setReverseLayout(reverseLayout = true);"""
if source.count(end_anchor) != 1:
    raise SystemExit("SendGiftSheet button listener end anchor changed")

replacement = """        });

        // Morozovgram: a separate visual-only route. The standard Stars purchase button above
        // is deliberately left unchanged and continues to call Telegram's normal purchase API.
        if (starGift != null && dialogId > 0) {
            TextView visualGiftButton = new TextView(context);
            visualGiftButton.setText("Отправить визуально");
            visualGiftButton.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 14);
            visualGiftButton.setTypeface(AndroidUtilities.bold());
            visualGiftButton.setGravity(Gravity.CENTER);
            visualGiftButton.setTextColor(Theme.getColor(Theme.key_windowBackgroundWhiteBlackText, resourcesProvider));
            visualGiftButton.setBackground(Theme.createRoundRectDrawable(dp(12),
                    Theme.getColor(Theme.key_windowBackgroundGray, resourcesProvider)));
            visualGiftButton.setPadding(dp(12), 0, dp(12), 0);
            buttonContainer.addView(visualGiftButton,
                    LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, 44, Gravity.FILL, 10, 0, 10, 10));
            visualGiftButton.setOnClickListener(v -> sendVisualGift());
        }

        layoutManager.setReverseLayout(reverseLayout = true);"""

source = source.replace(end_anchor, replacement, 1)

padding_anchor = "        recyclerListView.setPadding(backgroundPaddingLeft, 0, backgroundPaddingLeft, dp(48 + 10 + 10 + (starGift != null && starGift.limited && limitContainerWrapper == null ? 30 + 10 : 0)));"
padding_replacement = "        recyclerListView.setPadding(backgroundPaddingLeft, 0, backgroundPaddingLeft, dp(48 + 10 + 10 + (starGift != null && starGift.limited && limitContainerWrapper == null ? 30 + 10 : 0) + (starGift != null && dialogId > 0 ? 44 + 10 : 0)));"
if source.count(padding_anchor) != 1:
    raise SystemExit("SendGiftSheet list padding anchor changed")
source = source.replace(padding_anchor, padding_replacement, 1)

sending_field_anchor = "    private int shakeDp = -2;\n"
if source.count(sending_field_anchor) != 1:
    raise SystemExit("SendGiftSheet visual-send state field anchor changed")
source = source.replace(sending_field_anchor,
                        sending_field_anchor + "    private boolean visualGiftSending;\n", 1)

method_anchor = """    private void buyStarGift() {
"""
if source.count(method_anchor) != 1:
    raise SystemExit("buyStarGift insertion anchor changed")

methods = r'''    private void sendVisualGift() {
        if (starGift == null || dialogId <= 0 || visualGiftSending) return;
        visualGiftSending = true;
        final MorozGiftRelayClient relay;
        try {
            relay = new MorozGiftRelayClient(getContext(), null);
        } catch (Throwable t) {
            visualGiftSending = false;
            configureVisualGiftRelay();
            return;
        }
        if (!relay.isRegistered()) {
            visualGiftSending = false;
            configureVisualGiftRelay();
            return;
        }
        relay.refreshPairedPeer((peer, peerError) -> {
            if (peerError != null) {
                visualGiftSending = false;
                android.widget.Toast.makeText(getContext(),
                        "Связь с сервером подарков недоступна: " + peerError.getMessage(),
                        android.widget.Toast.LENGTH_LONG).show();
                return;
            }
            if (TextUtils.isEmpty(peer)) {
                visualGiftSending = false;
                configureVisualGiftRelay();
                return;
            }
            try {
                // Clone the preview action so the relay cannot mutate the paid-send preview.
                TLRPC.MessageAction visualAction = MorozGiftCodec.decodeAction(
                        MorozGiftCodec.encodeAction(action));
                relay.send(currentAccount, dialogId, visualAction, (id, sendError) -> {
                    if (sendError != null) {
                        visualGiftSending = false;
                        android.widget.Toast.makeText(getContext(),
                                "Не удалось доставить визуальный подарок: " + sendError.getMessage(),
                                android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    try {
                        MorozGiftRelayClient.addLocalSentGiftMessage(currentAccount, dialogId, visualAction, 0);
                    } catch (Throwable localError) {
                        android.widget.Toast.makeText(getContext(),
                                "Подарок доставлен, но локально не добавлен: " + localError.getMessage(),
                                android.widget.Toast.LENGTH_LONG).show();
                    }
                    android.widget.Toast.makeText(getContext(),
                            "Визуальный подарок отправлен", android.widget.Toast.LENGTH_SHORT).show();
                    if (closeParentSheet != null) closeParentSheet.run();
                    dismiss();
                });
            } catch (Throwable t) {
                visualGiftSending = false;
                android.widget.Toast.makeText(getContext(),
                        "Ошибка подготовки подарка: " + t.getMessage(),
                        android.widget.Toast.LENGTH_LONG).show();
            }
        });
    }

    private void configureVisualGiftRelay() {
        LinearLayout fields = new LinearLayout(getContext());
        fields.setOrientation(LinearLayout.VERTICAL);
        fields.setPadding(dp(20), dp(8), dp(20), dp(4));

        android.widget.EditText endpointInput = new android.widget.EditText(getContext());
        endpointInput.setSingleLine(true);
        endpointInput.setText(MorozGiftRelayClient.getEndpoint(getContext()));
        endpointInput.setHint("https://адрес-туннеля");
        endpointInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        fields.addView(endpointInput, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, 48));

        android.widget.EditText codeInput = new android.widget.EditText(getContext());
        codeInput.setSingleLine(true);
        codeInput.setHint("Код второго устройства (6 цифр)");
        codeInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        fields.addView(codeInput, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, 48));

        new android.app.AlertDialog.Builder(getContext())
                .setTitle("Визуальные подарки")
                .setMessage("Укажи HTTPS-адрес relay на обоих устройствах. На первом устройстве оставь код пустым, затем введи показанный код на втором.")
                .setView(fields)
                .setNegativeButton("Отмена", null)
                .setPositiveButton("Продолжить", (dialog, which) -> {
                    String endpoint = endpointInput.getText().toString().trim();
                    String pairingCode = codeInput.getText().toString().trim();
                    if (!endpoint.startsWith("https://")) {
                        android.widget.Toast.makeText(getContext(),
                                "Нужен HTTPS-адрес relay", android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    MorozGiftRelayClient.saveEndpoint(getContext(), endpoint);
                    final MorozGiftRelayClient relay;
                    try {
                        relay = new MorozGiftRelayClient(getContext(), endpoint);
                    } catch (Throwable t) {
                        android.widget.Toast.makeText(getContext(), t.getMessage(),
                                android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    if (relay.isRegistered()) {
                        if (!pairingCode.isEmpty()) {
                            pairVisualGiftDevice(relay, pairingCode);
                        } else {
                            relay.refreshPairedPeer((peer, error) -> {
                                if (error != null) {
                                    android.widget.Toast.makeText(getContext(), error.getMessage(),
                                            android.widget.Toast.LENGTH_LONG).show();
                                } else if (TextUtils.isEmpty(peer)) {
                                    android.widget.Toast.makeText(getContext(),
                                            "Устройство ещё не связано. Открой настройку на втором устройстве и введи код.",
                                            android.widget.Toast.LENGTH_LONG).show();
                                } else {
                                    android.widget.Toast.makeText(getContext(),
                                            "Устройства связаны", android.widget.Toast.LENGTH_SHORT).show();
                                }
                            });
                        }
                    } else {
                        relay.register((ownCode, error) -> {
                            if (error != null) {
                                android.widget.Toast.makeText(getContext(), error.getMessage(),
                                        android.widget.Toast.LENGTH_LONG).show();
                            } else if (!TextUtils.isEmpty(pairingCode)) {
                                pairVisualGiftDevice(relay, pairingCode);
                            } else {
                                new android.app.AlertDialog.Builder(getContext())
                                        .setTitle("Код этого устройства")
                                        .setMessage("На втором устройстве введи этот одноразовый код в настройках визуальных подарков:\n\n" + ownCode)
                                        .setPositiveButton("Готово", null)
                                        .show();
                            }
                        });
                    }
                })
                .show();
    }

    private void pairVisualGiftDevice(MorozGiftRelayClient relay, String pairingCode) {
        relay.pair(pairingCode, (paired, error) -> {
            if (error != null) {
                android.widget.Toast.makeText(getContext(),
                        "Не удалось связать устройства: " + error.getMessage(),
                        android.widget.Toast.LENGTH_LONG).show();
            } else {
                android.widget.Toast.makeText(getContext(),
                        "Устройства успешно связаны", android.widget.Toast.LENGTH_LONG).show();
            }
        });
    }

'''
source = source.replace(method_anchor, methods + method_anchor, 1)
path.write_text(source)
print("Patched SendGiftSheet: visual-only send button and paired-device setup")
