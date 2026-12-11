package com.laptop.commandcenter;

import com.laptop.commandcenter.data.TelemetryModel;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

/**
 * JVM unit tests verifying JSON parsing, null-to-N/A preservation, and HistoryBuffer capping.
 */
public class TelemetryModelTest {

    @Test
    public void testNullSensorsStayNullAndFormatAsNA() throws Exception {
        JSONObject cpu = new JSONObject()
                .put("name", "Intel Core i7-7700HQ")
                .put("utilization_percent", 24.5)
                .put("temperature_c", 52.0)
                .put("clock_mhz", 3100.0)
                .put("power_watts", JSONObject.NULL)
                .put("core_count", 4)
                .put("thread_count", 8)
                .put("per_thread_utilization", new JSONArray().put(20).put(30));

        JSONObject gpu = new JSONObject()
                .put("available", true)
                .put("name", "Quadro M2200")
                .put("utilization_percent", 10.0)
                .put("temperature_c", 43.0)
                .put("power_watts", JSONObject.NULL);

        JSONObject gaming = new JSONObject()
                .put("available", false)
                .put("current_fps", JSONObject.NULL)
                .put("status_reason", "PresentMon disabled");

        JSONObject cooling = new JSONObject()
                .put("available", true)
                .put("cpu_fan_rpm", 3034)
                .put("gpu_fan_rpm", 2858)
                .put("temperatures_c", new JSONObject()
                        .put("CPU Temperature", 53.0)
                        .put("Discrete Graphics Temperature", 44.0)
                        .put("Remote Temperature", 39.0)
                        .put("Local Temperature", 40.0)
                        .put("Battery Temperature", 25.0));

        JSONObject activity = new JSONObject()
                .put("state", "locked")
                .put("is_locked", true)
                .put("idle_seconds", 640.5)
                .put("locked_seconds", 610.0)
                .put("inactive_seconds", 640.5);

        JSONObject data = new JSONObject()
                .put("timestamp", 1234.5)
                .put("cpu", cpu)
                .put("gpu", gpu)
                .put("cooling", cooling)
                .put("gaming", gaming)
                .put("activity", activity);

        JSONObject envelope = new JSONObject()
                .put("interval_ms", 1000)
                .put("paused", false)
                .put("data", data);

        TelemetryModel.Snapshot snap = TelemetryModel.Snapshot.fromEnvelope(envelope);
        assertEquals("Intel Core i7-7700HQ", snap.cpuName);
        assertEquals(24.5, snap.cpuUtil, 0.01);
        assertNull(snap.cpuPowerW);
        assertNull(snap.gpuPowerW);
        assertFalse(snap.fpsAvailable);
        assertNull(snap.currentFps);
        assertEquals(Integer.valueOf(3034), snap.cpuFanRpm);
        assertEquals(53.0, snap.tempMap.get("CPU Temperature"), 0.01);
        assertEquals(25.0, snap.tempMap.get("Battery Temperature"), 0.01);
        assertEquals("locked", snap.activityState);
        assertTrue(snap.isLaptopLocked);
        assertEquals(640.5, snap.inactiveSeconds, 0.01);
        assertEquals("N/A", TelemetryModel.formatNum(snap.cpuPowerW, " W", 1));
        assertEquals("52°C", TelemetryModel.formatNum(snap.cpuTemp, "°C", 0));
    }

    @Test
    public void testHistoryBufferCapsAt60Samples() {
        TelemetryModel.HistoryBuffer buf = new TelemetryModel.HistoryBuffer();
        for (int i = 0; i < 75; i++) {
            TelemetryModel.Snapshot s = new TelemetryModel.Snapshot();
            s.cpuUtil = (double) i;
            buf.record(s);
        }
        assertEquals(60, buf.cpuUtil.size());
        assertEquals(15f, buf.cpuUtil.getFirst(), 0.01f);
        assertEquals(74f, buf.cpuUtil.getLast(), 0.01f);
    }
}
