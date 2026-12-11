package com.laptop.commandcenter.ui;

import com.laptop.commandcenter.data.PrefsStore;
import com.laptop.commandcenter.data.TelemetryModel;
import com.laptop.commandcenter.net.CommandCenterClient;

/**
 * Clean bridge between MainActivity and the 6 navigation fragments.
 */
public interface DashboardHost {
    PrefsStore getPrefsStore();
    CommandCenterClient getClient();
    TelemetryModel.Snapshot getLatestSnapshot();
    TelemetryModel.HistoryBuffer getHistoryBuffer();
    CommandCenterClient.ConnectionState getConnectionState();
    void applyKeepScreenOn(boolean keepOn);
    void navigateToOverview();
    void showStandbyClockPreview();
    void refreshStandbyClockAppearance();

    interface TelemetryObserver {
        void onTelemetryUpdated(TelemetryModel.Snapshot snapshot, TelemetryModel.HistoryBuffer history);
    }
}
