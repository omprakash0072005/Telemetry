package com.laptop.commandcenter;

import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.data.PrefsStore;
import com.laptop.commandcenter.data.TelemetryModel;
import com.laptop.commandcenter.net.CommandCenterClient;
import com.laptop.commandcenter.ui.AnalogClockHudView;
import com.laptop.commandcenter.ui.DashboardHost;
import com.laptop.commandcenter.ui.NetworkFragment;
import com.laptop.commandcenter.ui.OverviewFragment;
import com.laptop.commandcenter.ui.PerformanceFragment;
import com.laptop.commandcenter.ui.SettingsFragment;
import com.laptop.commandcenter.ui.SevenSegmentClockView;
import com.laptop.commandcenter.ui.SystemFragment;
import com.laptop.commandcenter.ui.TaskManagerFragment;

import java.util.Locale;

/**
 * Native Android Telemetry console hosting 6 telemetry tabs and automatic standby clock.
 */
public class MainActivity extends AppCompatActivity implements DashboardHost, CommandCenterClient.Listener {

    private static final String KEY_ACTIVE_TAB = "active_tab";
    private static final TelemetryModel.HistoryBuffer SHARED_HISTORY = new TelemetryModel.HistoryBuffer();
    private static TelemetryModel.Snapshot sharedLatestSnapshot;

    private PrefsStore prefs;
    private CommandCenterClient client;
    private CommandCenterClient.ConnectionState connectionState = CommandCenterClient.ConnectionState.DISCONNECTED;
    private boolean paused = false;

    private TextView tvConnectionStatus;
    private TextView tvLandNetRate;
    private TextView tvLandBattery;
    private Button btnPauseResume;
    private TextView[] navTabs;
    private View[] tabIndicators;
    private int activeTabIndex = 0;

    // Standby clock overlay
    private View standbyClockOverlay;
    private SevenSegmentClockView clockDigitalView;
    private AnalogClockHudView clockAnalogView;
    private TextView tvClockStatusHint;
    private boolean standbyClockVisible = false;
    private boolean clockPreviewMode = false;
    private boolean laptopSleeping = false;
    private long sleepOrDisconnectSinceMs = 0L;
    private long manualSnoozeUntilMs = 0L;

    private final Handler clockHandler = new Handler(Looper.getMainLooper());
    private final Runnable clockTicker = new Runnable() {
        @Override
        public void run() {
            if (standbyClockVisible) {
                if (clockDigitalView != null && clockDigitalView.getVisibility() == View.VISIBLE) {
                    clockDigitalView.invalidate();
                }
                if (clockAnalogView != null && clockAnalogView.getVisibility() == View.VISIBLE) {
                    clockAnalogView.invalidate();
                }
            } else {
                evaluateDisconnectedStandbyTimeout();
            }
            clockHandler.postDelayed(this, 1000L);
        }
    };

