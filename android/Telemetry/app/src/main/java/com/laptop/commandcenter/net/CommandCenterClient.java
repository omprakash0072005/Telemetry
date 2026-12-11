package com.laptop.commandcenter.net;

import android.os.Build;
import android.os.Handler;
import android.os.Looper;

import com.laptop.commandcenter.data.PrefsStore;
import com.laptop.commandcenter.data.TelemetryModel;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

/**
 * Manages authenticated REST calls, live WebSocket telemetry streaming, and auto-reconnect.
 */
public class CommandCenterClient {

    public enum ConnectionState {
        DISCONNECTED,
        CONNECTING,
        CONNECTED,
        RECONNECTING
    }

    public interface Listener {
        void onConnectionStateChanged(ConnectionState state, String detail);
        void onTelemetryReceived(TelemetryModel.Snapshot snapshot);
        void onPowerEvent(String action, int delaySeconds);
        void onBackendError(String message);
    }

    public interface PairCallback {
        void onSuccess(String deviceId, String token);
        void onError(String message);
    }

    public interface ProcessListCallback {
        void onSuccess(List<TelemetryModel.ProcessItem> items);
        void onError(String message);
    }

    public interface ProcessDetailCallback {
        void onSuccess(TelemetryModel.ProcessItem item);
        void onError(String message);
    }

    public interface CommandCallback {
        void onSuccess(String message);
        void onError(String message);
    }

    private static final MediaType JSON_MEDIA = MediaType.parse("application/json; charset=utf-8");

    private final PrefsStore prefs;
    private final Listener listener;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final OkHttpClient httpClient;

    private WebSocket activeSocket;
    private boolean userRequestedDisconnect = true;
    private int reconnectAttempt = 0;

    private final Runnable reconnectRunnable = this::openWebSocketInternal;

    public CommandCenterClient(PrefsStore prefs, Listener listener) {
        this.prefs = prefs;
        this.listener = listener;
        this.httpClient = new OkHttpClient.Builder()
                .connectTimeout(5, TimeUnit.SECONDS)
                .readTimeout(15, TimeUnit.SECONDS)
                .writeTimeout(5, TimeUnit.SECONDS)
                .pingInterval(15, TimeUnit.SECONDS)
                .build();
    }

    public void pairWithPin(String pin, PairCallback callback) {
        try {
            JSONObject body = new JSONObject();
            body.put("pin", pin.trim());
            body.put("device_name", Build.MODEL != null ? Build.MODEL : "Android Device");

            Request req = new Request.Builder()
                    .url(prefs.getHttpBaseUrl() + "/api/auth/pair")
                    .post(RequestBody.create(JSON_MEDIA, body.toString()))
                    .build();

            httpClient.newCall(req).enqueue(new Callback() {
                @Override
                public void onFailure(Call call, IOException e) {
                    mainHandler.post(() -> callback.onError("Network error: " + e.getMessage()));
                }

                @Override
                public void onResponse(Call call, Response response) throws IOException {
                    String raw = response.body() != null ? response.body().string() : "";
                    if (!response.isSuccessful()) {
                        String detail = extractDetail(raw, "Pairing failed (" + response.code() + ")");
                        mainHandler.post(() -> callback.onError(detail));
                        return;
                    }
                    try {
                        JSONObject json = new JSONObject(raw);
                        String token = json.getString("token");
                        String deviceId = json.getJSONObject("device").optString("device_id", "");
                        prefs.setAuthCredentials(token, deviceId);
                        mainHandler.post(() -> callback.onSuccess(deviceId, token));
                    } catch (Exception e) {
                        mainHandler.post(() -> callback.onError("Invalid server response"));
                    }
                }
            });
        } catch (Exception e) {
            callback.onError(e.getMessage());
        }
    }

    public void connect() {
        userRequestedDisconnect = false;
        reconnectAttempt = 0;
        mainHandler.removeCallbacks(reconnectRunnable);
        if (!prefs.hasAuthToken()) {
            notifyState(ConnectionState.DISCONNECTED, "Pair device with 6-digit PIN first");
            return;
        }
        openWebSocketInternal();
    }

    public void disconnect() {
        userRequestedDisconnect = true;
        mainHandler.removeCallbacks(reconnectRunnable);
        closeActiveSocket();
        notifyState(ConnectionState.DISCONNECTED, "Disconnected");
    }

    public void reconnect() {
        closeActiveSocket();
        connect();
    }

    private void closeActiveSocket() {
        if (activeSocket != null) {
            try {
                activeSocket.close(1000, "Client closing");
            } catch (Exception ignored) {
            }
            activeSocket = null;
        }
    }

