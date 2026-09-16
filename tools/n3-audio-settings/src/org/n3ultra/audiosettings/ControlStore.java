package org.n3ultra.audiosettings;
import android.content.*;
import android.os.*;
import android.provider.Settings;
import android.service.quicksettings.TileService;
import android.util.Log;
import java.util.*;
import java.util.concurrent.*;

public final class ControlStore {
 public static final ExecutorService IO=Executors.newSingleThreadExecutor();
 public static volatile boolean busy=false;
 public static final String PREFS="hardware";
 public interface Done {void finish(String error);}
 public static String prop(String key){try{return (String)Class.forName("android.os.SystemProperties").getMethod("get",String.class).invoke(null,"sys.audio.hw."+key);}catch(Exception e){return "";}}
 static void setProp(String key,String value)throws Exception{Class.forName("android.os.SystemProperties").getMethod("set",String.class,String.class).invoke(null,"sys.audio.hw."+key,value);}
 public static SharedPreferences prefs(Context c){return c.getSharedPreferences(PREFS,0);}
 public static String value(Context c,String key){String v=prop(key);if(!v.isEmpty())return v;return prefs(c).getString(key,Defaults.fallback(key));}
 public static String label(Context c,String key){String v=value(c,key);String[] values=Defaults.values(key),labels=Defaults.labels(key);for(int i=0;i<values.length;i++)if(values[i].equals(v))return labels[i];return v;}
 public static boolean valid(String key,String value){for(String v:Defaults.values(key))if(v.equals(value))return true;try{int n=Integer.parseInt(value);return key.equals("lrbalance")?n>=-10&&n<=10:key.equals("dsd_compensate")?n>=0&&n<=6:key.equals("max_volume")?n>=0&&n<=100:key.equals("idle_minutes")?Arrays.asList("0","5","10","15","30","60").contains(value):false;}catch(Exception e){return false;}}
 public static void apply(Context c,String key,String value,Done done){if(!valid(key,value)){if(done!=null)done.finish("Unsupported value");return;}busy=true;refreshTiles(c);IO.execute(()->{String error=null;try{write(c,key,value,true);}catch(Exception e){Log.e("N3Audio","Apply failed: "+key,e);error="Could not apply "+Defaults.title(key);}busy=false;refreshTiles(c);final String result=error;if(done!=null)new Handler(Looper.getMainLooper()).post(()->done.finish(result));});}
 static void write(Context c,String key,String value,boolean save)throws Exception{
  if(!key.equals("max_volume")&&!key.equals("idle_minutes")){
   setProp(key,value);
   if(key.equals("timbre_type")||key.equals("tube_a1_type"))Thread.sleep(5500);
   if(!prop(key).equals(value))throw new IllegalStateException("Property readback differs");
   Settings.Global.putString(c.getContentResolver(),"sys.audio.hw."+key,value);
  }
  if(save&&!prefs(c).edit().putString(key,value).commit())throw new IllegalStateException("Could not save setting");
  if(key.equals("max_volume"))Settings.System.putInt(c.getContentResolver(),"max_volume_value",Integer.parseInt(value));
  AudioControlService.enforceVolume(c);
  if(key.equals("idle_minutes"))c.startService(new Intent(c,AudioControlService.class).setAction("settings_changed"));
  Log.i("N3Audio","APPLIED "+key+"="+value);
 }
 public static void restore(Context c){IO.execute(()->{busy=true;for(String key:Defaults.KEYS){String v=prefs(c).getString(key,null);if(v!=null&&valid(key,v))try{write(c,key,v,false);}catch(Exception e){Log.e("N3Audio","Restore failed: "+key,e);}}busy=false;refreshTiles(c);});}
 public static void refreshTiles(Context c){new Handler(Looper.getMainLooper()).post(AudioTiles::refreshLive);for(Class<?> k:AudioTiles.CLASSES)TileService.requestListeningState(c,new ComponentName(c,k));}
}
