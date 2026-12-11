package com.laptop.commandcenter.ui;

import android.graphics.Color;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Detailed performance charts for CPU, GPU, RAM, and per-thread utilization bars.
 */
public class PerformanceFragment extends Fragment implements DashboardHost.TelemetryObserver {

    private TelemetryLineChartView chartCpu, chartGpu, chartRam;
    private TextView tvCpuSummary, tvGpuSummary, tvGpuExtended, tvRamSummary;
    private LinearLayout threadBarsContainer;
    private final List<ProgressBar> threadBars = new ArrayList<>();
    private final List<TextView> threadLabels = new ArrayList<>();

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_performance, container, false);
        chartCpu = v.findViewById(R.id.chartCpu);
        chartGpu = v.findViewById(R.id.chartGpu);
        chartRam = v.findViewById(R.id.chartRam);

        tvCpuSummary = v.findViewById(R.id.tvPerfCpuSummary);
        tvGpuSummary = v.findViewById(R.id.tvPerfGpuSummary);
        tvGpuExtended = v.findViewById(R.id.tvPerfGpuExtended);
        tvRamSummary = v.findViewById(R.id.tvPerfRamSummary);
        threadBarsContainer = v.findViewById(R.id.threadBarsContainer);

        chartCpu.configure(Color.parseColor("#00E5FF"), 0f, 100f, false, "%");
        chartCpu.setSecondaryColor(Color.parseColor("#FFB300"));

        chartGpu.configure(Color.parseColor("#2979FF"), 0f, 100f, false, "%");
        chartGpu.setSecondaryColor(Color.parseColor("#FFB300"));

        chartRam.configure(Color.parseColor("#00E676"), 0f, 100f, false, "%");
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
        tvCpuSummary.setText(TelemetryModel.formatNum(s.cpuUtil, "%", 1) + " · " + TelemetryModel.formatNum(s.cpuTemp, "°C", 0));
        chartCpu.setData(h.cpuUtil, h.cpuTemp);

        tvGpuSummary.setText(TelemetryModel.formatNum(s.gpuUtil, "%", 0) + " · " + TelemetryModel.formatNum(s.gpuTemp, "°C", 0));
        chartGpu.setData(h.gpuUtil, h.gpuTemp);
        tvGpuExtended.setText(String.format(
                Locale.US,
                "Core: %s · Mem: %s · Hotspot: %s · VRAM: %s/%s MB",
                TelemetryModel.formatNum(s.gpuClockMhz, " MHz", 0),
                TelemetryModel.formatNum(s.gpuMemClockMhz, " MHz", 0),
                TelemetryModel.formatNum(s.gpuHotspotTemp, "°C", 1),
                TelemetryModel.formatNum(s.gpuVramUsedMb, "", 0),
                TelemetryModel.formatNum(s.gpuVramTotalMb, "", 0)
        ));

        tvRamSummary.setText(String.format(Locale.US, "%.1f%% (%.2f / %.2f GB)", s.ramUtilPercent, s.ramUsedGb, s.ramTotalGb));
        chartRam.setData(h.ramUtil, null);

        boolean showThreads = !(getActivity() instanceof DashboardHost)
                || ((DashboardHost) getActivity()).getPrefsStore().isShowPerThreadBars();
        threadBarsContainer.setVisibility(showThreads ? View.VISIBLE : View.GONE);
        if (showThreads) {
            updateThreadBars(s.perThreadUtil);
        }
    }

    private void updateThreadBars(List<Double> threads) {
        if (threadBars.size() != threads.size()) {
            threadBarsContainer.removeAllViews();
            threadBars.clear();
            threadLabels.clear();
            for (int i = 0; i < threads.size(); i++) {
                LinearLayout row = new LinearLayout(requireContext());
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setPadding(0, 4, 0, 4);

                TextView label = new TextView(requireContext());
                label.setWidth((int) (78 * getResources().getDisplayMetrics().density));
                label.setTextColor(Color.parseColor("#94A3B8"));
                label.setTextSize(11f);
                row.addView(label);

                ProgressBar bar = new ProgressBar(requireContext(), null, android.R.attr.progressBarStyleHorizontal);
                bar.setMax(100);
                bar.setProgressDrawable(requireContext().getDrawable(R.drawable.progress_hud_cyan));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, (int) (8 * getResources().getDisplayMetrics().density), 1f);
                lp.gravity = android.view.Gravity.CENTER_VERTICAL;
                row.addView(bar, lp);

                threadBarsContainer.addView(row);
                threadLabels.add(label);
                threadBars.add(bar);
            }
        }
        for (int i = 0; i < threads.size(); i++) {
            double pct = threads.get(i);
            threadLabels.get(i).setText(String.format(Locale.US, "T%d: %.0f%%", i, pct));
            threadBars.get(i).setProgress((int) Math.round(pct));
        }
    }
}
