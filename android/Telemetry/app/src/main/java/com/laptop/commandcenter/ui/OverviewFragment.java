package com.laptop.commandcenter.ui;

import android.graphics.Color;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ProgressBar;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;

import java.util.Locale;
import java.util.Map;

/**
 * Primary HUD overview supporting both existing portrait layout and 3-column tachometer landscape layout.
 */
public class OverviewFragment extends Fragment implements DashboardHost.TelemetryObserver {

    // Shared views
    private TextView tvCpuModel, tvCpuTemp, tvGpuModel, tvGpuTemp, tvRamUtil;
    private TextView tvFpsApp, tvFpsCurrent, tvFpsAvg, tvFrameTime, tvFpsLow;
    private ProgressBar pbRam;

    // Portrait-only views
    private TextView tvCpuUtil, tvCpuClockPower, tvGpuUtil, tvGpuDetails, tvRamDetail;
    private TextView tvFanCpu, tvFanGpu, tvChassisTemps;
    private ProgressBar pbCpu, pbGpu;

    // Landscape-only views
    private AnalogGaugeView gaugeCpu, gaugeGpu;
    private TextView tvCpuClockVal, tvCpuPowerVal;
    private TextView tvGpuVramVal, tvGpuCoreVal, tvGpuPowerVal;
    private TextView tvRamUsedTotal, tvRamAvail;
    private TextView tvCpuFanVal, tvGpuFanVal;
    private TextView tvThermalCpu, tvThermalGpu, tvThermalRemote, tvThermalLocal, tvThermalBattery;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_overview, container, false);

        // Shared bindings
        tvCpuModel = v.findViewById(R.id.tvCpuModel);
        tvCpuTemp = v.findViewById(R.id.tvCpuTemp);
        tvGpuModel = v.findViewById(R.id.tvGpuModel);
        tvGpuTemp = v.findViewById(R.id.tvGpuTemp);
        tvRamUtil = v.findViewById(R.id.tvRamUtil);
        pbRam = v.findViewById(R.id.pbRam);
        tvFpsApp = v.findViewById(R.id.tvFpsApp);
        tvFpsCurrent = v.findViewById(R.id.tvFpsCurrent);
        tvFpsAvg = v.findViewById(R.id.tvFpsAvg);
        tvFrameTime = v.findViewById(R.id.tvFrameTime);
        tvFpsLow = v.findViewById(R.id.tvFpsLow);

        // Portrait-specific bindings
        tvCpuUtil = v.findViewById(R.id.tvCpuUtil);
        tvCpuClockPower = v.findViewById(R.id.tvCpuClockPower);
        pbCpu = v.findViewById(R.id.pbCpu);
        tvGpuUtil = v.findViewById(R.id.tvGpuUtil);
        tvGpuDetails = v.findViewById(R.id.tvGpuDetails);
        pbGpu = v.findViewById(R.id.pbGpu);
        tvRamDetail = v.findViewById(R.id.tvRamDetail);
        tvFanCpu = v.findViewById(R.id.tvFanCpu);
        tvFanGpu = v.findViewById(R.id.tvFanGpu);
        tvChassisTemps = v.findViewById(R.id.tvChassisTemps);

        // Landscape-specific bindings
        gaugeCpu = v.findViewById(R.id.gaugeCpu);
        gaugeGpu = v.findViewById(R.id.gaugeGpu);
        tvCpuClockVal = v.findViewById(R.id.tvCpuClockVal);
        tvCpuPowerVal = v.findViewById(R.id.tvCpuPowerVal);
        tvGpuVramVal = v.findViewById(R.id.tvGpuVramVal);
        tvGpuCoreVal = v.findViewById(R.id.tvGpuCoreVal);
        tvGpuPowerVal = v.findViewById(R.id.tvGpuPowerVal);
        tvRamUsedTotal = v.findViewById(R.id.tvRamUsedTotal);
        tvRamAvail = v.findViewById(R.id.tvRamAvail);
        tvCpuFanVal = v.findViewById(R.id.tvCpuFanVal);
        tvGpuFanVal = v.findViewById(R.id.tvGpuFanVal);
        tvThermalCpu = v.findViewById(R.id.tvThermalCpu);
        tvThermalGpu = v.findViewById(R.id.tvThermalGpu);
        tvThermalRemote = v.findViewById(R.id.tvThermalRemote);
        tvThermalLocal = v.findViewById(R.id.tvThermalLocal);
        tvThermalBattery = v.findViewById(R.id.tvThermalBattery);

        if (gaugeCpu != null) {
            gaugeCpu.configure(Color.parseColor("#00E5FF"), "LOAD");
        }
        if (gaugeGpu != null) {
            gaugeGpu.configure(Color.parseColor("#F59E0B"), "UTIL");
        }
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
    public void onTelemetryUpdated(TelemetryModel.Snapshot s, TelemetryModel.HistoryBuffer history) {
        if (!isAdded() || s == null) {
            return;
        }
        if (gaugeCpu != null) {
            bindLandscape(s);
        } else {
            bindPortrait(s);
        }
    }

    private void bindPortrait(TelemetryModel.Snapshot s) {
        tvCpuModel.setText(s.cpuName + " (" + s.cpuCores + "C/" + s.cpuThreads + "T)");
        tvCpuUtil.setText(TelemetryModel.formatNum(s.cpuUtil, "%", 1));
        tvCpuTemp.setText("TEMP " + TelemetryModel.formatNum(s.cpuTemp, "°C", 0));
        String cpuClk = TelemetryModel.formatNum(s.cpuClockMhz, " MHz", 0);
        String cpuPwr = TelemetryModel.formatNum(s.cpuPowerW, " W", 1);
        tvCpuClockPower.setText("CLK " + cpuClk + " · PWR " + cpuPwr);
        pbCpu.setProgress(s.cpuUtil == null ? 0 : (int) Math.round(s.cpuUtil));

        tvGpuModel.setText(s.gpuAvailable ? (s.gpuName + " (Driver " + s.gpuDriver + ")") : "GPU Unavailable (N/A)");
        tvGpuUtil.setText(TelemetryModel.formatNum(s.gpuUtil, "%", 0));
        tvGpuTemp.setText("TEMP " + TelemetryModel.formatNum(s.gpuTemp, "°C", 0));
        String vram = (s.gpuVramUsedMb != null && s.gpuVramTotalMb != null)
                ? String.format(Locale.US, "%.0f/%.0f MB", s.gpuVramUsedMb, s.gpuVramTotalMb)
                : "N/A";
        String gpuClk = TelemetryModel.formatNum(s.gpuClockMhz, " MHz", 0);
        String gpuPwr = TelemetryModel.formatNum(s.gpuPowerW, " W", 1);
        tvGpuDetails.setText("VRAM " + vram + " · " + gpuClk + " · PWR " + gpuPwr);
        pbGpu.setProgress(s.gpuUtil == null ? 0 : (int) Math.round(s.gpuUtil));

        tvRamUtil.setText(String.format(Locale.US, "%.1f%%", s.ramUtilPercent));
        tvRamDetail.setText(String.format(Locale.US, "%.2f / %.2f GB (Avail %.2f)", s.ramUsedGb, s.ramTotalGb, s.ramAvailableGb));
        pbRam.setProgress((int) Math.round(s.ramUtilPercent));

        tvFanCpu.setText("CPU Fan: " + TelemetryModel.formatInt(s.cpuFanRpm, " RPM"));
        tvFanGpu.setText("GPU Fan: " + TelemetryModel.formatInt(s.gpuFanRpm, " RPM"));
        tvChassisTemps.setText(s.extraTemps.isEmpty() ? "Chassis: N/A" : TextUtils.join(" · ", s.extraTemps));

        if (s.fpsAvailable) {
            tvFpsApp.setText(s.fpsActiveApp != null ? s.fpsActiveApp : "Active");
            tvFpsCurrent.setText("FPS: " + TelemetryModel.formatNum(s.currentFps, "", 0));
            tvFpsAvg.setText("AVG: " + TelemetryModel.formatNum(s.avgFps, "", 0));
            tvFrameTime.setText("FT: " + TelemetryModel.formatNum(s.frameTimeMs, " ms", 1));
            tvFpsLow.setText("1%: " + TelemetryModel.formatNum(s.onePercentLowFps, "", 0));
        } else {
            tvFpsApp.setText(s.fpsStatusReason);
            tvFpsCurrent.setText("FPS: N/A");
            tvFpsAvg.setText("AVG: N/A");
            tvFrameTime.setText("FT: N/A");
            tvFpsLow.setText("1%: N/A");
        }
    }

    private void bindLandscape(TelemetryModel.Snapshot s) {
        // CPU column
        tvCpuTemp.setText("TEMP " + TelemetryModel.formatNum(s.cpuTemp, "°C", 0));
        gaugeCpu.setGaugeValue(s.cpuUtil, TelemetryModel.formatNum(s.cpuUtil, "%", 1));
        tvCpuModel.setText(s.cpuName + " (" + s.cpuCores + "C/" + s.cpuThreads + "T)");
        tvCpuClockVal.setText(TelemetryModel.formatNum(s.cpuClockMhz, " MHz", 0));
        tvCpuPowerVal.setText(s.cpuPowerW == null ? "PWR N/A" : TelemetryModel.formatNum(s.cpuPowerW, " W", 1));

        // GPU column
        tvGpuTemp.setText("TEMP " + TelemetryModel.formatNum(s.gpuTemp, "°C", 0));
        gaugeGpu.setGaugeValue(s.gpuUtil, TelemetryModel.formatNum(s.gpuUtil, "%", 0));
        tvGpuModel.setText(s.gpuAvailable ? (s.gpuName + " (Driver " + s.gpuDriver + ")") : "GPU Unavailable (N/A)");
        String vram = (s.gpuVramUsedMb != null && s.gpuVramTotalMb != null)
                ? String.format(Locale.US, "%.0f/%.0f", s.gpuVramUsedMb, s.gpuVramTotalMb)
                : "N/A";
        tvGpuVramVal.setText(vram);
        tvGpuCoreVal.setText(TelemetryModel.formatNum(s.gpuClockMhz, " MHz", 0));
        tvGpuPowerVal.setText(TelemetryModel.formatNum(s.gpuPowerW, " W", 1));

        // Center RAM
        tvRamUtil.setText(String.format(Locale.US, "%.1f%%", s.ramUtilPercent));
        pbRam.setProgress((int) Math.round(s.ramUtilPercent));
        tvRamUsedTotal.setText(String.format(Locale.US, "%.2f / %.2f GB", s.ramUsedGb, s.ramTotalGb));
        tvRamAvail.setText(String.format(Locale.US, "Avail %.2f GB", s.ramAvailableGb));

        // Center Cooling & Thermals
        tvCpuFanVal.setText(s.cpuFanRpm == null ? "N/A" : String.valueOf(s.cpuFanRpm));
        tvGpuFanVal.setText(s.gpuFanRpm == null ? "N/A" : String.valueOf(s.gpuFanRpm));
        tvThermalCpu.setText(findTemp(s, "cpu"));
        tvThermalGpu.setText(findTemp(s, "discrete", "graphics", "gpu"));
        tvThermalRemote.setText(findTemp(s, "remote"));
        tvThermalLocal.setText(findTemp(s, "local"));
        tvThermalBattery.setText(findTemp(s, "battery"));

        // Center Gaming
        if (s.fpsAvailable) {
            tvFpsApp.setText(s.fpsActiveApp != null ? s.fpsActiveApp : "Active");
            tvFpsCurrent.setText(TelemetryModel.formatNum(s.currentFps, "", 0));
            tvFpsAvg.setText(TelemetryModel.formatNum(s.avgFps, "", 0));
            tvFrameTime.setText(TelemetryModel.formatNum(s.frameTimeMs, " ms", 1));
            tvFpsLow.setText(TelemetryModel.formatNum(s.onePercentLowFps, "", 0));
        } else {
            tvFpsApp.setText(s.fpsStatusReason);
            tvFpsCurrent.setText("N/A");
            tvFpsAvg.setText("N/A");
            tvFrameTime.setText("N/A");
            tvFpsLow.setText("N/A");
        }
    }

    private static String findTemp(TelemetryModel.Snapshot s, String... keywords) {
        for (Map.Entry<String, Double> entry : s.tempMap.entrySet()) {
            String key = entry.getKey().toLowerCase(Locale.US);
            for (String kw : keywords) {
                if (key.contains(kw)) {
                    return String.format(Locale.US, "%.0f°C", entry.getValue());
                }
            }
        }
        return "N/A";
    }
}
