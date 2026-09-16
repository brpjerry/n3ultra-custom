package org.n3ultra.updater.access;
import android.app.Instrumentation;
import android.content.*;
import android.os.*;
public class AccessTests extends Instrumentation {
 @Override public void onCreate(Bundle b){start();}
 @Override public void onStart(){Bundle r=new Bundle();boolean denied=false;
  try{getTargetContext().startService(new Intent("install").setComponent(new ComponentName("org.n3ultra.updater","org.n3ultra.updater.UpdateService")));}catch(SecurityException e){denied=true;}
  r.putString("stream",denied?"PASS: unrelated UID cannot start installer service":"FAIL: installer service accepted unrelated UID");finish(denied?-1:0,r);
 }
}