    private final Fragment[] fragments = new Fragment[] {
            new OverviewFragment(),
            new PerformanceFragment(),
            new TaskManagerFragment(),
            new NetworkFragment(),
            new SystemFragment(),
            new SettingsFragment()
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        prefs = new PrefsStore(this);
        client = new CommandCenterClient(prefs, this);
        applyKeepScreenOn(prefs.isKeepScreenOn());

        tvConnectionStatus = findViewById(R.id.tvConnectionStatus);
        tvLandNetRate = findViewById(R.id.tvLandNetRate);
        tvLandBattery = findViewById(R.id.tvLandBattery);
        btnPauseResume = findViewById(R.id.btnPauseResume);
        Button btnRefreshNow = findViewById(R.id.btnRefreshNow);

        standbyClockOverlay = findViewById(R.id.standbyClockOverlay);
        clockDigitalView = findViewById(R.id.clockDigitalView);
        clockAnalogView = findViewById(R.id.clockAnalogView);
        tvClockStatusHint = findViewById(R.id.tvClockStatusHint);

        if (standbyClockOverlay != null) {
            standbyClockOverlay.setOnClickListener(v -> {
                if (!clockPreviewMode) {
                    manualSnoozeUntilMs = System.currentTimeMillis() + 60_000L;
                }
                clockPreviewMode = false;
                setStandbyClockVisible(false, null);
            });
            refreshStandbyClockAppearance();
        }

        navTabs = new TextView[] {
                findViewById(R.id.tabOverview),
                findViewById(R.id.tabPerformance),
                findViewById(R.id.tabTasks),
                findViewById(R.id.tabNetwork),
                findViewById(R.id.tabSystem),
                findViewById(R.id.tabSettings)
        };

        tabIndicators = new View[] {
                findViewById(R.id.indOverview),
                findViewById(R.id.indPerformance),
                findViewById(R.id.indTasks),
                findViewById(R.id.indNetwork),
                findViewById(R.id.indSystem),
                findViewById(R.id.indSettings)
        };

        for (int i = 0; i < navTabs.length; i++) {
            final int idx = i;
            navTabs[i].setOnClickListener(v -> selectTab(idx));
        }

        btnPauseResume.setOnClickListener(v -> {
            paused = !paused;
            client.sendWsAction(paused ? "pause" : "resume", null);
            btnPauseResume.setText(paused ? "RESUME" : "PAUSE");
            updateStatusBadge(connectionState, prefs.getConnectionMode());
        });

        btnRefreshNow.setOnClickListener(v -> {
            client.sendWsAction("refresh", null);
            if (activeTabIndex == 2 && fragments[2] instanceof TaskManagerFragment) {
                ((TaskManagerFragment) fragments[2]).loadProcesses();
            }
        });

        if (sharedLatestSnapshot != null) {
            updateLandscapeHeaderTelemetry(sharedLatestSnapshot);
        }

        int initialTab = savedInstanceState != null
                ? savedInstanceState.getInt(KEY_ACTIVE_TAB, prefs.hasAuthToken() ? 0 : 5)
                : (prefs.hasAuthToken() ? 0 : 5);
        selectTab(initialTab);
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putInt(KEY_ACTIVE_TAB, activeTabIndex);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (prefs.hasAuthToken()) {
            client.connect();
        }
        clockHandler.removeCallbacks(clockTicker);
        clockHandler.post(clockTicker);
    }

    @Override
    protected void onStop() {
        super.onStop();
        clockHandler.removeCallbacks(clockTicker);
        client.disconnect();
    }

    @Override
    public void onBackPressed() {
        if (standbyClockVisible) {
            if (!clockPreviewMode) {
                manualSnoozeUntilMs = System.currentTimeMillis() + 60_000L;
            }
            clockPreviewMode = false;
            setStandbyClockVisible(false, null);
            return;
        }
        super.onBackPressed();
    }

