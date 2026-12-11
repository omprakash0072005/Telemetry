package com.laptop.commandcenter.ui;

import android.app.AlertDialog;
import android.graphics.Color;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;
import com.laptop.commandcenter.net.CommandCenterClient;

import java.util.Locale;

/**
 * Displays laptop hardware inventory, storage volumes, battery status, power plan, uptime, and remote power controls.
 */
public class SystemFragment extends Fragment implements DashboardHost.TelemetryObserver {

    private TextView tvIdentity, tvPower;
    private LinearLayout storageContainer;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_system, container, false);
        tvIdentity = v.findViewById(R.id.tvSysIdentity);
        tvPower = v.findViewById(R.id.tvSysPower);
        storageContainer = v.findViewById(R.id.storageContainer);

        Button btnSleep = v.findViewById(R.id.btnSleepLaptop);
        Button btnRestart = v.findViewById(R.id.btnRestartLaptop);
        Button btnShutdown = v.findViewById(R.id.btnShutdownLaptop);
        btnSleep.setOnClickListener(view -> confirmPowerAction("sleep", 2, "Sleep Laptop",
                "Put the Windows laptop to sleep in 2 seconds? Monitoring will pause until the laptop wakes."));
        btnRestart.setOnClickListener(view -> confirmPowerAction("restart", 5, "Restart Laptop",
                "Restart the Windows laptop in 5 seconds? Unsaved work may be lost."));
        btnShutdown.setOnClickListener(view -> confirmPowerAction("shutdown", 5, "Shut Down Laptop",
                "Shut down the Windows laptop in 5 seconds? The monitoring connection will end."));
        return v;
    }

    private void confirmPowerAction(String action, int delaySeconds, String title, String message) {
        if (!(getActivity() instanceof DashboardHost)) return;
        DashboardHost host = (DashboardHost) getActivity();
        if (!host.getPrefsStore().hasAuthToken()) {
            Toast.makeText(requireContext(), "Pair with the laptop first.", Toast.LENGTH_SHORT).show();
            return;
        }
        new AlertDialog.Builder(requireContext())
                .setTitle(title)
                .setMessage(message)
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Confirm " + action.toUpperCase(Locale.US), (d, w) ->
                        host.getClient().sendPowerAction(action, delaySeconds, new CommandCenterClient.CommandCallback() {
                            @Override
                            public void onSuccess(String msg) {
                                if (isAdded()) {
                                    Toast.makeText(requireContext(), msg, Toast.LENGTH_LONG).show();
                                }
                            }

                            @Override
                            public void onError(String err) {
                                if (isAdded()) {
                                    Toast.makeText(requireContext(), err, Toast.LENGTH_LONG).show();
                                }
                            }
                        }))
                .show();
    }

    @Override
    public void onResume() {
        super.onResume();
        if (getActivity() instanceof DashboardHost) {
            DashboardHost host = (DashboardHost) getActivity();
            if (host.getLatestSnapshot() != null) {
                onTelemetryUpdated(host.getLatestSnapshot(), host.getHistoryBuffer());
            }
        }
    }

    @Override
    public void onTelemetryUpdated(TelemetryModel.Snapshot s, TelemetryModel.HistoryBuffer h) {
        if (!isAdded() || s == null) {
            return;
        }
        tvIdentity.setText(String.format(
                Locale.US,
                "Model: %s (%s)\nOS: %s (%s)\nCPU: %s (%dC / %dT)\nGPU: %s (Driver %s)\nRAM: %.2f GB",
                s.laptopModel, s.manufacturer,
                s.osCaption, s.osVersion,
                s.cpuName, s.cpuCores, s.cpuThreads,
                s.gpuName, s.gpuDriver,
                s.ramTotalGb
        ));

        tvPower.setText(String.format(
                Locale.US,
                "Battery: %s (%s)\nPower Plan: %s\nWindows Uptime: %s",
                TelemetryModel.formatNum(s.batteryPercent, "%", 0),
                s.batteryStatus,
                s.powerMode,
                formatUptime(s.uptimeSeconds)
        ));

        storageContainer.removeAllViews();
        float d = getResources().getDisplayMetrics().density;
        for (TelemetryModel.StorageVolume vol : s.storage) {
            TextView label = new TextView(requireContext());
            label.setPadding(0, (int) (8 * d), 0, (int) (3 * d));
            label.setTextColor(Color.parseColor("#F1F5F9"));
            label.setTextSize(12f);
            label.setText(String.format(
                    Locale.US,
                    "%s (%s) · %.1f / %.1f GB (%.1f%% · %.1f GB free)",
                    vol.mountpoint, vol.filesystem, vol.usedGb, vol.totalGb, vol.utilPercent, vol.freeGb
            ));
            storageContainer.addView(label);

            ProgressBar bar = new ProgressBar(requireContext(), null, android.R.attr.progressBarStyleHorizontal);
            bar.setMax(100);
            bar.setProgress((int) Math.round(vol.utilPercent));
            bar.setProgressDrawable(requireContext().getDrawable(R.drawable.progress_hud_cyan));
            storageContainer.addView(bar, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, (int) (6 * d)));
        }
    }

    private static String formatUptime(long totalSeconds) {
        long days = totalSeconds / 86400;
        long hours = (totalSeconds % 86400) / 3600;
        long mins = (totalSeconds % 3600) / 60;
        if (days > 0) {
            return String.format(Locale.US, "%dd %dh %dm", days, hours, mins);
        }
        return String.format(Locale.US, "%dh %dm", hours, mins);
    }
}
