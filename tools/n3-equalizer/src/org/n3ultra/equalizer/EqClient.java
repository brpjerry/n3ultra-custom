package org.n3ultra.equalizer;
import android.content.*;
import android.os.*;
import org.json.*;
import java.util.*;

/** Version 1 Messenger protocol. No AudioFlinger or storage privileges in this process. */
final class EqClient implements ServiceConnection {
    interface Callback {void complete(JSONObject value,String error);}
    final Context context;final Runnable connected;final Handler main=new Handler(Looper.getMainLooper());
    final Map<Integer,Callback> pending=new HashMap<>();Messenger remote;int serial;boolean bound,closed;
    final Messenger replies=new Messenger(new Handler(Looper.getMainLooper()){
        @Override public void handleMessage(Message m){EqClient.Callback callback=pending.remove(m.arg1);if(callback==null)return;
            try{if(m.what!=1)throw new Exception("Unsupported Equalizer backend version");JSONObject value=new JSONObject(m.getData().getString("json"));callback.complete(value,value.has("failure")?value.getString("failure"):null);}
            catch(Exception e){callback.complete(null,e.getMessage());}
        }
    });
    EqClient(Context c,Runnable ready){context=c;connected=ready;}
    void connect(){if(closed||bound)return;try{bound=context.bindService(new Intent().setClassName("org.n3ultra.audiosettings","org.n3ultra.audiosettings.EqService"),this,Context.BIND_AUTO_CREATE);if(!bound)main.postDelayed(this::connect,2000);}catch(Exception e){main.postDelayed(this::connect,2000);}}
    void call(JSONObject request,Callback callback){if(remote==null){callback.complete(null,"Equalizer backend disconnected. Reconnecting…");connect();return;}
        final int id=++serial;pending.put(id,callback);Message m=Message.obtain(null,1);m.arg1=id;m.replyTo=replies;Bundle b=new Bundle();b.putString("json",request.toString());m.setData(b);
        try{remote.send(m);}catch(Exception e){pending.remove(id);callback.complete(null,e.getMessage());return;}
        main.postDelayed(()->{Callback waiting=pending.remove(id);if(waiting!=null)waiting.complete(null,"Backend request timed out. Refresh before retrying a file operation.");},30000);
    }
    @Override public void onServiceConnected(ComponentName name,IBinder binder){remote=new Messenger(binder);connected.run();}
    void disconnected(){remote=null;List<Callback> callbacks=new ArrayList<>(pending.values());pending.clear();for(Callback c:callbacks)c.complete(null,"Backend disconnected. Refresh before retrying a file operation.");}
    @Override public void onServiceDisconnected(ComponentName name){disconnected();}
    @Override public void onBindingDied(ComponentName name){disconnected();if(bound)context.unbindService(this);bound=false;main.postDelayed(this::connect,1000);}
    @Override public void onNullBinding(ComponentName name){onBindingDied(name);}
    void close(){closed=true;main.removeCallbacksAndMessages(null);pending.clear();if(bound)context.unbindService(this);bound=false;remote=null;}
}