    private void openWebSocketInternal() {
        closeActiveSocket();
        if (userRequestedDisconnect || !prefs.hasAuthToken()) {
            return;
        }

        notifyState(
                reconnectAttempt > 0 ? ConnectionState.RECONNECTING : ConnectionState.CONNECTING,
                prefs.getActiveHost() + ":" + prefs.getPort());

        Request req = new Request.Builder()
                .url(prefs.getWsUrl())
                .build();

        activeSocket = httpClient.newWebSocket(req, new WebSocketListener() {
            @Override
            public void onOpen(WebSocket webSocket, Response response) {
                reconnectAttempt = 0;
                notifyState(ConnectionState.CONNECTED, prefs.getConnectionMode());
                // Sync configured refresh interval upon connect.
                sendWsAction("set_interval", prefs.getIntervalMs());
            }

            @Override
            public void onMessage(WebSocket webSocket, String text) {
                try {
                    JSONObject msg = new JSONObject(text);
                    String type = msg.optString("type");
                    if ("telemetry".equals(type)) {
                        TelemetryModel.Snapshot snap = TelemetryModel.Snapshot.fromEnvelope(msg);
                        mainHandler.post(() -> listener.onTelemetryReceived(snap));
                    } else if ("power_event".equals(type)) {
                        String action = msg.optString("action", "");
                        int delay = msg.optInt("delay_seconds", 2);
                        mainHandler.post(() -> listener.onPowerEvent(action, delay));
                    } else if ("error".equals(type)) {
                        String detail = msg.optString("detail", "Backend error");
                        mainHandler.post(() -> listener.onBackendError(detail));
                    }
                } catch (Exception ignored) {
                }
            }

            @Override
            public void onClosing(WebSocket webSocket, int code, String reason) {
                webSocket.close(1000, null);
            }

            @Override
            public void onClosed(WebSocket webSocket, int code, String reason) {
                handleDisconnect(code == 4401 ? "Unauthorized token - please re-pair" : reason);
            }

            @Override
            public void onFailure(WebSocket webSocket, Throwable t, Response response) {
                if (response != null && response.code() == 401) {
                    handleDisconnect("Unauthorized token - please re-pair");
                } else {
                    handleDisconnect(t.getMessage());
                }
            }
        });
    }

    private void handleDisconnect(String reason) {
        activeSocket = null;
        if (userRequestedDisconnect) {
            notifyState(ConnectionState.DISCONNECTED, "Disconnected");
            return;
        }
        if (reason != null && reason.contains("Unauthorized")) {
            userRequestedDisconnect = true;
            notifyState(ConnectionState.DISCONNECTED, reason);
            return;
        }
        if (!prefs.isAutoReconnect()) {
            notifyState(ConnectionState.DISCONNECTED, reason != null ? reason : "Connection lost");
            return;
        }
        reconnectAttempt++;
        long delayMs = Math.min(10000L, 1000L * (1L << Math.min(3, reconnectAttempt - 1)));
        notifyState(ConnectionState.RECONNECTING, "Retry in " + (delayMs / 1000) + "s");
        mainHandler.removeCallbacks(reconnectRunnable);
        mainHandler.postDelayed(reconnectRunnable, delayMs);
    }

    public void sendWsAction(String action, Integer intervalMs) {
        WebSocket ws = activeSocket;
        if (ws != null) {
            try {
                JSONObject msg = new JSONObject();
                msg.put("action", action);
                if (intervalMs != null) {
                    msg.put("interval_ms", intervalMs);
                }
                ws.send(msg.toString());
                return;
            } catch (Exception ignored) {
            }
        }
        // Fallback to REST control if WS is momentarily unavailable.
        try {
            JSONObject body = new JSONObject();
            body.put("action", action);
            if (intervalMs != null) {
                body.put("interval_ms", intervalMs);
            }
            Request req = authorizedBuilder("/api/monitoring/control")
                    .post(RequestBody.create(JSON_MEDIA, body.toString()))
                    .build();
            httpClient.newCall(req).enqueue(new Callback() {
                @Override
                public void onFailure(Call call, IOException e) {}

                @Override
                public void onResponse(Call call, Response response) {
                    response.close();
                }
            });
        } catch (Exception ignored) {
        }
    }

