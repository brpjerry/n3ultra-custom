package org.n3ultra.audiosettings;

import android.app.*;
import android.content.*;
import android.os.*;
import android.service.quicksettings.TileService;
import android.content.pm.PackageManager;
import org.json.JSONObject;

/** Replays persisted EQ after boot/audioserver restart; playback lives in AudioFlinger. */
public class EqService extends Service {
    public static final int VERSION=1;
    final Handler handler = new Handler(Looper.getMainLooper());
    IBinder lastBinder;
    String lastConfig = "";
    boolean inFlight, destroyed;
    static void request(Context c) { c.startService(new Intent(c, EqService.class)); }
    final Runnable poll = new Runnable() { public void run() {
        if(destroyed || inFlight)return;
        inFlight=true;
        EqTile.IO.execute(() -> {
            try {
                EqStore.observe(EqService.this);
                IBinder binder = EqBackend.service();
                String apo = EqStore.apo(EqService.this);
                boolean bypass = EqStore.bypass(EqService.this), headroom = EqStore.headroom(EqService.this);
                String key = apo + bypass + headroom;
                if (binder != lastBinder || !key.equals(lastConfig)) {
                    EqBackend.apply(apo, bypass, headroom);
                    lastBinder = binder; lastConfig = key;
                    TileService.requestListeningState(EqService.this, new ComponentName(EqService.this, EqTile.class));
                }
            } catch (Exception e) { lastBinder = null; EqStore.error="Audio restoration failed: "+e.getMessage(); }
            handler.post(() -> {inFlight=false;if(!destroyed)handler.postDelayed(poll,1000);});
        });
    }};
    @Override public int onStartCommand(Intent intent, int flags, int id) {
        handler.removeCallbacks(poll);handler.post(poll);return START_STICKY;
    }
    final Messenger endpoint=new Messenger(new Handler(Looper.getMainLooper()) {
        @Override public void handleMessage(Message message) {
            // The manifest protects binding. Verify the sending UID as well, even if a
            // permitted process passes its Messenger binder to an untrusted process.
            if(getPackageManager().checkSignatures(message.sendingUid,android.os.Process.myUid())!=PackageManager.SIGNATURE_MATCH)return;
            final Messenger reply=message.replyTo;final int id=message.arg1,version=message.what;
            final String payload=message.getData().getString("json","");
            if(reply==null)return;
            EqTile.IO.execute(() -> {
                JSONObject result;
                try {
                    if(version!=VERSION)throw new Exception("Unsupported Equalizer service version");
                    if(payload.length()>60000)throw new Exception("Request exceeds 60,000 characters");
                    result=EqStore.execute(EqService.this,new JSONObject(payload));
                }catch(Exception e){result=new JSONObject();try{result.put("failure",e.getMessage()==null?e.toString():e.getMessage());}catch(Exception ignored){}}
                Message response=Message.obtain(null,VERSION);response.arg1=id;Bundle bundle=new Bundle();bundle.putString("json",result.toString());response.setData(bundle);
                try{reply.send(response);}catch(RemoteException ignored){}
            });
        }
    });
    @Override public void onCreate(){super.onCreate();handler.post(poll);}
    @Override public IBinder onBind(Intent intent) { return endpoint.getBinder(); }
    @Override public void onDestroy() {destroyed=true;handler.removeCallbacksAndMessages(null);super.onDestroy();}
}
