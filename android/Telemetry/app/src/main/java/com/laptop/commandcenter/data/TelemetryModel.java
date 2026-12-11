package com.laptop.commandcenter.data;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Strongly typed telemetry models parsed strictly from backend JSON (preserving null -> N/A).
 */
public class TelemetryModel {

    public static Double optNullableDouble(JSONObject obj, String key) {
        if (obj == null || obj.isNull(key)) {
            return null;
        }
        return obj.optDouble(key);
    }

    public static Integer optNullableInt(JSONObject obj, String key) {
        if (obj == null || obj.isNull(key)) {
            return null;
        }
        return obj.optInt(key);
    }

    public static String formatNum(Double val, String suffix, int decimals) {
        if (val == null || Double.isNaN(val) || Double.isInfinite(val)) {
            return "N/A";
        }
        return String.format(Locale.US, "%." + decimals + "f%s", val, suffix);
    }

    public static String formatInt(Integer val, String suffix) {
        return val == null ? "N/A" : (val + suffix);
    }

    public static String formatBytesPerSec(double bps) {
        if (bps >= 1024 * 1024) {
            return String.format(Locale.US, "%.2f MB/s", bps / (1024.0 * 1024.0));
        }
        if (bps >= 1024) {
            return String.format(Locale.US, "%.1f KB/s", bps / 1024.0);
        }
        return String.format(Locale.US, "%.0f B/s", bps);
    }

    public static String formatTotalBytes(long bytes) {
        double gb = bytes / (1024.0 * 1024.0 * 1024.0);
        if (gb >= 1.0) {
            return String.format(Locale.US, "%.2f GB", gb);
        }
        double mb = bytes / (1024.0 * 1024.0);
        return String.format(Locale.US, "%.1f MB", mb);
    }

    public static class Snapshot {
        public double timestamp;
        public int intervalMs = 1000;
        public boolean paused = false;

        // CPU
        public String cpuName = "N/A";
        public Double cpuUtil;
        public Double cpuTemp;
        public Double cpuClockMhz;
        public Double cpuPowerW;
        public int cpuCores;
        public int cpuThreads;
        public final List<Double> perThreadUtil = new ArrayList<>();

        // GPU
        public boolean gpuAvailable;
        public String gpuName = "N/A";
        public Double gpuUtil;
        public Double gpuTemp;
        public Double gpuHotspotTemp;
        public Double gpuClockMhz;
        public Double gpuMemClockMhz;
        public Double gpuVramUsedMb;
        public Double gpuVramTotalMb;
        public Double gpuPowerW;
        public String gpuDriver = "N/A";

        // Memory
        public double ramTotalGb;
        public double ramUsedGb;
        public double ramAvailableGb;
        public double ramUtilPercent;

        // Cooling
        public boolean coolingAvailable;
        public Integer cpuFanRpm;
        public Integer gpuFanRpm;
        public final List<String> extraTemps = new ArrayList<>();
        public final Map<String, Double> tempMap = new LinkedHashMap<>();

        // Gaming
        public boolean fpsAvailable;
        public String fpsActiveApp;
        public Double currentFps;
        public Double avgFps;
        public Double frameTimeMs;
        public Double onePercentLowFps;
        public String fpsStatusReason = "N/A";

        // Network
        public String primaryInterface;
        public String pingTarget;
        public Double pingLatencyMs;
        public double downloadBps;
        public double uploadBps;
        public long totalDownloadedBytes;
        public long totalUploadedBytes;
        public final List<NetInterface> interfaces = new ArrayList<>();

        // System
        public String laptopModel = "N/A";
        public String manufacturer = "N/A";
        public String osCaption = "N/A";
        public String osVersion = "N/A";
        public Double batteryPercent;
        public String batteryStatus = "N/A";
        public long uptimeSeconds;
        public String powerMode = "N/A";
        public final List<StorageVolume> storage = new ArrayList<>();

        // Activity / Lock / Idle state
        public String activityState = "active";
        public boolean isLaptopLocked = false;
        public double idleSeconds = 0.0;
        public double lockedSeconds = 0.0;
        public double inactiveSeconds = 0.0;

