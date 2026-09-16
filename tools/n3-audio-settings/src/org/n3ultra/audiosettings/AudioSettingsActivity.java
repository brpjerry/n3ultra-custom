package org.n3ultra.audiosettings;
import android.app.*;
import android.content.*;
import android.os.*;
import android.preference.*;
import android.view.*;
import android.widget.*;
import java.util.*;

public class AudioSettingsActivity extends PreferenceActivity {
 final Map<String,Preference> items=new LinkedHashMap<>();
 final Handler handler=new Handler();
 SwitchPreference usb;
 Preference status; String lastState="";
 final Runnable tick=new Runnable(){public void run(){refresh();handler.postDelayed(this,1000);}};
 @Override public void onCreate(Bundle state){super.onCreate(state);setTitle("Audio settings");BootReceiver.seedTiles(this);if(getActionBar()!=null)getActionBar().setDisplayHomeAsUpEnabled(true);startService(new Intent(this,AudioControlService.class));
  PreferenceScreen screen=getPreferenceManager().createPreferenceScreen(this);setPreferenceScreen(screen);
  status=new Preference(this);status.setTitle("N3 Ultra audio");status.setSelectable(false);screen.addPreference(status);
  EqService.request(this);Preference eq=new Preference(this);eq.setTitle("Equalizer");eq.setSummary("Preset library and shared or per-channel filters");eq.setOnPreferenceClickListener(p->{startActivity(new Intent(this,EqActivity.class));return true;});screen.addPreference(eq);
  usb=new SwitchPreference(this);usb.setTitle("Auto-start USB DAC");usb.setPersistent(false);usb.setOnPreferenceChangeListener((p,v)->{UsbDac.setAuto(this,(Boolean)v);refresh();return false;});screen.addPreference(usb);
  Preference openDac=new Preference(this);openDac.setTitle("Open USB DAC");openDac.setSummary("Use this player as your computer’s audio output");openDac.setOnPreferenceClickListener(p->{UsbDac.launch(this);return true;});screen.addPreference(openDac);
  Map<String,PreferenceCategory> groups=new LinkedHashMap<>();
  for(String key:Defaults.CHOICES){String group=Defaults.group(key);PreferenceCategory cat=groups.get(group);if(cat==null){cat=new PreferenceCategory(this);cat.setTitle(group);groups.put(group,cat);screen.addPreference(cat);}ListPreference p=new ListPreference(this);p.setKey(key);p.setPersistent(false);p.setTitle(Defaults.title(key));p.setDialogTitle(Defaults.title(key));p.setEntries(Defaults.labels(key));p.setEntryValues(Defaults.values(key));p.setOnPreferenceChangeListener((pref,v)->{choose(key,v.toString());return false;});cat.addPreference(p);items.put(key,p);}
  PreferenceCategory levels=new PreferenceCategory(this);levels.setTitle("Levels and timers");screen.addPreference(levels);
  addSlider(levels,"lrbalance","Channel balance",-10,10);
  addSlider(levels,"dsd_compensate","DSD gain compensation",0,6);
  addSlider(levels,"max_volume","Volume limit",0,100);
  ListPreference idle=new ListPreference(this);idle.setTitle("Power off when idle");idle.setDialogTitle("Power off when idle");idle.setPersistent(false);idle.setEntries(new String[]{"Never","5 minutes","10 minutes","15 minutes","30 minutes","60 minutes"});idle.setEntryValues(new String[]{"0","5","10","15","30","60"});idle.setOnPreferenceChangeListener((p,v)->{apply("idle_minutes",v.toString());return false;});levels.addPreference(idle);items.put("idle_minutes",idle);
  Preference sleep=new Preference(this);sleep.setTitle("Sleep timer");sleep.setOnPreferenceClickListener(p->{showSleep();return true;});levels.addPreference(sleep);items.put("sleep",sleep);
  Preference qs=new Preference(this);qs.setTitle("Quick Settings");qs.setSummary("USB DAC, audio, gain, output mode, tube sound, PCM filter, balanced output and sleep timer");qs.setOnPreferenceClickListener(p->{try{Class.forName("android.app.StatusBarManager").getMethod("expandSettingsPanel",String.class).invoke(getSystemService("statusbar"),new Object[]{null});}catch(Exception e){Toast.makeText(this,"Swipe down twice to open Quick Settings",Toast.LENGTH_SHORT).show();}return true;});screen.addPreference(qs);
 }
 void choose(String key,String value){if(key.equals("bal_po_lo_switch")&&value.equals("bal_lo")){new AlertDialog.Builder(this).setTitle("Use balanced line out?").setMessage("Line out is for an amplifier or active speakers. Disconnect headphones before switching.").setNegativeButton("Cancel",null).setPositiveButton("Use line out",(d,w)->apply(key,value)).show();}else apply(key,value);}
 void apply(String key,String value){ControlStore.apply(this,key,value,error->{if(error!=null)Toast.makeText(this,error,Toast.LENGTH_LONG).show();refresh();});refresh();}
 void addSlider(PreferenceCategory group,String key,String title,int min,int max){Preference p=new Preference(this);p.setTitle(title);p.setOnPreferenceClickListener(x->{LinearLayout box=new LinearLayout(this);box.setOrientation(1);box.setPadding(32,24,32,16);TextView label=new TextView(this);label.setTextSize(20);SeekBar bar=new SeekBar(this);bar.setMax(max-min);int old;try{old=Integer.parseInt(ControlStore.value(this,key));}catch(Exception e){old=key.equals("max_volume")?100:0;}bar.setProgress(Math.max(0,Math.min(max-min,old-min)));label.setText(format(key,bar.getProgress()+min));bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){public void onStartTrackingTouch(SeekBar s){}public void onStopTrackingTouch(SeekBar s){}public void onProgressChanged(SeekBar s,int v,boolean user){label.setText(format(key,v+min));}});box.addView(label);box.addView(bar);new AlertDialog.Builder(this).setTitle(title).setView(box).setNegativeButton("Cancel",null).setPositiveButton("Apply",(d,w)->apply(key,""+(bar.getProgress()+min))).show();return true;});group.addPreference(p);items.put(key,p);}
 String format(String k,int v){if(k.equals("lrbalance"))return v==0?"Centered":v<0?"Left "+(-v):"Right "+v;return k.equals("dsd_compensate")?"+"+v+" dB":v+"%";}
 void showChoice(String key){new AlertDialog.Builder(this).setTitle(Defaults.title(key)).setSingleChoiceItems(Defaults.labels(key),java.util.Arrays.asList(Defaults.values(key)).indexOf(ControlStore.value(this,key)),(d,n)->{d.dismiss();choose(key,Defaults.values(key)[n]);}).setNegativeButton("Cancel",null).show();}
 void showSleep(){new AlertDialog.Builder(this).setTitle("Power off after").setItems(new String[]{"Off","15 minutes","30 minutes","60 minutes","90 minutes","120 minutes"},(d,n)->{AudioControlService.sleep(this,new int[]{0,15,30,60,90,120}[n]);refresh();}).show();}
 String volumeStatus(){
  android.media.AudioManager am=(android.media.AudioManager)getSystemService(AUDIO_SERVICE);
  String value="Volume "+am.getStreamVolume(android.media.AudioManager.STREAM_MUSIC)+"/"+am.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC);
  try {
   String raw=(String)Class.forName("android.media.AudioSystem").getMethod("getParameters",String.class).invoke(null,"n3_onboard_volume");
   java.util.Map<String,String> values=new java.util.HashMap<>();
   for(String pair:raw.split(";")){String[] item=pair.split("=",2);if(item.length==2)values.put(item[0],item[1]);}
   if("0".equals(values.get("n3_onboard_status"))&&"0".equals(values.get("n3_onboard_read_status"))) {
    int level=Math.round(Float.parseFloat(values.get("n3_onboard_hal"))*100);
    value+=" • Onboard hardware "+level+"/100";
   }
  }catch(Exception ignored){}
  return value;
 }
 void refresh(){if(status==null)return;String volume=volumeStatus();StringBuilder snapshot=new StringBuilder(Boolean.toString(ControlStore.busy));for(String k:Defaults.KEYS)snapshot.append("|").append(ControlStore.value(this,k));snapshot.append(volume).append(AudioControlService.sleepLabel(this)).append(UsbDac.label()).append(UsbDac.enabled()).append(UsbDac.autoEnabled(this));if(snapshot.toString().equals(lastState))return;lastState=snapshot.toString();usb.setChecked(UsbDac.autoEnabled(this));usb.setEnabled(UsbDac.available());usb.setSummary("Open USB DAC when connected to a computer");status.setSummary(ControlStore.busy?"Applying audio setting…":ControlStore.label(this,"timbre_type")+" • "+ControlStore.label(this,"gain")+" gain\n"+volume);for(Map.Entry<String,Preference> e:items.entrySet()){String k=e.getKey();Preference p=e.getValue();p.setEnabled(!ControlStore.busy);if(k.equals("tube_a1_type"))p.setEnabled(!ControlStore.busy&&ControlStore.value(this,"timbre_type").equals("timbre_tube"));if(k.equals("sleep")){p.setSummary(AudioControlService.sleepLabel(this));continue;}String val=ControlStore.value(this,k);if(p instanceof ListPreference)((ListPreference)p).setValue(val);if(k.equals("idle_minutes"))p.setSummary(val.equals("0")?"Never":val+" minutes with screen off and playback stopped");else if(k.equals("lrbalance")||k.equals("dsd_compensate")||k.equals("max_volume")){try{p.setSummary(format(k,Integer.parseInt(val)));}catch(Exception ignored){}}else p.setSummary(ControlStore.label(this,k));}}
 @Override public void onResume(){super.onResume();handler.post(tick);String key=getIntent().getStringExtra("control");if(key!=null){getIntent().removeExtra("control");handler.postDelayed(()->{if(key.equals("sleep"))showSleep();else if(items.get(key) instanceof ListPreference)showChoice(key);},300);}}
 @Override public void onPause(){handler.removeCallbacks(tick);super.onPause();}
 @Override public boolean onOptionsItemSelected(MenuItem i){if(i.getItemId()==android.R.id.home){finish();return true;}return super.onOptionsItemSelected(i);}
}
