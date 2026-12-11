package com.laptop.commandcenter.ui;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Lightweight RecyclerView adapter for Windows processes in Task Manager.
 */
public class ProcessAdapter extends RecyclerView.Adapter<ProcessAdapter.ViewHolder> {

    public interface OnProcessClickListener {
        void onProcessClicked(TelemetryModel.ProcessItem item);
    }

    private final List<TelemetryModel.ProcessItem> items = new ArrayList<>();
    private final OnProcessClickListener listener;

    public ProcessAdapter(OnProcessClickListener listener) {
        this.listener = listener;
    }

    public void submitList(List<TelemetryModel.ProcessItem> updated) {
        items.clear();
        if (updated != null) {
            items.addAll(updated);
        }
        notifyDataSetChanged();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View view = LayoutInflater.from(parent.getContext()).inflate(R.layout.item_process, parent, false);
        return new ViewHolder(view);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder h, int position) {
        TelemetryModel.ProcessItem item = items.get(position);
        h.tvAppName.setText(item.appName);
        h.tvProtected.setVisibility(item.isProtected ? View.VISIBLE : View.GONE);
        h.tvMeta.setText(String.format(Locale.US, "%s · PID %d · %s", item.processName, item.pid, item.status));
        h.tvCpuRam.setText(String.format(Locale.US, "CPU %.1f%% · %.0f MB", item.cpuPercent, item.memoryMb));
        if (item.gpuPercent == null) {
            h.tvGpu.setText("GPU N/A");
        } else {
            h.tvGpu.setText(String.format(Locale.US, "GPU %.1f%%", item.gpuPercent));
        }
        h.itemView.setOnClickListener(v -> listener.onProcessClicked(item));
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    static class ViewHolder extends RecyclerView.ViewHolder {
        final TextView tvAppName;
        final TextView tvProtected;
        final TextView tvMeta;
        final TextView tvCpuRam;
        final TextView tvGpu;

        ViewHolder(View itemView) {
            super(itemView);
            tvAppName = itemView.findViewById(R.id.tvProcAppName);
            tvProtected = itemView.findViewById(R.id.tvProcProtected);
            tvMeta = itemView.findViewById(R.id.tvProcMeta);
            tvCpuRam = itemView.findViewById(R.id.tvProcCpuRam);
            tvGpu = itemView.findViewById(R.id.tvProcGpu);
        }
    }
}
