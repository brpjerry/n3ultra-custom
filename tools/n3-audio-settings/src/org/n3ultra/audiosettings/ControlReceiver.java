package org.n3ultra.audiosettings;
import android.content.*;
/** Signature permission guards the explicit, whitelisted diagnostic endpoint. */
public class ControlReceiver extends BroadcastReceiver {
 @Override public void onReceive(Context c,Intent i){String k=i.getStringExtra("key"),v=i.getStringExtra("value");if(k==null||v==null)return;if(k.equals("usb_dac_recover")){UsbDac.consumeConnection(c);try{ControlStore.setProp("usb_dac","0");UsbDac.allowLock(false);}catch(Exception e){android.util.Log.e("N3Audio","DAC lock recovery",e);}return;}if(k.equals("usb_dac_auto")&&(v.equals("true")||v.equals("false"))){UsbDac.setAuto(c,Boolean.parseBoolean(v));return;}PendingResult result=goAsync();ControlStore.apply(c,k,v,error->result.finish());}
}
