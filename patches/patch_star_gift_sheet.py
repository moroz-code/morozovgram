from pathlib import Path

path = Path("TMessagesProj/src/main/java/org/telegram/ui/Stars/StarGiftSheet.java")
source = path.read_text()

imports_anchor = "import org.telegram.messenger.MessageObject;\n"
if source.count(imports_anchor) != 1:
    raise SystemExit("StarGiftSheet MessageObject import anchor changed")
source = source.replace(imports_anchor,
    imports_anchor + "import org.telegram.messenger.MorozGiftCodec;\nimport org.telegram.messenger.MorozGiftRelayClient;\n", 1)

menu_anchor = """        final ItemOptions options = ItemOptions.makeOptions(container, resourcesProvider, btn)
            .addIf(getUniqueGift() != null"""
if source.count(menu_anchor) != 1:
    raise SystemExit("StarGiftSheet menu anchor changed")
source = source.replace(menu_anchor, """        final ItemOptions options = ItemOptions.makeOptions(container, resourcesProvider, btn)
            .addIf(messageObject != null && messageObject.messageOwner.action instanceof TLRPC.TL_messageActionStarGiftUnique && dialogId > 0,
                    R.drawable.msg_share, "Отправить визуально", this::sendVisualUniqueGift)
            .addIf(getUniqueGift() != null""", 1)

method_anchor = """    private void onMenuPressed(View btn) {
"""
if source.count(method_anchor) != 1:
    raise SystemExit("StarGiftSheet visual send method anchor changed")
method = r'''    private boolean visualUniqueSending;

    private void sendVisualUniqueGift() {
        if (visualUniqueSending || dialogId <= 0 || messageObject == null
                || !(messageObject.messageOwner.action instanceof TLRPC.TL_messageActionStarGiftUnique)) {
            return;
        }
        final MorozGiftRelayClient relay;
        try {
            relay = new MorozGiftRelayClient(getContext(), null);
        } catch (Throwable t) {
            android.widget.Toast.makeText(getContext(),
                    "Сначала настрой визуальные подарки через кнопку в окне обычного подарка",
                    android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        if (!relay.isRegistered()) {
            android.widget.Toast.makeText(getContext(),
                    "Сначала настрой визуальные подарки через кнопку в окне обычного подарка",
                    android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        visualUniqueSending = true;
        relay.refreshPairedPeer((peer, peerError) -> {
            if (peerError != null || TextUtils.isEmpty(peer)) {
                visualUniqueSending = false;
                android.widget.Toast.makeText(getContext(),
                        "Нет связанного устройства. Проверь настройку визуальных подарков.",
                        android.widget.Toast.LENGTH_LONG).show();
                return;
            }
            try {
                TLRPC.MessageAction visualAction = MorozGiftCodec.decodeAction(
                        MorozGiftCodec.encodeAction(messageObject.messageOwner.action));
                relay.send(currentAccount, dialogId, visualAction, (id, sendError) -> {
                    visualUniqueSending = false;
                    if (sendError != null) {
                        android.widget.Toast.makeText(getContext(),
                                "Не удалось доставить подарок: " + sendError.getMessage(),
                                android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    try {
                        MorozGiftRelayClient.addLocalSentGiftMessage(currentAccount, dialogId, visualAction, 0);
                    } catch (Throwable localError) {
                        android.widget.Toast.makeText(getContext(),
                                "Подарок доставлен, но не добавлен локально: " + localError.getMessage(),
                                android.widget.Toast.LENGTH_LONG).show();
                    }
                    android.widget.Toast.makeText(getContext(),
                            "Уникальный подарок отправлен визуально", android.widget.Toast.LENGTH_SHORT).show();
                    dismiss();
                });
            } catch (Throwable t) {
                visualUniqueSending = false;
                android.widget.Toast.makeText(getContext(),
                        "Ошибка подготовки подарка: " + t.getMessage(),
                        android.widget.Toast.LENGTH_LONG).show();
            }
        });
    }

'''
source = source.replace(method_anchor, method + method_anchor, 1)
path.write_text(source)
print("Added visual relay action for unique StarGift service messages")
