package org.n3ultra.audiosettings;

import android.content.Context;
import android.content.Intent;

/** USB mode is deliberately temporary: never save it in hardware preferences. */
final class UsbDac {
 static void allowLock(boolean allow)throws Exception{Object service=Class.forName("android.app.ActivityTaskManager").getMethod("getService").invoke(null);Class.forName("android.app.IActivityTaskManager").getMethod("updateLockTaskPackages",int.class,String[].class).invoke(service,0,allow?new String[]{"org.n3ultra.audiosettings"}:new String[0]);}
 static boolean autoEnabled(Context c){return ControlStore.prefs(c).getBoolean("usb_dac_auto",false);}
 static void setAuto(Context c,boolean value){ControlStore.prefs(c).edit().putBoolean("usb_dac_auto",value).putBoolean("usb_auto_consumed",false).apply();c.startService(new Intent(c,AudioControlService.class).setAction("usb_auto_changed"));ControlStore.refreshTiles(c);}
 static void consumeConnection(Context c){ControlStore.prefs(c).edit().putBoolean("usb_auto_consumed",true).commit();}
 static Intent intent(Context c){return new Intent(c,UsbDacActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);}
 static void launch(Context c){c.startActivity(intent(c));}
 static boolean available(){return "1".equals(ControlStore.prop("usb_dac_available"));}
 static boolean enabled(){return "1".equals(ControlStore.prop("usb_dac"));}
 static String state(){String s=ControlStore.prop("usb_dac_status");if(enabled()&&(s.isEmpty()||s.equals("off")))return "starting";if(!enabled()&&(s.equals("playing")||s.equals("waiting")))return "stopping";return s;}
 static boolean transitioning(){String s=state();return s.equals("starting")||s.equals("stopping");}
 static String label(){
  if(!available())return "USB DAC support is not installed";
  switch(state()){
   case "starting":return "Starting…";
   case "stopping":return "Stopping…";
   case "waiting":return "Ready — select this player on your computer";
   case "playing":String input=ControlStore.prop("usb_dac_input").split("/")[0];return "Playing USB audio · "+input+" Hz input";
   case "unsupported":return "Unsupported audio — select PCM on your computer";
   case "error":return "USB DAC stopped after an error; try switching it on again";
   default:return "Listen to your computer through this player";
  }
 }
 static void setEnabled(Context c,boolean enabled){c.startService(new Intent(c,AudioControlService.class).setAction("usb_dac").putExtra("enabled",enabled));}
}
