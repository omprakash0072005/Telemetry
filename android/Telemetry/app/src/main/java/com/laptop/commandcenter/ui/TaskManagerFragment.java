package com.laptop.commandcenter.ui;

import android.app.AlertDialog;
import android.graphics.Color;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.laptop.commandcenter.R;
import com.laptop.commandcenter.data.TelemetryModel;
import com.laptop.commandcenter.net.CommandCenterClient;

import java.util.List;
import java.util.Locale;

/**
 * Remote Task Manager screen with search, sort, process detail inspection, and Phase 5 hook.
 */
public class TaskManagerFragment extends Fragment implements DashboardHost.TelemetryObserver {

    private EditText etSearch;
    private TextView sortCpu, sortMemory, sortName, tvProcessCount;
    private ProcessAdapter adapter;
    private String currentSort = "cpu";
    private String currentSearch = "";

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater, @Nullable ViewGroup container, @Nullable Bundle savedInstanceState) {
        View v = inflater.inflate(R.layout.fragment_tasks, container, false);
        etSearch = v.findViewById(R.id.etSearchProcess);
        sortCpu = v.findViewById(R.id.sortCpu);
        sortMemory = v.findViewById(R.id.sortMemory);
        sortName = v.findViewById(R.id.sortName);
        tvProcessCount = v.findViewById(R.id.tvProcessCount);
        Button btnRefresh = v.findViewById(R.id.btnRefreshTasks);

        RecyclerView rv = v.findViewById(R.id.rvProcesses);
        rv.setLayoutManager(new LinearLayoutManager(requireContext()));
        adapter = new ProcessAdapter(this::showProcessDetailDialog);
        rv.setAdapter(adapter);

        sortCpu.setOnClickListener(view -> setSort("cpu"));
        sortMemory.setOnClickListener(view -> setSort("memory"));
        sortName.setOnClickListener(view -> setSort("name"));
        btnRefresh.setOnClickListener(view -> loadProcesses());

        etSearch.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                currentSearch = s.toString();
                loadProcesses();
            }

            @Override
            public void afterTextChanged(Editable s) {}
        });

        updateSortPills();
        return v;
    }

    @Override
    public void onResume() {
        super.onResume();
        loadProcesses();
    }

    private void setSort(String sort) {
        currentSort = sort;
        updateSortPills();
        loadProcesses();
    }

    private void updateSortPills() {
        int active = Color.parseColor("#00E5FF");
        int muted = Color.parseColor("#94A3B8");
        sortCpu.setTextColor("cpu".equals(currentSort) ? active : muted);
        sortMemory.setTextColor("memory".equals(currentSort) ? active : muted);
        sortName.setTextColor("name".equals(currentSort) ? active : muted);
    }

    public void loadProcesses() {
        if (!(getActivity() instanceof DashboardHost)) {
            return;
        }
        DashboardHost host = (DashboardHost) getActivity();
        if (!host.getPrefsStore().hasAuthToken()) {
            tvProcessCount.setText("Not paired");
            return;
        }
        host.getClient().fetchProcesses(currentSearch, currentSort, new CommandCenterClient.ProcessListCallback() {
            @Override
            public void onSuccess(List<TelemetryModel.ProcessItem> items) {
                if (!isAdded()) return;
                adapter.submitList(items);
                tvProcessCount.setText(items.size() + " procs");
            }

            @Override
            public void onError(String message) {
                if (!isAdded()) return;
                tvProcessCount.setText("Error");
            }
        });
    }

    private void showProcessDetailDialog(TelemetryModel.ProcessItem item) {
        if (!(getActivity() instanceof DashboardHost)) return;
        DashboardHost host = (DashboardHost) getActivity();

        StringBuilder msg = new StringBuilder();
        msg.append("Process: ").append(item.processName).append("\n")
           .append("PID: ").append(item.pid).append("\n")
           .append("Status: ").append(item.status).append("\n")
           .append(String.format(Locale.US, "CPU: %.1f%%\nRAM: %.1f MB (%.1f%%)\n", item.cpuPercent, item.memoryMb, item.memoryPercent))
           .append("GPU: ").append(item.gpuPercent == null ? "N/A" : String.format(Locale.US, "%.1f%%", item.gpuPercent)).append("\n")
           .append("Protected: ").append(item.isProtected ? ("YES (" + item.protectionReason + ")") : "No");

        AlertDialog.Builder builder = new AlertDialog.Builder(requireContext())
                .setTitle(item.appName)
                .setMessage(msg.toString())
                .setNegativeButton("Close", null)
                .setNeutralButton("Refresh Detail", (d, w) ->
                        host.getClient().fetchProcessDetail(item.pid, new CommandCenterClient.ProcessDetailCallback() {
                            @Override
                            public void onSuccess(TelemetryModel.ProcessItem refreshed) {
                                if (isAdded()) {
                                    showProcessDetailDialog(refreshed);
                                }
                            }

                            @Override
                            public void onError(String err) {
                                if (isAdded()) {
                                    Toast.makeText(requireContext(), "Refresh failed: " + err, Toast.LENGTH_SHORT).show();
                                }
                            }
                        }));
        if (!item.isProtected) {
            builder.setPositiveButton("End Task", (d, w) -> confirmEndTask(host, item));
        }
        builder.show();
    }

    private void confirmEndTask(DashboardHost host, TelemetryModel.ProcessItem item) {
        new AlertDialog.Builder(requireContext())
                .setTitle("Confirm End Task")
                .setMessage(String.format(
                        Locale.US,
                        "Terminate %s (%s, PID %d)?\n\nAny unsaved work in this application will be lost.",
                        item.appName, item.processName, item.pid))
                .setNegativeButton("Cancel", null)
                .setNeutralButton("Force Kill", (d, w) -> executeEndTask(host, item.pid, true))
                .setPositiveButton("End Task", (d, w) -> executeEndTask(host, item.pid, false))
                .show();
    }

    private void executeEndTask(DashboardHost host, int pid, boolean force) {
        host.getClient().endTask(pid, force, new CommandCenterClient.CommandCallback() {
            @Override
            public void onSuccess(String message) {
                if (!isAdded()) return;
                Toast.makeText(requireContext(), message, Toast.LENGTH_SHORT).show();
                loadProcesses();
            }

            @Override
            public void onError(String message) {
                if (!isAdded()) return;
                Toast.makeText(requireContext(), message, Toast.LENGTH_LONG).show();
            }
        });
    }

    @Override
    public void onTelemetryUpdated(TelemetryModel.Snapshot snapshot, TelemetryModel.HistoryBuffer history) {
        // Process list is fetched on demand / tab focus to avoid excessive background overhead on 3 GB RAM device.
    }
}
