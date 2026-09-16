package org.n3ultra.audiosettings;
import android.content.*;
import android.service.quicksettings.*;
import android.widget.Toast;

public final class AudioTiles {
 static final java.util.Set<Base> LIVE=new java.util.concurrent.CopyOnWriteArraySet<>();
 static void refreshLive(){for(Base b:LIVE)b.update();}
 public static final Class<?>[] CLASSES={Audio.class,Usb.class,Gain.class,Mode.class,Tube.class,Filter.class,Output.class,Sleep.class};
 public abstract static class Base extends TileService {
  @Override public void onCreate(){super.onCreate();LIVE.add(this);}
  @Override public void onDestroy(){LIVE.remove(this);super.onDestroy();}
  abstract String key();
  String title(){return key().equals("usb_dac")?"USB DAC":key().equals("audio")?"Audio settings":key().equals("sleep")?"Sleep timer":Defaults.title(key());}
  @Override public void onStartListening(){super.onStartListening();update();}
  void update(){Tile t=getQsTile();if(t==null)return;String k=key();if(k.equals("usb_dac")){t.setLabel("USB DAC");t.setSubtitle(UsbDac.label());t.setState(!UsbDac.available()||UsbDac.transitioning()?Tile.STATE_UNAVAILABLE:UsbDac.enabled()?Tile.STATE_ACTIVE:Tile.STATE_INACTIVE);t.setContentDescription("USB DAC, "+UsbDac.label());t.updateTile();return;}boolean tubeOff=k.equals("tube_a1_type")&&!ControlStore.value(this,"timbre_type").equals("timbre_tube");t.setLabel(title());t.setSubtitle(k.equals("audio")?ControlStore.label(this,"timbre_type")+" · "+ControlStore.label(this,"gain"):k.equals("sleep")?AudioControlService.sleepLabel(this):ControlStore.label(this,k));t.setState(ControlStore.busy||tubeOff?Tile.STATE_UNAVAILABLE:Tile.STATE_ACTIVE);t.setContentDescription(t.getLabel()+", "+t.getSubtitle());t.updateTile();}
  void open(){Intent i=new Intent(this,AudioSettingsActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP).putExtra("control",key());startActivityAndCollapse(i);}
  @Override public void onClick(){super.onClick();unlockAndRun(()->{String k=key();if(ControlStore.busy)return;if(k.equals("usb_dac")){if(UsbDac.available())startActivityAndCollapse(UsbDac.intent(this));return;}if(k.equals("audio")||k.equals("sleep")||k.equals("bal_po_lo_switch")){open();return;}if(k.equals("tube_a1_type")&&!ControlStore.value(this,"timbre_type").equals("timbre_tube"))return;String[] values=Defaults.values(k);String old=ControlStore.value(this,k);int pos=0;for(int n=0;n<values.length;n++)if(values[n].equals(old))pos=n;ControlStore.apply(this,k,values[(pos+1)%values.length],error->{if(error!=null)Toast.makeText(this,error,Toast.LENGTH_LONG).show();update();});update();});}
 }
 public static class Usb extends Base {String key(){return "usb_dac";}}
 public static class Audio extends Base {String key(){return "audio";}}
 public static class Gain extends Base {String key(){return "gain";}}
 public static class Mode extends Base {String key(){return "timbre_type";}}
 public static class Tube extends Base {String key(){return "tube_a1_type";}}
 public static class Filter extends Base {String key(){return "digital_filter";}}
 public static class Output extends Base {String key(){return "bal_po_lo_switch";}}
 public static class Sleep extends Base {String key(){return "sleep";}}
}
