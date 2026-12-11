package com.laptop.commandcenter.net;

import android.os.Handler;
import android.os.Looper;

import com.laptop.commandcenter.BuildConfig;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Discovers Laptop Command Center servers on the local Wi-Fi LAN using UDP broadcast.
 */
public class LanDiscoveryClient {

    public static final int DEFAULT_UDP_PORT = BuildConfig.DEFAULT_DISCOVERY_PORT;
    private static final byte[] DISCOVERY_PAYLOAD = "LCC_DISCOVER_V1".getBytes(StandardCharsets.UTF_8);

    public static class DiscoveredHost {
        public final String hostname;
        public final String model;
        public final String ip;
        public final int port;

        public DiscoveredHost(String hostname, String model, String ip, int port) {
            this.hostname = hostname;
            this.model = model;
            this.ip = ip;
            this.port = port;
        }
    }

    public interface Callback {
        void onResult(List<DiscoveredHost> hosts, String error);
    }

    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    public void discover(Callback callback) {
        executor.execute(() -> {
            List<DiscoveredHost> found = new ArrayList<>();
            Set<String> seenIps = new HashSet<>();
            try (DatagramSocket socket = new DatagramSocket()) {
                socket.setBroadcast(true);
                socket.setSoTimeout(1500);

                for (InetAddress target : collectBroadcastAddresses()) {
                    try {
                        DatagramPacket pkt = new DatagramPacket(
                                DISCOVERY_PAYLOAD, DISCOVERY_PAYLOAD.length, target, DEFAULT_UDP_PORT);
                        socket.send(pkt);
                    } catch (Exception ignored) {
                    }
                }

                long deadline = System.currentTimeMillis() + 1600;
                byte[] buf = new byte[2048];
                while (System.currentTimeMillis() < deadline) {
                    try {
                        DatagramPacket resp = new DatagramPacket(buf, buf.length);
                        socket.receive(resp);
                        String jsonStr = new String(resp.getData(), 0, resp.getLength(), StandardCharsets.UTF_8);
                        JSONObject obj = new JSONObject(jsonStr);
                        if (!"laptop_command_center".equals(obj.optString("service"))) {
                            continue;
                        }
                        String senderIp = resp.getAddress().getHostAddress();
                        String hostname = obj.optString("hostname", "Laptop");
                        String model = obj.optString("model", "Windows PC");
                        int port = obj.optInt("port", BuildConfig.DEFAULT_PORT);

                        if (seenIps.add(senderIp)) {
                            found.add(new DiscoveredHost(hostname, model, senderIp, port));
                        }
                        JSONArray ips = obj.optJSONArray("ips");
                        if (ips != null) {
                            for (int i = 0; i < ips.length(); i++) {
                                String extraIp = ips.optString(i);
                                if (!extraIp.isEmpty() && seenIps.add(extraIp)) {
                                    found.add(new DiscoveredHost(hostname, model, extraIp, port));
                                }
                            }
                        }
                    } catch (java.net.SocketTimeoutException timeout) {
                        break;
                    }
                }
                mainHandler.post(() -> callback.onResult(found, null));
            } catch (Exception e) {
                mainHandler.post(() -> callback.onResult(found, e.getMessage()));
            }
        });
    }

    private static List<InetAddress> collectBroadcastAddresses() {
        List<InetAddress> targets = new ArrayList<>();
        try {
            targets.add(InetAddress.getByName("255.255.255.255"));
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface iface = ifaces.nextElement();
                if (iface.isLoopback() || !iface.isUp()) {
                    continue;
                }
                for (InterfaceAddress addr : iface.getInterfaceAddresses()) {
                    InetAddress bcast = addr.getBroadcast();
                    if (bcast != null && !targets.contains(bcast)) {
                        targets.add(bcast);
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return targets;
    }

    public void shutdown() {
        executor.shutdownNow();
    }
}
