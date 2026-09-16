package org.n3ultra.updater;
import android.app.*;
import android.content.*;
import android.media.AudioManager;
import android.os.*;
import android.view.KeyEvent;
import java.io.*;
import java.lang.reflect.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.*;

/** Internal foreground service. No exported binder or command-execution interface. */
public final class UpdateService extends Service {
 static final AtomicBoolean active=new AtomicBoolean();
 static boolean busy(){return active.get();}
 static String property(String key){try{return (String)Class.forName("android.os.SystemProperties").getMethod("get",String.class).invoke(null,key);}catch(Exception e){return "";}}
 static String version(){String s=property("ro.n3rom.version");return s.isEmpty()?"Development build":s;}
 static void recoverStatus(Context context){
  SharedPreferences p=context.getSharedPreferences("update",0);
  if(busy())return;
  String result="";
  try{result=read(new File(context.createDeviceProtectedStorageContext().getFilesDir(),"last-install"),4096);}catch(Exception ignored){}
  String expected=p.getString("pending_manifest","");
  if(!expected.isEmpty()){
   p.edit().remove("pending_manifest").putBoolean("working",false).putBoolean("ready",false)
    .putString("last_result",result).putString("status",InstallResult.describe(expected,result)).commit();
  }else if(p.getBoolean("working",false)){
   p.edit().putBoolean("working",false).putBoolean("ready",false).putString("last_result",result)
    .putString("status","The previous operation was interrupted. Select the ZIP again to verify it.").commit();
  }else if(!result.equals(p.getString("last_result",""))){
   String status=InstallResult.describe("",result);
   if(status!=null)p.edit().putString("last_result",result).putString("status",status).commit();
  }
 }
 SharedPreferences prefs(){return getSharedPreferences("update",0);}
 void status(String text){prefs().edit().putString("status",text).commit();}
 @Override public IBinder onBind(Intent intent){return null;}
 @Override public int onStartCommand(Intent intent,int flags,int id){
  if(intent==null){stopSelf(id);return START_NOT_STICKY;}
  if(!active.compareAndSet(false,true))return START_NOT_STICKY;
  NotificationManager nm=getSystemService(NotificationManager.class);NotificationChannel ch=new NotificationChannel("update","System update",NotificationManager.IMPORTANCE_LOW);ch.setSound(null,null);ch.enableVibration(false);nm.createNotificationChannel(ch);
  prefs().edit().putBoolean("working",true).commit();
  startForeground(1,new Notification.Builder(this,"update").setSmallIcon(android.R.drawable.stat_sys_download).setContentTitle("System update").setContentText("Checking update package").setOngoing(true).build());
  new Thread(()->{
   PowerManager.WakeLock lock=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"N3:Update");lock.acquire(30*60*1000L);
   try{
    if("stage".equals(intent.getAction()))stage(intent.getData());
    else if("install".equals(intent.getAction()))install();
    else throw new IOException("Unknown update request");
   }catch(Exception e){prefs().edit().putBoolean("ready",false).remove("pending_manifest").commit();status("Update not installed: "+(e.getMessage()==null?e.getClass().getSimpleName():e.getMessage()));}
   finally{prefs().edit().putBoolean("working",false).commit();if(lock.isHeld())lock.release();active.set(false);stopForeground(true);stopSelf();}
  },"N3 update").start();return START_NOT_STICKY;
 }
 static String read(File f,int max)throws Exception{try(InputStream in=new FileInputStream(f);ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>max)throw new IOException("File is too large");out.write(b,0,n);}return out.toString("UTF-8");}}
 File folder()throws Exception{File dir=new File("/data/ota_package");if(!dir.isDirectory())throw new IOException("Recovery staging is unavailable");return dir;}
 void prepareRecovery(File zip)throws Exception{
  if(!property("ro.crypto.state").equals("unencrypted"))throw new IOException("Unsupported encrypted storage. Use the microSD recovery installation instead.");
  status("Preparing recovery access…");
  if(getSystemService("recovery")==null)throw new IOException("The privileged recovery service is unavailable");
  try{RecoverySystem.class.getMethod("processPackage",Context.class,File.class,RecoverySystem.ProgressListener.class).invoke(null,this,zip,null);}catch(InvocationTargetException e){throw new IOException("Recovery preparation failed: "+e.getCause(),e.getCause());}
 }
 void stage(android.net.Uri uri)throws Exception{
  prefs().edit().putBoolean("ready",false).remove("staged").remove("kind").commit();if(uri==null)throw new IOException("No ZIP selected");
  File dir=folder(),part=new File(dir,"n3-update.part"),target=new File(dir,"n3-update.zip");
  if(part.exists()&&!part.delete())throw new IOException("Cannot clear incomplete download");
  try{
   status("Copying update to internal storage…");long total=0;
   try(InputStream in=getContentResolver().openInputStream(uri);FileOutputStream out=new FileOutputStream(part)){
    if(in==null)throw new IOException("Cannot open ZIP");byte[] b=new byte[1024*1024];int n;
    while((n=in.read(b))!=-1){total+=n;if(total>PackageCheck.MAX_ZIP)throw new IOException("ZIP exceeds the supported size");if(dir.getUsableSpace()<n+16*1024*1024L)throw new IOException("Free at least 1 GB of internal storage before updating");out.write(b,0,n);}out.getFD().sync();
   }
   JSONObject m=PackageCheck.verify(this,part,this::status);
   if(!m.getBoolean("qualified")&&!m.getBoolean("hardware_test"))throw new IOException("Package checks passed. This development package has not passed the stock-install qualification; installation is disabled.");
   if(!part.renameTo(target))throw new IOException("Cannot finish staging ZIP");
   String digest=PackageCheck.fileHash(target);
   String kind=m.getString("kind");boolean restore=kind.equals("restore");
   prefs().edit().putString("staged",target.getCanonicalPath()).putString("digest",digest).putString("kind",kind).putBoolean("experimental",!m.getBoolean("qualified")).putBoolean("ready",true).commit();
   status((m.getBoolean("qualified")?"Ready: ":"EXPERIMENTAL, not yet qualified: ")+(restore?"Stock firmware ":"Android ")+m.getString("version")+(restore?". Restoring erases apps, settings, and files in internal storage. The microSD card is preserved.":". Apps, files, and settings will be preserved."));
  }finally{part.delete();try{getContentResolver().releasePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(SecurityException ignored){}}
 }
 void install()throws Exception{
  if(!prefs().getBoolean("ready",false))throw new IOException("Choose and verify an update first");
  File zip=new File(folder(),"n3-update.zip");if(!zip.getCanonicalPath().equals(prefs().getString("staged","")))throw new IOException("The staged package path changed");
  BatteryManager bm=getSystemService(BatteryManager.class);if(bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)<50)throw new IOException("Charge to at least 50% before installing");
  JSONObject m=PackageCheck.verify(this,zip,this::status);
  if((!m.getBoolean("qualified")&&!m.getBoolean("hardware_test"))||!PackageCheck.fileHash(zip).equals(prefs().getString("digest","")))throw new IOException("The staged package changed; select it again");
  if(!property("ro.n3audio.silent_system").equals("true"))throw new IOException("Unsupported ROM baseline");
  prefs().edit().putBoolean("ready",false).commit();status("Restarting into recovery…");
  AudioManager am=getSystemService(AudioManager.class);am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_MEDIA_PAUSE));am.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP,KeyEvent.KEYCODE_MEDIA_PAUSE));
  prepareRecovery(zip);
  if(!prefs().edit().putString("pending_manifest",m.getString("_manifest_sha256")).commit())throw new IOException("Cannot record pending update");
  RecoverySystem.class.getMethod("installPackage",Context.class,File.class,boolean.class).invoke(null,this,zip,true);
  throw new IOException("Recovery did not restart the player");
 }
}
