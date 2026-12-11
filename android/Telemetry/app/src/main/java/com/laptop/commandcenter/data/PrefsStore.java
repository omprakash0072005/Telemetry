package com.laptop.commandcenter.data;

import android.content.Context;
import android.content.SharedPreferences;

import com.laptop.commandcenter.BuildConfig;

/**
 * Persistent preferences for connection transport, authentication, and monitoring options.
 * Wi-Fi IP and USB loopback are resolved independently so switching transports preserves config.
 */
public class PrefsStore {
    public static final String MODE_WIFI = "WIFI";
    public static final String MODE_USB = "USB";
    public static final String THEME_CYAN = "CYAN";
    public static final String THEME_BLUE = "BLUE";
    public static final String CLOCK_DIGITAL = "DIGITAL";
    public static final String CLOCK_ANALOG = "ANALOG";
    public static final String DEFAULT_CLOCK_COLOR = "#00FF66";

    private static final String PREF_NAME = "command_center_prefs";
    private static final String KEY_MODE = "connection_mode";
    private static final String KEY_WIFI_HOST = "wifi_host";
    private static final String KEY_PORT = "server_port";
    private static final String KEY_TOKEN = "auth_token";
    private static final String KEY_DEVICE_ID = "device_id";
    private static final String KEY_INTERVAL_MS = "interval_ms";
    private static final String KEY_AUTO_RECONNECT = "auto_reconnect";
    private static final String KEY_KEEP_SCREEN_ON = "keep_screen_on";
    private static final String KEY_THEME_ACCENT = "theme_accent";
    private static final String KEY_SHOW_THREADS = "show_threads";
    private static final String KEY_CLOCK_ENABLED = "standby_clock_enabled";
    private static final String KEY_CLOCK_STYLE = "standby_clock_style";
    private static final String KEY_CLOCK_COLOR = "standby_clock_color";
    private static final String KEY_CLOCK_24H = "standby_clock_24h";
    private static final String KEY_CLOCK_MINUTES = "standby_clock_minutes";

    private final SharedPreferences prefs;

    public PrefsStore(Context context) {
        this.prefs = context.getApplicationContext().getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE);
    }

    public String getConnectionMode() {
        return prefs.getString(KEY_MODE, MODE_WIFI);
    }

    public void setConnectionMode(String mode) {
        prefs.edit().putString(KEY_MODE, MODE_USB.equals(mode) ? MODE_USB : MODE_WIFI).apply();
    }

    public String getWifiHost() {
        return prefs.getString(KEY_WIFI_HOST, "");
    }

    public void setWifiHost(String host) {
        prefs.edit().putString(KEY_WIFI_HOST, host == null ? "" : host.trim()).apply();
    }

    public int getPort() {
        return prefs.getInt(KEY_PORT, BuildConfig.DEFAULT_PORT);
    }

    public void setPort(int port) {
        int clamped = Math.max(1, Math.min(65535, port));
        prefs.edit().putInt(KEY_PORT, clamped).apply();
    }

    public String getActiveHost() {
        return MODE_USB.equals(getConnectionMode()) ? "127.0.0.1" : getWifiHost();
    }

    public String getHttpBaseUrl() {
        return "http://" + getActiveHost() + ":" + getPort();
    }

    public String getWsUrl() {
        return "ws://" + getActiveHost() + ":" + getPort() + "/ws/telemetry?token=" + getAuthToken();
    }

    public String getAuthToken() {
        return prefs.getString(KEY_TOKEN, "");
    }

    public void setAuthCredentials(String token, String deviceId) {
        prefs.edit()
                .putString(KEY_TOKEN, token == null ? "" : token.trim())
                .putString(KEY_DEVICE_ID, deviceId == null ? "" : deviceId.trim())
                .apply();
    }

    public void clearAuthCredentials() {
        prefs.edit().remove(KEY_TOKEN).remove(KEY_DEVICE_ID).apply();
    }

    public boolean hasAuthToken() {
        return !getAuthToken().isEmpty();
    }

    public int getIntervalMs() {
        return prefs.getInt(KEY_INTERVAL_MS, 1000);
    }

    public void setIntervalMs(int intervalMs) {
        int clamped = Math.max(500, Math.min(5000, intervalMs));
        prefs.edit().putInt(KEY_INTERVAL_MS, clamped).apply();
    }

    public boolean isAutoReconnect() {
        return prefs.getBoolean(KEY_AUTO_RECONNECT, true);
    }

    public void setAutoReconnect(boolean enabled) {
        prefs.edit().putBoolean(KEY_AUTO_RECONNECT, enabled).apply();
    }

    public boolean isKeepScreenOn() {
        return prefs.getBoolean(KEY_KEEP_SCREEN_ON, true);
    }

    public void setKeepScreenOn(boolean keepOn) {
        prefs.edit().putBoolean(KEY_KEEP_SCREEN_ON, keepOn).apply();
    }

    public String getThemeAccent() {
        return prefs.getString(KEY_THEME_ACCENT, THEME_CYAN);
    }

    public void setThemeAccent(String accent) {
        prefs.edit().putString(KEY_THEME_ACCENT, THEME_BLUE.equals(accent) ? THEME_BLUE : THEME_CYAN).apply();
    }

    public boolean isShowPerThreadBars() {
        return prefs.getBoolean(KEY_SHOW_THREADS, true);
    }

    public void setShowPerThreadBars(boolean show) {
        prefs.edit().putBoolean(KEY_SHOW_THREADS, show).apply();
    }

    public boolean isStandbyClockEnabled() {
        return prefs.getBoolean(KEY_CLOCK_ENABLED, true);
    }

    public void setStandbyClockEnabled(boolean enabled) {
        prefs.edit().putBoolean(KEY_CLOCK_ENABLED, enabled).apply();
    }

    public String getClockStyle() {
        return prefs.getString(KEY_CLOCK_STYLE, CLOCK_DIGITAL);
    }

    public void setClockStyle(String style) {
        prefs.edit().putString(KEY_CLOCK_STYLE, CLOCK_ANALOG.equals(style) ? CLOCK_ANALOG : CLOCK_DIGITAL).apply();
    }

    public String getClockColorHex() {
        return prefs.getString(KEY_CLOCK_COLOR, DEFAULT_CLOCK_COLOR);
    }

    public void setClockColorHex(String hex) {
        prefs.edit().putString(KEY_CLOCK_COLOR, hex == null ? DEFAULT_CLOCK_COLOR : hex).apply();
    }

    public boolean isClock24Hour() {
        return prefs.getBoolean(KEY_CLOCK_24H, false);
    }

    public void setClock24Hour(boolean use24h) {
        prefs.edit().putBoolean(KEY_CLOCK_24H, use24h).apply();
    }

    public int getClockTriggerMinutes() {
        return prefs.getInt(KEY_CLOCK_MINUTES, 10);
    }

    public void setClockTriggerMinutes(int minutes) {
        prefs.edit().putInt(KEY_CLOCK_MINUTES, Math.max(0, Math.min(60, minutes))).apply();
    }
}
