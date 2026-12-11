package com.laptop.commandcenter.ui;

import android.graphics.Color;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;

import java.util.Locale;

/**
 * Network monitor displaying ping latency (separate from rendering latency), speeds, totals, and interfaces.
 */
public class NetworkFragment extends Fragment implements DashboardHost.TelemetryObserver {

    private TextView tvPing, tvPingTarget, tvDownload, tvUpload, tvTotalDl, tvTotalUl;
    private TelemetryLineChartView chartNetwork;
    private LinearLayout interfacesContainer;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_network, container, false);
        tvPing = v.findViewById(R.id.tvNetPing);
        tvPingTarget = v.findViewById(R.id.tvNetPingTarget);
        tvDownload = v.findViewById(R.id.tvNetDownload);
        tvUpload = v.findViewById(R.id.tvNetUpload);
        tvTotalDl = v.findViewById(R.id.tvNetTotalDl);
        tvTotalUl = v.findViewById(R.id.tvNetTotalUl);
        chartNetwork = v.findViewById(R.id.chartNetwork);
        interfacesContainer = v.findViewById(R.id.netInterfacesContainer);

        chartNetwork.configure(Color.parseColor("#00E5FF"), 0f, 100f, true, " KB/s");
        chartNetwork.setSecondaryColor(Color.parseColor("#2979FF"));
        return v;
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
        tvPing.setText(TelemetryModel.formatNum(s.pingLatencyMs, " ms", 1));
        tvPingTarget.setText("Target: " + (s.pingTarget != null ? s.pingTarget : "N/A")
                + " · Network Ping (separate from Game Frame Time)");

        tvDownload.setText("DL: " + TelemetryModel.formatBytesPerSec(s.downloadBps));
        tvUpload.setText("UL: " + TelemetryModel.formatBytesPerSec(s.uploadBps));
        tvTotalDl.setText("Total DL: " + TelemetryModel.formatTotalBytes(s.totalDownloadedBytes));
        tvTotalUl.setText("Total UL: " + TelemetryModel.formatTotalBytes(s.totalUploadedBytes));
        chartNetwork.setData(h.netDownKbps, h.netUpKbps);

        interfacesContainer.removeAllViews();
        for (TelemetryModel.NetInterface nif : s.interfaces) {
            TextView row = new TextView(requireContext());
            row.setPadding(0, 6, 0, 6);
            row.setTextSize(12f);
            row.setTextColor(nif.isUp ? Color.parseColor("#F1F5F9") : Color.parseColor("#64748B"));
            String speed = nif.speedMbps != null ? (nif.speedMbps + " Mbps") : "N/A";
            row.setText(String.format(
                    Locale.US,
                    "%s [%s] · %s · %s\n  DL %s | UL %s",
                    nif.name,
                    nif.isUp ? "UP" : "DOWN",
                    nif.ipv4,
                    speed,
                    TelemetryModel.formatBytesPerSec(nif.downloadBps),
                    TelemetryModel.formatBytesPerSec(nif.uploadBps)
            ));
            interfacesContainer.addView(row);
        }
    }
}
