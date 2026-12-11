package com.laptop.commandcenter.ui;

import android.app.AlertDialog;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.BuildConfig;
import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.PrefsStore;
import com.laptop.commandcenter.data.TelemetryModel;
import com.laptop.commandcenter.net.CommandCenterClient;
import com.laptop.commandcenter.net.LanDiscoveryClient;

/**
 * Connection setup, Wi-Fi UDP discovery, USB ADB mode, PIN pairing, and monitoring settings.
 */
public class SettingsFragment extends Fragment implements DashboardHost.TelemetryObserver {

    private RadioButton rbWifiMode, rbUsbMode, rb500, rb1000, rb2000;
    private RadioButton rbClockDigital, rbClockAnalog;
    private RadioButton rbColorGreen, rbColorCyan, rbColorAmber, rbColorRed, rbColorWhite;
    private RadioButton rbDelay10m, rbDelay5m, rbDelay1m, rbDelayInstant;
    private EditText etLaptopIp, etPort, etPairingPin;
    private TextView tvDiscoveryStatus, tvAuthStatus;
    private Button btnConnectToggle;
    private CheckBox cbAutoReconnect, cbKeepScreenOn, cbShowThreads, cbStandbyClockEnabled, cbClock24h;
    private LanDiscoveryClient discoveryClient;
    private boolean bindingUi = false;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_settings, container, false);
        discoveryClient = new LanDiscoveryClient();

        rbWifiMode = v.findViewById(R.id.rbWifiMode);
        rbUsbMode = v.findViewById(R.id.rbUsbMode);
        etLaptopIp = v.findViewById(R.id.etLaptopIp);
        etPort = v.findViewById(R.id.etPort);
        etPairingPin = v.findViewById(R.id.etPairingPin);
        tvDiscoveryStatus = v.findViewById(R.id.tvDiscoveryStatus);
        tvAuthStatus = v.findViewById(R.id.tvAuthStatus);
        btnConnectToggle = v.findViewById(R.id.btnConnectToggle);

        RadioGroup rgMode = v.findViewById(R.id.rgTransportMode);
        RadioGroup rgInterval = v.findViewById(R.id.rgInterval);
        rb500 = v.findViewById(R.id.rb500ms);
        rb1000 = v.findViewById(R.id.rb1000ms);
        rb2000 = v.findViewById(R.id.rb2000ms);

        cbAutoReconnect = v.findViewById(R.id.cbAutoReconnect);
        cbKeepScreenOn = v.findViewById(R.id.cbKeepScreenOn);
        cbShowThreads = v.findViewById(R.id.cbShowThreads);

        cbStandbyClockEnabled = v.findViewById(R.id.cbStandbyClockEnabled);
        cbClock24h = v.findViewById(R.id.cbClock24h);
        RadioGroup rgClockStyle = v.findViewById(R.id.rgClockStyle);
        rbClockDigital = v.findViewById(R.id.rbClockDigital);
        rbClockAnalog = v.findViewById(R.id.rbClockAnalog);

        RadioGroup rgClockColor = v.findViewById(R.id.rgClockColor);
        rbColorGreen = v.findViewById(R.id.rbColorGreen);
        rbColorCyan = v.findViewById(R.id.rbColorCyan);
        rbColorAmber = v.findViewById(R.id.rbColorAmber);
        rbColorRed = v.findViewById(R.id.rbColorRed);
        rbColorWhite = v.findViewById(R.id.rbColorWhite);

        RadioGroup rgClockDelay = v.findViewById(R.id.rgClockDelay);
        rbDelay10m = v.findViewById(R.id.rbDelay10m);
        rbDelay5m = v.findViewById(R.id.rbDelay5m);
        rbDelay1m = v.findViewById(R.id.rbDelay1m);
        rbDelayInstant = v.findViewById(R.id.rbDelayInstant);
        Button btnPreviewClock = v.findViewById(R.id.btnPreviewClock);

        Button btnDiscover = v.findViewById(R.id.btnDiscoverWifi);
        Button btnPair = v.findViewById(R.id.btnPairDevice);
        Button btnClearAuth = v.findViewById(R.id.btnClearAuth);

        loadPrefsToUi();

        rgMode.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingUi) return;
            DashboardHost host = getDashboardHost();
            if (host == null) return;
            PrefsStore p = host.getPrefsStore();
            saveHostAndPort(p);
            if (checkedId == R.id.rbUsbMode) {
                p.setConnectionMode(PrefsStore.MODE_USB);
                etLaptopIp.setEnabled(false);
                tvDiscoveryStatus.setText("USB ADB mode active -> endpoint 127.0.0.1:" + p.getPort());
            } else {
                p.setConnectionMode(PrefsStore.MODE_WIFI);
                etLaptopIp.setEnabled(true);
                tvDiscoveryStatus.setText("Wi-Fi LAN mode active -> endpoint " + p.getWifiHost() + ":" + p.getPort());
            }
            if (p.hasAuthToken()) {
                host.getClient().reconnect();
            }
        });

        btnDiscover.setOnClickListener(view -> runLanDiscovery());

        btnConnectToggle.setOnClickListener(view -> {
            DashboardHost host = getDashboardHost();
            if (host == null) return;
            saveHostAndPort(host.getPrefsStore());
            if (host.getConnectionState() == CommandCenterClient.ConnectionState.CONNECTED
                    || host.getConnectionState() == CommandCenterClient.ConnectionState.RECONNECTING) {
                host.getClient().disconnect();
            } else {
                if (!host.getPrefsStore().hasAuthToken()) {
                    Toast.makeText(requireContext(), "Enter the 6-digit PIN and tap PAIR first.", Toast.LENGTH_SHORT).show();
                    return;
                }
                host.getClient().connect();
            }
            refreshConnectionButton();
        });

        btnPair.setOnClickListener(view -> {
            DashboardHost host = getDashboardHost();
            if (host == null) return;
            saveHostAndPort(host.getPrefsStore());
            String pin = etPairingPin.getText().toString().trim();
            if (pin.length() < 4) {
                Toast.makeText(requireContext(), "Enter the 6-digit PIN shown on the laptop.", Toast.LENGTH_SHORT).show();
                return;
            }
            tvAuthStatus.setText("Pairing with " + host.getPrefsStore().getHttpBaseUrl() + " ...");
            host.getClient().pairWithPin(pin, new CommandCenterClient.PairCallback() {
                @Override
                public void onSuccess(String deviceId, String token) {
                    if (!isAdded()) return;
                    etPairingPin.setText("");
                    tvAuthStatus.setText("Status: Paired (Device ID " + deviceId + ")");
                    host.getClient().connect();
                    host.navigateToOverview();
                }

                @Override
                public void onError(String message) {
                    if (!isAdded()) return;
                    tvAuthStatus.setText("Pairing failed: " + message);
                }
            });
        });

        btnClearAuth.setOnClickListener(view -> {
            DashboardHost host = getDashboardHost();
            if (host == null) return;
            host.getClient().disconnect();
            host.getPrefsStore().clearAuthCredentials();
            tvAuthStatus.setText("Status: Not paired");
            refreshConnectionButton();
        });

        rgInterval.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingUi) return;
            DashboardHost host = getDashboardHost();
            if (host == null) return;
            int ms = 1000;
            if (checkedId == R.id.rb500ms) ms = 500;
            else if (checkedId == R.id.rb2000ms) ms = 2000;
            host.getPrefsStore().setIntervalMs(ms);
            host.getClient().sendWsAction("set_interval", ms);
        });

        cbAutoReconnect.setOnCheckedChangeListener((btn, checked) -> {
            if (!bindingUi && getDashboardHost() != null) getDashboardHost().getPrefsStore().setAutoReconnect(checked);
        });
        cbKeepScreenOn.setOnCheckedChangeListener((btn, checked) -> {
            if (!bindingUi && getDashboardHost() != null) {
                getDashboardHost().getPrefsStore().setKeepScreenOn(checked);
                getDashboardHost().applyKeepScreenOn(checked);
            }
        });
        cbShowThreads.setOnCheckedChangeListener((btn, checked) -> {
            if (!bindingUi && getDashboardHost() != null) getDashboardHost().getPrefsStore().setShowPerThreadBars(checked);
        });

        cbStandbyClockEnabled.setOnCheckedChangeListener((btn, checked) -> {
            if (!bindingUi && getDashboardHost() != null) getDashboardHost().getPrefsStore().setStandbyClockEnabled(checked);
        });
        cbClock24h.setOnCheckedChangeListener((btn, checked) -> {
            if (!bindingUi && getDashboardHost() != null) {
                getDashboardHost().getPrefsStore().setClock24Hour(checked);
                getDashboardHost().refreshStandbyClockAppearance();
            }
        });
        rgClockStyle.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingUi || getDashboardHost() == null) return;
            getDashboardHost().getPrefsStore().setClockStyle(
                    checkedId == R.id.rbClockAnalog ? PrefsStore.CLOCK_ANALOG : PrefsStore.CLOCK_DIGITAL);
            getDashboardHost().refreshStandbyClockAppearance();
        });
        rgClockColor.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingUi || getDashboardHost() == null) return;
            String hex = "#00FF66";
            if (checkedId == R.id.rbColorCyan) hex = "#00E5FF";
            else if (checkedId == R.id.rbColorAmber) hex = "#FFB300";
            else if (checkedId == R.id.rbColorRed) hex = "#FF3B30";
            else if (checkedId == R.id.rbColorWhite) hex = "#F8FAFC";
            getDashboardHost().getPrefsStore().setClockColorHex(hex);
            getDashboardHost().refreshStandbyClockAppearance();
        });
        rgClockDelay.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingUi || getDashboardHost() == null) return;
            int mins = 10;
            if (checkedId == R.id.rbDelay5m) mins = 5;
            else if (checkedId == R.id.rbDelay1m) mins = 1;
            else if (checkedId == R.id.rbDelayInstant) mins = 0;
            getDashboardHost().getPrefsStore().setClockTriggerMinutes(mins);
        });
        btnPreviewClock.setOnClickListener(view -> {
            if (getDashboardHost() != null) {
                getDashboardHost().showStandbyClockPreview();
            }
        });

        return v;
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        if (discoveryClient != null) {
            discoveryClient.shutdown();
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        refreshConnectionButton();
    }

    private void loadPrefsToUi() {
        DashboardHost host = getDashboardHost();
        if (host == null) return;
        PrefsStore p = host.getPrefsStore();
        bindingUi = true;
        boolean isUsb = PrefsStore.MODE_USB.equals(p.getConnectionMode());
        rbUsbMode.setChecked(isUsb);
        rbWifiMode.setChecked(!isUsb);
        etLaptopIp.setText(p.getWifiHost());
        etLaptopIp.setEnabled(!isUsb);
        etPort.setText(String.valueOf(p.getPort()));
        tvAuthStatus.setText(p.hasAuthToken() ? "Status: Paired & token saved" : "Status: Not paired");

        int ms = p.getIntervalMs();
        if (ms <= 500) rb500.setChecked(true);
        else if (ms >= 2000) rb2000.setChecked(true);
        else rb1000.setChecked(true);

        cbAutoReconnect.setChecked(p.isAutoReconnect());
        cbKeepScreenOn.setChecked(p.isKeepScreenOn());
        cbShowThreads.setChecked(p.isShowPerThreadBars());

        cbStandbyClockEnabled.setChecked(p.isStandbyClockEnabled());
        cbClock24h.setChecked(p.isClock24Hour());
        if (PrefsStore.CLOCK_ANALOG.equals(p.getClockStyle())) rbClockAnalog.setChecked(true);
        else rbClockDigital.setChecked(true);

        String colorHex = p.getClockColorHex();
        if ("#00E5FF".equalsIgnoreCase(colorHex)) rbColorCyan.setChecked(true);
        else if ("#FFB300".equalsIgnoreCase(colorHex)) rbColorAmber.setChecked(true);
        else if ("#FF3B30".equalsIgnoreCase(colorHex)) rbColorRed.setChecked(true);
        else if ("#F8FAFC".equalsIgnoreCase(colorHex)) rbColorWhite.setChecked(true);
        else rbColorGreen.setChecked(true);

        int mins = p.getClockTriggerMinutes();
        if (mins == 0) rbDelayInstant.setChecked(true);
        else if (mins == 1) rbDelay1m.setChecked(true);
        else if (mins == 5) rbDelay5m.setChecked(true);
        else rbDelay10m.setChecked(true);

        bindingUi = false;
        refreshConnectionButton();
    }

    private void saveHostAndPort(PrefsStore p) {
        if (rbWifiMode.isChecked()) {
            p.setWifiHost(etLaptopIp.getText().toString());
        }
        try {
            p.setPort(Integer.parseInt(etPort.getText().toString().trim()));
        } catch (NumberFormatException ignored) {
            p.setPort(BuildConfig.DEFAULT_PORT);
        }
    }

    private void runLanDiscovery() {
        tvDiscoveryStatus.setText("Scanning local Wi-Fi network...");
        discoveryClient.discover((hosts, error) -> {
            if (!isAdded()) return;
            if (hosts.isEmpty()) {
                tvDiscoveryStatus.setText(error != null ? ("Discovery error: " + error) : "No laptop found on Wi-Fi. Check firewall/discovery port.");
                return;
            }
            if (hosts.size() == 1) {
                applyDiscoveredHost(hosts.get(0));
                return;
            }
            String[] labels = new String[hosts.size()];
            for (int i = 0; i < hosts.size(); i++) {
                LanDiscoveryClient.DiscoveredHost h = hosts.get(i);
                labels[i] = h.ip + ":" + h.port + " (" + h.hostname + " · " + h.model + ")";
            }
            new AlertDialog.Builder(requireContext())
                    .setTitle("Select Laptop IP")
                    .setItems(labels, (d, idx) -> applyDiscoveredHost(hosts.get(idx)))
                    .show();
        });
    }

    private void applyDiscoveredHost(LanDiscoveryClient.DiscoveredHost found) {
        DashboardHost host = getDashboardHost();
        if (host == null) return;
        rbWifiMode.setChecked(true);
        etLaptopIp.setEnabled(true);
        etLaptopIp.setText(found.ip);
        etPort.setText(String.valueOf(found.port));
        host.getPrefsStore().setConnectionMode(PrefsStore.MODE_WIFI);
        host.getPrefsStore().setWifiHost(found.ip);
        host.getPrefsStore().setPort(found.port);
        tvDiscoveryStatus.setText("Found: " + found.model + " at " + found.ip + ":" + found.port);
    }

    private void refreshConnectionButton() {
        DashboardHost host = getDashboardHost();
        if (host == null || btnConnectToggle == null) return;
        CommandCenterClient.ConnectionState st = host.getConnectionState();
        boolean active = st == CommandCenterClient.ConnectionState.CONNECTED
                || st == CommandCenterClient.ConnectionState.RECONNECTING;
        btnConnectToggle.setText(active ? "DISCONNECT" : "CONNECT");
    }

    private DashboardHost getDashboardHost() {
        return getActivity() instanceof DashboardHost ? (DashboardHost) getActivity() : null;
    }

    @Override
    public void onTelemetryUpdated(TelemetryModel.Snapshot snapshot, TelemetryModel.HistoryBuffer history) {
        refreshConnectionButton();
    }
}
