package org.telegram.messenger;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;
import org.telegram.tgnet.TLRPC;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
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
    private static final int CONNECT_TIMEOUT = 10000;
    private static final int READ_TIMEOUT = 15000;
    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor();

    private final SharedPreferences preferences;
    private final String baseUrl;

    public MorozGiftRelayClient(Context context, String relayBaseUrl) {
        preferences = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String normalized = relayBaseUrl == null ? "" : relayBaseUrl.trim();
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
            JSONObject result = request("POST", "/v1/register", null, null);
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

    public void send(TLRPC.MessageAction giftAction, Callback<Long> callback) {
        execute(() -> {
            String peer = preferences.getString(KEY_PEER, "");
            if (peer.isEmpty()) throw new IllegalStateException("No paired device");
            JSONObject payload = new JSONObject();
            payload.put("type", "telegram_star_gift_action");
            payload.put("version", 1);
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

    public void acknowledge(JSONArray ids, Callback<Boolean> callback) {
        execute(() -> {
            JSONObject body = new JSONObject();
            body.put("ids", ids == null ? new JSONArray() : ids);
            request("POST", "/v1/ack", body, auth());
            return true;
        }, callback);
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