    private void selectTab(int index) {
        activeTabIndex = index;
        Fragment target = fragments[index];
        getSupportFragmentManager()
                .beginTransaction()
                .replace(R.id.fragmentContainer, target)
                .commit();

        int activeColor = Color.parseColor("#00E5FF");
        int mutedColor = Color.parseColor("#94A3B8");
        for (int i = 0; i < navTabs.length; i++) {
            navTabs[i].setTextColor(i == index ? activeColor : mutedColor);
            navTabs[i].setTypeface(null, i == index ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
            if (tabIndicators != null && tabIndicators[i] != null) {
                tabIndicators[i].setBackgroundColor(i == index ? activeColor : Color.TRANSPARENT);
            }
        }
    }

    @Override
    public void onConnectionStateChanged(CommandCenterClient.ConnectionState state, String detail) {
        this.connectionState = state;
        updateStatusBadge(state, detail);
        if (state == CommandCenterClient.ConnectionState.CONNECTED) {
            sleepOrDisconnectSinceMs = 0L;
            laptopSleeping = false;
        } else if ((state == CommandCenterClient.ConnectionState.RECONNECTING
                || state == CommandCenterClient.ConnectionState.DISCONNECTED) && prefs.hasAuthToken()) {
            if (sleepOrDisconnectSinceMs == 0L) {
                sleepOrDisconnectSinceMs = System.currentTimeMillis();
            }
        }
    }

    @Override
    public void onPowerEvent(String action, int delaySeconds) {
        if ("sleep".equalsIgnoreCase(action)) {
            laptopSleeping = true;
            sleepOrDisconnectSinceMs = System.currentTimeMillis();
            if (prefs.isStandbyClockEnabled() && prefs.getClockTriggerMinutes() == 0) {
                clockPreviewMode = false;
                setStandbyClockVisible(true, "LAPTOP SLEEPING · TAP TO PEEK");
            }
        }
    }

    private void evaluateDisconnectedStandbyTimeout() {
        if (!prefs.isStandbyClockEnabled() || standbyClockVisible || sleepOrDisconnectSinceMs == 0L) {
            return;
        }
        if (System.currentTimeMillis() < manualSnoozeUntilMs) {
            return;
        }
        if (connectionState == CommandCenterClient.ConnectionState.CONNECTED) {
            return;
        }
        long thresholdMs = prefs.getClockTriggerMinutes() * 60_000L;
        long elapsed = System.currentTimeMillis() - sleepOrDisconnectSinceMs;
        if ((thresholdMs == 0L && laptopSleeping) || (thresholdMs > 0L && elapsed >= thresholdMs)) {
            clockPreviewMode = false;
            String reason = laptopSleeping ? "LAPTOP SLEEPING · TAP TO PEEK" : "LAPTOP STANDBY / SLEEP · TAP TO PEEK";
            setStandbyClockVisible(true, reason);
        }
    }

    private void updateStatusBadge(CommandCenterClient.ConnectionState state, String detail) {
        boolean isLandscapeHeader = tvLandNetRate != null;
        if (state == CommandCenterClient.ConnectionState.CONNECTED) {
            if (paused) {
                tvConnectionStatus.setText(isLandscapeHeader ? "● PAUSED" : getString(R.string.status_paused));
                tvConnectionStatus.setTextColor(Color.parseColor("#FFB300"));
            } else {
                String base = PrefsStore.MODE_USB.equals(prefs.getConnectionMode())
                        ? getString(R.string.status_connected_usb)
                        : getString(R.string.status_connected_wifi);
                tvConnectionStatus.setText(isLandscapeHeader ? ("● " + base) : base);
                tvConnectionStatus.setTextColor(Color.parseColor("#00E676"));
            }
        } else if (state == CommandCenterClient.ConnectionState.CONNECTING) {
            tvConnectionStatus.setText("CONNECTING · " + detail);
            tvConnectionStatus.setTextColor(Color.parseColor("#00E5FF"));
        } else if (state == CommandCenterClient.ConnectionState.RECONNECTING) {
            tvConnectionStatus.setText("RECONNECTING · " + detail);
            tvConnectionStatus.setTextColor(Color.parseColor("#FFB300"));
        } else {
            tvConnectionStatus.setText(detail != null && !detail.isEmpty() ? detail : getString(R.string.status_disconnected));
            tvConnectionStatus.setTextColor(Color.parseColor("#FF5252"));
        }
    }

    @Override
    public void onTelemetryReceived(TelemetryModel.Snapshot snapshot) {
        sharedLatestSnapshot = snapshot;
        this.paused = snapshot.paused;
        btnPauseResume.setText(paused ? "RESUME" : "PAUSE");
        SHARED_HISTORY.record(snapshot);
        updateLandscapeHeaderTelemetry(snapshot);

        // Laptop unlocked & actively used -> return mobile screen to normal immediately.
        if (!snapshot.isLaptopLocked && snapshot.idleSeconds < 10.0) {
            manualSnoozeUntilMs = 0L;
            if (standbyClockVisible && !clockPreviewMode) {
                setStandbyClockVisible(false, null);
            }
        } else if (prefs.isStandbyClockEnabled() && System.currentTimeMillis() >= manualSnoozeUntilMs) {
            int mins = prefs.getClockTriggerMinutes();
            double thresholdSec = mins * 60.0;
            boolean shouldShow = (mins == 0)
                    ? (snapshot.isLaptopLocked || snapshot.idleSeconds >= 600.0)
                    : (snapshot.inactiveSeconds >= thresholdSec);
            if (shouldShow && !standbyClockVisible) {
                clockPreviewMode = false;
                String hint = snapshot.isLaptopLocked
                        ? "LAPTOP LOCKED · TAP TO PEEK"
                        : "LAPTOP STANDBY · TAP TO PEEK";
                setStandbyClockVisible(true, hint);
            }
        }

        Fragment active = fragments[activeTabIndex];
        if (active instanceof TelemetryObserver) {
            ((TelemetryObserver) active).onTelemetryUpdated(snapshot, SHARED_HISTORY);
        }
    }

    private void updateLandscapeHeaderTelemetry(TelemetryModel.Snapshot s) {
        if (tvLandNetRate != null) {
            double totalBps = s.downloadBps + s.uploadBps;
            if (totalBps >= 1024 * 1024) {
                tvLandNetRate.setText(String.format(Locale.US, "%.2f M/s", totalBps / (1024.0 * 1024.0)));
            } else if (totalBps >= 1024) {
                tvLandNetRate.setText(String.format(Locale.US, "%.2f K/s", totalBps / 1024.0));
            } else {
                tvLandNetRate.setText(String.format(Locale.US, "%.0f B/s", totalBps));
            }
        }
        if (tvLandBattery != null) {
            tvLandBattery.setText(TelemetryModel.formatNum(s.batteryPercent, "%", 0));
        }
    }

    private void setStandbyClockVisible(boolean visible, String hint) {
        if (standbyClockOverlay == null) {
            return;
        }
        standbyClockVisible = visible;
        if (visible) {
            refreshStandbyClockAppearance();
            if (tvClockStatusHint != null && hint != null) {
                tvClockStatusHint.setText(hint);
            }
            standbyClockOverlay.setVisibility(View.VISIBLE);
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
            );
        } else {
            standbyClockOverlay.setVisibility(View.GONE);
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    @Override
    public void refreshStandbyClockAppearance() {
        if (clockDigitalView == null || clockAnalogView == null) {
            return;
        }
        int color;
        try {
            color = Color.parseColor(prefs.getClockColorHex());
        } catch (IllegalArgumentException e) {
            color = Color.parseColor(PrefsStore.DEFAULT_CLOCK_COLOR);
        }
        boolean analog = PrefsStore.CLOCK_ANALOG.equals(prefs.getClockStyle());
        clockDigitalView.configure(color, prefs.isClock24Hour());
        clockAnalogView.setAccentColor(color);
        clockDigitalView.setVisibility(analog ? View.GONE : View.VISIBLE);
        clockAnalogView.setVisibility(analog ? View.VISIBLE : View.GONE);
    }

    @Override
    public void showStandbyClockPreview() {
        clockPreviewMode = true;
        setStandbyClockVisible(true, "CLOCK PREVIEW · TAP ANYWHERE TO EXIT");
    }

    @Override
    public void onBackendError(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    @Override
    public PrefsStore getPrefsStore() {
        return prefs;
    }

    @Override
    public CommandCenterClient getClient() {
        return client;
    }

    @Override
    public TelemetryModel.Snapshot getLatestSnapshot() {
        return sharedLatestSnapshot;
    }

    @Override
    public TelemetryModel.HistoryBuffer getHistoryBuffer() {
        return SHARED_HISTORY;
    }

    @Override
    public CommandCenterClient.ConnectionState getConnectionState() {
        return connectionState;
    }

    @Override
    public void applyKeepScreenOn(boolean keepOn) {
        if (keepOn) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
    }

    @Override
    public void navigateToOverview() {
        selectTab(0);
    }
}