        public static Snapshot fromEnvelope(JSONObject envelope) {
            Snapshot s = new Snapshot();
            s.intervalMs = envelope.optInt("interval_ms", 1000);
            s.paused = envelope.optBoolean("paused", false);
            JSONObject data = envelope.optJSONObject("data");
            if (data == null) {
                return s;
            }
            s.timestamp = data.optDouble("timestamp", 0);

            JSONObject cpu = data.optJSONObject("cpu");
            if (cpu != null) {
                s.cpuName = cpu.optString("name", "N/A");
                s.cpuUtil = optNullableDouble(cpu, "utilization_percent");
                s.cpuTemp = optNullableDouble(cpu, "temperature_c");
                s.cpuClockMhz = optNullableDouble(cpu, "clock_mhz");
                s.cpuPowerW = optNullableDouble(cpu, "power_watts");
                s.cpuCores = cpu.optInt("core_count", 0);
                s.cpuThreads = cpu.optInt("thread_count", 0);
                JSONArray threads = cpu.optJSONArray("per_thread_utilization");
                if (threads != null) {
                    for (int i = 0; i < threads.length(); i++) {
                        s.perThreadUtil.add(threads.optDouble(i, 0.0));
                    }
                }
            }

            JSONObject gpu = data.optJSONObject("gpu");
            if (gpu != null) {
                s.gpuAvailable = gpu.optBoolean("available", false);
                s.gpuName = gpu.isNull("name") ? "N/A" : gpu.optString("name", "N/A");
                s.gpuUtil = optNullableDouble(gpu, "utilization_percent");
                s.gpuTemp = optNullableDouble(gpu, "temperature_c");
                s.gpuHotspotTemp = optNullableDouble(gpu, "hotspot_temperature_c");
                s.gpuClockMhz = optNullableDouble(gpu, "clock_mhz");
                s.gpuMemClockMhz = optNullableDouble(gpu, "memory_clock_mhz");
                s.gpuVramUsedMb = optNullableDouble(gpu, "vram_used_mb");
                s.gpuVramTotalMb = optNullableDouble(gpu, "vram_total_mb");
                s.gpuPowerW = optNullableDouble(gpu, "power_watts");
                s.gpuDriver = gpu.isNull("driver_version") ? "N/A" : gpu.optString("driver_version", "N/A");
            }

            JSONObject mem = data.optJSONObject("memory");
            if (mem != null) {
                s.ramTotalGb = mem.optDouble("total_gb", 0);
                s.ramUsedGb = mem.optDouble("used_gb", 0);
                s.ramAvailableGb = mem.optDouble("available_gb", 0);
                s.ramUtilPercent = mem.optDouble("utilization_percent", 0);
            }

            JSONObject cool = data.optJSONObject("cooling");
            if (cool != null) {
                s.coolingAvailable = cool.optBoolean("available", false);
                s.cpuFanRpm = optNullableInt(cool, "cpu_fan_rpm");
                s.gpuFanRpm = optNullableInt(cool, "gpu_fan_rpm");
                JSONObject temps = cool.optJSONObject("temperatures_c");
                if (temps != null) {
                    JSONArray keys = temps.names();
                    if (keys != null) {
                        for (int i = 0; i < keys.length(); i++) {
                            String k = keys.optString(i);
                            double val = temps.optDouble(k);
                            s.tempMap.put(k, val);
                            s.extraTemps.add(k + ": " + String.format(Locale.US, "%.0f°C", val));
                        }
                    }
                }
            }

            JSONObject game = data.optJSONObject("gaming");
            if (game != null) {
                s.fpsAvailable = game.optBoolean("available", false);
                s.fpsActiveApp = game.isNull("active_process") ? null : game.optString("active_process");
                s.currentFps = optNullableDouble(game, "current_fps");
                s.avgFps = optNullableDouble(game, "avg_fps");
                s.frameTimeMs = optNullableDouble(game, "frame_time_ms");
                s.onePercentLowFps = optNullableDouble(game, "one_percent_low_fps");
                s.fpsStatusReason = game.optString("status_reason", "N/A");
            }

            JSONObject net = data.optJSONObject("network");
            if (net != null) {
                s.primaryInterface = net.isNull("primary_interface") ? null : net.optString("primary_interface");
                s.pingTarget = net.isNull("ping_target") ? null : net.optString("ping_target");
                s.pingLatencyMs = optNullableDouble(net, "ping_latency_ms");
                s.downloadBps = net.optDouble("download_bps", 0);
                s.uploadBps = net.optDouble("upload_bps", 0);
                s.totalDownloadedBytes = net.optLong("total_downloaded_bytes", 0);
                s.totalUploadedBytes = net.optLong("total_uploaded_bytes", 0);
                JSONArray ifs = net.optJSONArray("interfaces");
                if (ifs != null) {
                    for (int i = 0; i < ifs.length(); i++) {
                        JSONObject item = ifs.optJSONObject(i);
                        if (item != null) {
                            s.interfaces.add(NetInterface.fromJson(item));
                        }
                    }
                }
            }

            JSONObject sys = data.optJSONObject("system");
            if (sys != null) {
                s.laptopModel = sys.optString("laptop_model", "N/A");
                s.manufacturer = sys.optString("manufacturer", "N/A");
                s.osCaption = sys.optString("os_caption", "N/A");
                s.osVersion = sys.optString("os_version", "N/A");
                s.batteryPercent = optNullableDouble(sys, "battery_percent");
                s.batteryStatus = sys.optString("battery_charging_status", "N/A");
                s.uptimeSeconds = sys.optLong("uptime_seconds", 0);
                s.powerMode = sys.optString("power_mode", "N/A");
                JSONArray vols = sys.optJSONArray("storage");
                if (vols != null) {
                    for (int i = 0; i < vols.length(); i++) {
                        JSONObject v = vols.optJSONObject(i);
                        if (v != null) {
                            s.storage.add(StorageVolume.fromJson(v));
                        }
                    }
                }
            }

            JSONObject act = data.optJSONObject("activity");
            if (act != null) {
                s.activityState = act.optString("state", "active");
                s.isLaptopLocked = act.optBoolean("is_locked", false);
                s.idleSeconds = act.optDouble("idle_seconds", 0.0);
                s.lockedSeconds = act.optDouble("locked_seconds", 0.0);
                s.inactiveSeconds = act.optDouble("inactive_seconds", 0.0);
            }
            return s;
        }
    }

