package org.telegram.messenger;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.tgnet.TLRPC;
import org.telegram.tgnet.ConnectionsManager;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Paired-device transport for Morozovgram's native Telegram gift actions.
 * All network work is off the UI thread. The relay transports opaque TL payloads;
 * it does not call Telegram's paid gift purchase methods.
 */
public final class MorozGiftRelayClient {
    public interface Callback<T> {
        void onResult(T value, Throwable error);
    }

    private static final String PREFS = "moroz_gift_relay";
    private static final String KEY_DEVICE = "device_id";
    private static final String KEY_TOKEN = "token";
    private static final String KEY_PEER = "peer_device_id";
    private static final String KEY_ENDPOINT = "endpoint";
    private static final String KEY_LAST_INBOX_ID = "last_inbox_id";
    private static final Handler POLL_HANDLER = new Handler(Looper.getMainLooper());
    private static boolean pollingStarted;
    private static final int CONNECT_TIMEOUT = 10000;
    private static final int READ_TIMEOUT = 15000;
    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor();

    private final SharedPreferences preferences;
    private final String baseUrl;

    public static void saveEndpoint(Context context, String endpoint) {
        context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putString(KEY_ENDPOINT, endpoint == null ? "" : endpoint.trim()).apply();
    }

    public static String getEndpoint(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_ENDPOINT, "");
    }

    public MorozGiftRelayClient(Context context, String relayBaseUrl) {
        preferences = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String normalized = relayBaseUrl == null || relayBaseUrl.trim().isEmpty()
                ? getEndpoint(context) : relayBaseUrl.trim();
        while (normalized.endsWith("/")) normalized = normalized.substring(0, normalized.length() - 1);
        if (!normalized.startsWith("https://")) {
            throw new IllegalArgumentException("Relay URL must use HTTPS");
        }
        baseUrl = normalized;
    }

    public boolean isRegistered() {
        return !preferences.getString(KEY_TOKEN, "").isEmpty();
    }

    public boolean isPaired() {
        return !preferences.getString(KEY_PEER, "").isEmpty();
    }

    public String getDeviceId() {
        return preferences.getString(KEY_DEVICE, "");
    }

    public void register(Callback<String> callback) {
        execute(() -> {
            JSONObject result = request("POST", "/v1/register", new JSONObject(), null);
            String device = result.getString("device_id");
            String token = result.getString("token");
            String code = result.getString("pair_code");
            preferences.edit().putString(KEY_DEVICE, device).putString(KEY_TOKEN, token)
                    .remove(KEY_PEER).apply();
            return code;
        }, callback);
    }

    public void pair(String pairingCode, Callback<Boolean> callback) {
        execute(() -> {
            JSONObject body = new JSONObject();
            body.put("code", pairingCode == null ? "" : pairingCode.trim());
            JSONObject result = request("POST", "/v1/pair", body, auth());
            String peer = result.getString("paired_device_id");
            preferences.edit().putString(KEY_PEER, peer).apply();
            return true;
        }, callback);
    }

    public void refreshPairedPeer(Callback<String> callback) {
        execute(() -> {
            JSONArray peers = request("GET", "/v1/peers", null, auth()).getJSONArray("peers");
            if (peers.length() == 0) {
                preferences.edit().remove(KEY_PEER).apply();
                return "";
            }
            String peer = peers.getString(0);
            preferences.edit().putString(KEY_PEER, peer).apply();
            return peer;
        }, callback);
    }

    public void send(int account, long recipientUserId, TLRPC.MessageAction giftAction, Callback<Long> callback) {
        execute(() -> {
            String peer = preferences.getString(KEY_PEER, "");
            if (peer.isEmpty()) throw new IllegalStateException("No paired device");
            JSONObject payload = new JSONObject();
            payload.put("type", "telegram_star_gift_action");
            payload.put("version", 1);
            payload.put("sender_user_id", UserConfig.getInstance(account).getClientUserId());
            payload.put("recipient_user_id", recipientUserId);
            payload.put("action_tl", MorozGiftCodec.encodeAction(giftAction));
            JSONObject body = new JSONObject();
            body.put("recipient_device_id", peer);
            body.put("payload", payload);
            return request("POST", "/v1/send", body, auth()).getLong("id");
        }, callback);
    }

    public void poll(long afterId, Callback<JSONArray> callback) {
        execute(() -> request("GET", "/v1/inbox?after=" + Math.max(0, afterId), null, auth())
                .getJSONArray("items"), callback);
    }

    public void pollAndRestore(int account, long afterId, Callback<Integer> callback) {
        poll(afterId, (items, error) -> {
            if (error != null) {
                if (callback != null) callback.onResult(null, error);
                return;
            }
            try {
                JSONArray ids = restoreInboxItems(account, items);
                long maxId = preferences.getLong(KEY_LAST_INBOX_ID, afterId);
                for (int i = 0; items != null && i < items.length(); i++) {
                    JSONObject item = items.optJSONObject(i);
                    if (item != null) maxId = Math.max(maxId, item.optLong("id", 0));
                }
                if (maxId > preferences.getLong(KEY_LAST_INBOX_ID, 0)) {
                    preferences.edit().putLong(KEY_LAST_INBOX_ID, maxId).apply();
                }
                if (ids.length() == 0) {
                    if (callback != null) callback.onResult(0, null);
                    return;
                }
                acknowledge(ids, (ok, ackError) -> {
                    if (callback != null) callback.onResult(ackError == null ? ids.length() : null, ackError);
                });
            } catch (Throwable t) {
                if (callback != null) callback.onResult(null, t);
            }
        });
    }

    public void acknowledge(JSONArray ids, Callback<Boolean> callback) {
        execute(() -> {
            JSONObject body = new JSONObject();
            body.put("ids", ids == null ? new JSONArray() : ids);
            request("POST", "/v1/ack", body, auth());
            return true;
        }, callback);
    }

    /**
     * Decode relay inbox items and insert each gift into the matching private dialog.
     * The sender's Telegram account ID is carried inside the paired-device payload.
     */
    public static JSONArray restoreInboxItems(int account, JSONArray items) throws Exception {
        JSONArray acknowledged = new JSONArray();
        if (items == null) return acknowledged;
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            if (item == null) continue;
            JSONObject payload = item.optJSONObject("payload");
            if (payload == null || !"telegram_star_gift_action".equals(payload.optString("type"))
                    || payload.optInt("version") != 1) continue;
            long senderUserId = payload.optLong("sender_user_id", 0);
            long recipientUserId = payload.optLong("recipient_user_id", 0);
            String encodedAction = payload.optString("action_tl", "");
            long relayId = item.optLong("id", 0);
            if (senderUserId <= 0 || recipientUserId <= 0 || relayId <= 0 || encodedAction.isEmpty()) continue;
            long currentUserId = UserConfig.getInstance(account).getClientUserId();
            TLRPC.MessageAction action = MorozGiftCodec.decodeAction(encodedAction);
            int date = item.optInt("created", 0);
            if (currentUserId == recipientUserId) {
                restoreGiftMessage(account, senderUserId, senderUserId, action, date);
            } else if (currentUserId == senderUserId) {
                addLocalSentGiftMessage(account, recipientUserId, action, date);
            }
            // A paired installation with an unrelated Telegram account must not show
            // the gift in a mismatched chat; consume that relay item without rendering it.
            acknowledged.put(relayId);
        }
        return acknowledged;
    }

    /**
     * Rebuild a received payload as a normal local Telegram service message.
     * The dialog must be a private chat with senderUserId.
     */
    public static MessageObject restoreGiftMessage(int account, long dialogId, long senderUserId,
                                                   TLRPC.MessageAction action, int date) {
        if (!(action instanceof TLRPC.TL_messageActionStarGift)
                && !(action instanceof TLRPC.TL_messageActionStarGiftUnique)) {
            throw new IllegalArgumentException("Unsupported gift action");
        }
        TLRPC.TL_messageService message = new TLRPC.TL_messageService();
        int localId = UserConfig.getInstance(account).getNewMessageId();
        message.id = localId;
        message.local_id = localId;
        message.dialog_id = dialogId;
        message.from_id = MessagesController.getInstance(account).getPeer(senderUserId);
        message.peer_id = MessagesController.getInstance(account).getPeer(UserConfig.getInstance(account).getClientUserId());
        message.action = action;
        if (action instanceof TLRPC.TL_messageActionStarGift) {
            ((TLRPC.TL_messageActionStarGift) action).forceIn = true;
        }
        message.date = date > 0 ? date : ConnectionsManager.getInstance(account).getCurrentTime();
        message.unread = true;
        message.out = false;
        message.flags |= 256;
        MessageObject object = new MessageObject(account, message, false, false);
        ArrayList<MessageObject> objects = new ArrayList<>();
        objects.add(object);
        ArrayList<TLRPC.Message> messages = new ArrayList<>();
        messages.add(message);
        AndroidUtilities.runOnUIThread(() -> MessagesController.getInstance(account)
                .updateInterfaceWithMessages(dialogId, objects, 0));
        MessagesStorage.getInstance(account).putMessages(messages, false, true, false, 0, false, 0, 0);
        return object;
    }

    /** Insert the outgoing counterpart locally on the sender's device. */
    public static MessageObject addLocalSentGiftMessage(int account, long dialogId,
                                                        TLRPC.MessageAction action, int date) {
        if (dialogId <= 0 || (!(action instanceof TLRPC.TL_messageActionStarGift)
                && !(action instanceof TLRPC.TL_messageActionStarGiftUnique))) {
            throw new IllegalArgumentException("Invalid outgoing visual gift");
        }
        TLRPC.TL_messageService message = new TLRPC.TL_messageService();
        int localId = UserConfig.getInstance(account).getNewMessageId();
        message.id = localId;
        message.local_id = localId;
        message.dialog_id = dialogId;
        message.from_id = MessagesController.getInstance(account).getPeer(
                UserConfig.getInstance(account).getClientUserId());
        message.peer_id = MessagesController.getInstance(account).getPeer(dialogId);
        message.action = action;
        if (action instanceof TLRPC.TL_messageActionStarGift) {
            ((TLRPC.TL_messageActionStarGift) action).forceIn = true;
        }
        message.date = date > 0 ? date : ConnectionsManager.getInstance(account).getCurrentTime();
        message.unread = false;
        message.out = true;
        message.flags |= 256;
        MessageObject object = new MessageObject(account, message, false, false);
        ArrayList<MessageObject> objects = new ArrayList<>();
        objects.add(object);
        ArrayList<TLRPC.Message> messages = new ArrayList<>();
        messages.add(message);
        AndroidUtilities.runOnUIThread(() -> MessagesController.getInstance(account)
                .updateInterfaceWithMessages(dialogId, objects, 0));
        MessagesStorage.getInstance(account).putMessages(messages, false, true, false, 0, false, 0, 0);
        return object;
    }

    /**
     * Poll while the Android process is alive. Messages are reconstructed with the
     * standard Telegram service-message action, then acknowledged on the relay.
     */
    public static void startPolling(Context context) {
        synchronized (MorozGiftRelayClient.class) {
            if (pollingStarted) return;
            pollingStarted = true;
        }
        Context app = context.getApplicationContext();
        POLL_HANDLER.postDelayed(new Runnable() {
            @Override
            public void run() {
                try {
                    String endpoint = getEndpoint(app);
                    if (!endpoint.isEmpty()) {
                        int account = UserConfig.selectedAccount;
                        if (UserConfig.getInstance(account).isClientActivated()) {
                            try {
                                MorozGiftRelayClient client = new MorozGiftRelayClient(app, endpoint);
                                if (client.isRegistered()) {
                                    long after = client.preferences.getLong(KEY_LAST_INBOX_ID, 0);
                                    client.pollAndRestore(account, after, (count, error) -> {
                                        if (error != null) FileLog.e("MorozGiftRelay: inbox polling failed", error);
                                    });
                                }
                            } catch (Throwable t) {
                                FileLog.e("MorozGiftRelay: polling setup failed", t);
                            }
                        }
                    }
                } catch (Throwable t) {
                    FileLog.e("MorozGiftRelay: polling loop failed", t);
                } finally {
                    POLL_HANDLER.postDelayed(this, 5000);
                }
            }
        }, 5000);
    }

    /**
     * Entry point used by the bundled Visual Gifts plugin. It sends the native
     * Telegram action through the paired relay, then inserts the outgoing native
     * service message locally only after the relay accepted the gift.
     */
    public static void sendFromPlugin(int account, long recipientUserId, TLRPC.MessageAction action) {
        Context app = ApplicationLoader.applicationContext;
        if (app == null || recipientUserId <= 0 || action == null) {
            return;
        }
        try {
            MorozGiftRelayClient relay = new MorozGiftRelayClient(app, null);
            if (!relay.isRegistered()) {
                AndroidUtilities.runOnUIThread(() -> Toast.makeText(app,
                        "Сначала настрой визуальные подарки и свяжи второе устройство",
                        Toast.LENGTH_LONG).show());
                return;
            }
            relay.refreshPairedPeer((peer, peerError) -> {
                if (peerError != null || peer == null || peer.isEmpty()) {
                    AndroidUtilities.runOnUIThread(() -> Toast.makeText(app,
                            "Нет связанного устройства. Открой настройку визуального подарка и введи код второго устройства",
                            Toast.LENGTH_LONG).show());
                    return;
                }
                final TLRPC.MessageAction copy;
                try {
                    copy = MorozGiftCodec.decodeAction(MorozGiftCodec.encodeAction(action));
                } catch (Throwable codecError) {
                    FileLog.e("MorozGiftRelay: cannot clone plugin gift action", codecError);
                    AndroidUtilities.runOnUIThread(() -> Toast.makeText(app,
                            "Не удалось подготовить подарок", Toast.LENGTH_LONG).show());
                    return;
                }
                relay.send(account, recipientUserId, copy, (id, sendError) -> {
                    if (sendError != null) {
                        FileLog.e("MorozGiftRelay: plugin gift send failed", sendError);
                        Toast.makeText(app,
                                "Не удалось доставить подарок: " + sendError.getMessage(),
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    try {
                        addLocalSentGiftMessage(account, recipientUserId, copy, 0);
                        Toast.makeText(app, "Визуальный подарок отправлен",
                                Toast.LENGTH_SHORT).show();
                    } catch (Throwable localError) {
                        FileLog.e("MorozGiftRelay: cannot add local outgoing gift", localError);
                        Toast.makeText(app,
                                "Подарок доставлен, но не добавлен в исходящий чат",
                                Toast.LENGTH_LONG).show();
                    }
                });
            });
        } catch (Throwable t) {
            FileLog.e("MorozGiftRelay: plugin send setup failed", t);
            AndroidUtilities.runOnUIThread(() -> Toast.makeText(app,
                    "Визуальные подарки не настроены: " + t.getMessage(),
                    Toast.LENGTH_LONG).show());
        }
    }

    private String auth() {
        String token = preferences.getString(KEY_TOKEN, "");
        if (token.isEmpty()) throw new IllegalStateException("Device is not registered");
        return "Bearer " + token;
    }

    private interface Task<T> { T run() throws Exception; }

    private <T> void execute(Task<T> task, Callback<T> callback) {
        EXECUTOR.execute(() -> {
            T value = null;
            Throwable error = null;
            try {
                value = task.run();
            } catch (Throwable t) {
                error = t;
            }
            if (callback != null) {
                final T result = value;
                final Throwable failure = error;
                AndroidUtilities.runOnUIThread(() -> callback.onResult(result, failure));
            }
        });
    }

    private JSONObject request(String method, String path, JSONObject body, String authorization) throws Exception {
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(baseUrl + path).openConnection();
            connection.setRequestMethod(method);
            connection.setConnectTimeout(CONNECT_TIMEOUT);
            connection.setReadTimeout(READ_TIMEOUT);
            connection.setRequestProperty("Accept", "application/json");
            if (authorization != null) connection.setRequestProperty("Authorization", authorization);
            if (body != null) {
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                connection.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(bytes);
                }
            }
            int status = connection.getResponseCode();
            InputStream input = status >= 200 && status < 300
                    ? connection.getInputStream() : connection.getErrorStream();
            ByteArrayOutputStream output = new ByteArrayOutputStream();
            if (input != null) {
                try (InputStream in = input) {
                    byte[] buffer = new byte[8192];
                    int count;
                    while ((count = in.read(buffer)) != -1) output.write(buffer, 0, count);
                }
            }
            String response = new String(output.toByteArray(), StandardCharsets.UTF_8);
            JSONObject json = response.isEmpty() ? new JSONObject() : new JSONObject(response);
            if (status < 200 || status >= 300) {
                throw new IllegalStateException("Relay HTTP " + status + ": " + json.optString("error", "request_failed"));
            }
            return json;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }
}