    public void fetchProcesses(String search, String sortBy, ProcessListCallback callback) {
        if (!prefs.hasAuthToken()) {
            mainHandler.post(() -> callback.onError("Not paired"));
            return;
        }
        try {
            String q = URLEncoder.encode(search == null ? "" : search, StandardCharsets.UTF_8.name());
            String s = URLEncoder.encode(sortBy == null ? "cpu" : sortBy, StandardCharsets.UTF_8.name());
            String path = "/api/processes?search=" + q + "&sort_by=" + s + "&limit=120";
            Request req = authorizedBuilder(path).get().build();
            httpClient.newCall(req).enqueue(new Callback() {
                @Override
                public void onFailure(Call call, IOException e) {
                    mainHandler.post(() -> callback.onError(e.getMessage()));
                }

                @Override
                public void onResponse(Call call, Response response) throws IOException {
                    String raw = response.body() != null ? response.body().string() : "";
                    if (!response.isSuccessful()) {
                        mainHandler.post(() -> callback.onError(extractDetail(raw, "HTTP " + response.code())));
                        return;
                    }
                    try {
                        JSONObject json = new JSONObject(raw);
                        JSONArray arr = json.optJSONArray("processes");
                        List<TelemetryModel.ProcessItem> items = new ArrayList<>();
                        if (arr != null) {
                            for (int i = 0; i < arr.length(); i++) {
                                JSONObject o = arr.optJSONObject(i);
                                if (o != null) {
                                    items.add(TelemetryModel.ProcessItem.fromJson(o));
                                }
                            }
                        }
                        mainHandler.post(() -> callback.onSuccess(items));
                    } catch (Exception e) {
                        mainHandler.post(() -> callback.onError("Parse error"));
                    }
                }
            });
        } catch (Exception e) {
            callback.onError(e.getMessage());
        }
    }

    public void fetchProcessDetail(int pid, ProcessDetailCallback callback) {
        Request req = authorizedBuilder("/api/processes/" + pid).get().build();
        httpClient.newCall(req).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                mainHandler.post(() -> callback.onError(e.getMessage()));
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                String raw = response.body() != null ? response.body().string() : "";
                if (!response.isSuccessful()) {
                    mainHandler.post(() -> callback.onError(extractDetail(raw, "HTTP " + response.code())));
                    return;
                }
                try {
                    JSONObject proc = new JSONObject(raw).getJSONObject("process");
                    TelemetryModel.ProcessItem item = TelemetryModel.ProcessItem.fromJson(proc);
                    mainHandler.post(() -> callback.onSuccess(item));
                } catch (Exception e) {
                    mainHandler.post(() -> callback.onError("Parse error"));
                }
            }
        });
    }

    public void endTask(int pid, boolean force, CommandCallback callback) {
        if (!prefs.hasAuthToken()) {
            mainHandler.post(() -> callback.onError("Not paired"));
            return;
        }
        try {
            JSONObject body = new JSONObject();
            body.put("pid", pid);
            body.put("confirmed", true);
            body.put("force", force);
            postCommand("/api/commands/end-task", body, callback);
        } catch (Exception e) {
            callback.onError(e.getMessage());
        }
    }

    public void sendPowerAction(String action, int delaySeconds, CommandCallback callback) {
        if (!prefs.hasAuthToken()) {
            mainHandler.post(() -> callback.onError("Not paired"));
            return;
        }
        try {
            JSONObject body = new JSONObject();
            body.put("action", action);
            body.put("confirmed", true);
            body.put("delay_seconds", delaySeconds);
            postCommand("/api/commands/power", body, callback);
        } catch (Exception e) {
            callback.onError(e.getMessage());
        }
    }

    private void postCommand(String path, JSONObject body, CommandCallback callback) {
        Request req = authorizedBuilder(path)
                .post(RequestBody.create(JSON_MEDIA, body.toString()))
                .build();
        httpClient.newCall(req).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                mainHandler.post(() -> callback.onError("Network error: " + e.getMessage()));
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                String raw = response.body() != null ? response.body().string() : "";
                if (!response.isSuccessful()) {
                    mainHandler.post(() -> callback.onError(extractDetail(raw, "Command rejected (" + response.code() + ")")));
                    return;
                }
                String msg = extractMessage(raw, "Command completed");
                mainHandler.post(() -> callback.onSuccess(msg));
            }
        });
    }

    private static String extractMessage(String raw, String fallback) {
        try {
            return new JSONObject(raw).optString("message", fallback);
        } catch (Exception ignored) {
            return fallback;
        }
    }

    private Request.Builder authorizedBuilder(String path) {
        return new Request.Builder()
                .url(prefs.getHttpBaseUrl() + path)
                .header("Authorization", "Bearer " + prefs.getAuthToken());
    }

    private void notifyState(ConnectionState state, String detail) {
        mainHandler.post(() -> listener.onConnectionStateChanged(state, detail));
    }

    private static String extractDetail(String raw, String fallback) {
        try {
            JSONObject obj = new JSONObject(raw);
            return obj.optString("detail", fallback);
        } catch (Exception ignored) {
            return fallback;
        }
    }
}