    public static class NetInterface {
        public String name;
        public boolean isUp;
        public Integer speedMbps;
        public String ipv4;
        public double downloadBps;
        public double uploadBps;
        public long totalDownloadedBytes;
        public long totalUploadedBytes;

        public static NetInterface fromJson(JSONObject obj) {
            NetInterface n = new NetInterface();
            n.name = obj.optString("name", "Interface");
            n.isUp = obj.optBoolean("is_up", false);
            n.speedMbps = optNullableInt(obj, "speed_mbps");
            JSONArray ips = obj.optJSONArray("ipv4_addresses");
            n.ipv4 = (ips != null && ips.length() > 0) ? ips.optString(0) : "No IPv4";
            n.downloadBps = obj.optDouble("download_bps", 0);
            n.uploadBps = obj.optDouble("upload_bps", 0);
            n.totalDownloadedBytes = obj.optLong("total_downloaded_bytes", 0);
            n.totalUploadedBytes = obj.optLong("total_uploaded_bytes", 0);
            return n;
        }
    }

    public static class StorageVolume {
        public String mountpoint;
        public String filesystem;
        public double totalGb;
        public double usedGb;
        public double freeGb;
        public double utilPercent;

        public static StorageVolume fromJson(JSONObject obj) {
            StorageVolume v = new StorageVolume();
            v.mountpoint = obj.optString("mountpoint", "");
            v.filesystem = obj.optString("filesystem", "");
            v.totalGb = obj.optDouble("total_gb", 0);
            v.usedGb = obj.optDouble("used_gb", 0);
            v.freeGb = obj.optDouble("free_gb", 0);
            v.utilPercent = obj.optDouble("utilization_percent", 0);
            return v;
        }
    }

    public static class ProcessItem {
        public int pid;
        public String appName;
        public String processName;
        public double cpuPercent;
        public double memoryMb;
        public double memoryPercent;
        public Double gpuPercent;
        public String status;
        public boolean isProtected;
        public String protectionReason;
        public String username;
        public String exePath;
        public Integer numThreads;

        public static ProcessItem fromJson(JSONObject obj) {
            ProcessItem p = new ProcessItem();
            p.pid = obj.optInt("pid", 0);
            p.appName = obj.optString("app_name", "Unknown");
            p.processName = obj.optString("process_name", "Unknown");
            p.cpuPercent = obj.optDouble("cpu_percent", 0);
            p.memoryMb = obj.optDouble("memory_mb", 0);
            p.memoryPercent = obj.optDouble("memory_percent", 0);
            p.gpuPercent = optNullableDouble(obj, "gpu_percent");
            p.status = obj.optString("status", "unknown");
            p.isProtected = obj.optBoolean("is_protected", false);
            p.protectionReason = obj.isNull("protection_reason") ? null : obj.optString("protection_reason");
            p.username = obj.isNull("username") ? null : obj.optString("username");
            p.exePath = obj.isNull("exe_path") ? null : obj.optString("exe_path");
            p.numThreads = optNullableInt(obj, "num_threads");
            return p;
        }
    }

    /**
     * Fixed-size ring buffer storing recent chart samples without dynamic growth.
     */
    public static class HistoryBuffer {
        private static final int MAX_POINTS = 60;
        public final LinkedList<Float> cpuUtil = new LinkedList<>();
        public final LinkedList<Float> cpuTemp = new LinkedList<>();
        public final LinkedList<Float> gpuUtil = new LinkedList<>();
        public final LinkedList<Float> gpuTemp = new LinkedList<>();
        public final LinkedList<Float> ramUtil = new LinkedList<>();
        public final LinkedList<Float> netDownKbps = new LinkedList<>();
        public final LinkedList<Float> netUpKbps = new LinkedList<>();

        public void record(Snapshot s) {
            push(cpuUtil, s.cpuUtil == null ? 0f : s.cpuUtil.floatValue());
            push(cpuTemp, s.cpuTemp == null ? 0f : s.cpuTemp.floatValue());
            push(gpuUtil, s.gpuUtil == null ? 0f : s.gpuUtil.floatValue());
            push(gpuTemp, s.gpuTemp == null ? 0f : s.gpuTemp.floatValue());
            push(ramUtil, (float) s.ramUtilPercent);
            push(netDownKbps, (float) (s.downloadBps / 1024.0));
            push(netUpKbps, (float) (s.uploadBps / 1024.0));
        }

        private static void push(LinkedList<Float> list, float value) {
            if (list.size() >= MAX_POINTS) {
                list.removeFirst();
            }
            list.addLast(value);
        }
    }
}
