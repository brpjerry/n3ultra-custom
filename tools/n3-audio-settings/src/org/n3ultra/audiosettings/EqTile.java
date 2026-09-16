package org.n3ultra.audiosettings;
import android.content.*;
import android.os.*;
import android.service.quicksettings.*;
import android.widget.Toast;
import java.util.concurrent.*;

public class EqTile extends TileService {
    static final ExecutorService IO = Executors.newSingleThreadExecutor();
    final Handler main = new Handler(Looper.getMainLooper());
    @Override public void onStartListening() { refresh(); }
    void refresh() { IO.execute(() -> {
        boolean available;
        try { available = EqBackend.status().getBoolean("available"); } catch (Exception e) { available = false; }
        final boolean ready = available;
        main.post(() -> {Tile tile = getQsTile();if(tile == null)return;tile.setLabel("Equalizer");tile.setState(!ready ? Tile.STATE_UNAVAILABLE : EqStore.bypass(this) ? Tile.STATE_INACTIVE : Tile.STATE_ACTIVE);tile.setSubtitle(!ready ? "Unavailable" : EqStore.bypass(this) ? "Bypassed" : "On");tile.updateTile();});
    }); }
    @Override public void onClick() { unlockAndRun(() -> IO.execute(() -> {try {EqStore.toggle(this);}catch(Exception e){main.post(() -> Toast.makeText(this,e.getMessage(),Toast.LENGTH_LONG).show());}refresh();})); }
}
