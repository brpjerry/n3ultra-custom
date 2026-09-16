package org.n3ultra.audiosettings;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.os.*;
import android.view.*;
import android.widget.*;

/** A separate, privileged lock-task root: Exit owns the complete DAC lifecycle. */
public final class UsbDacActivity extends Activity {
 static UsbDacActivity live;
 final Handler handler=new Handler();
 TextView stateText,detail,rate,volume;
 Button exit;
 boolean requested,closing,finished,locked;
 long started;
 final Runnable tick=new Runnable(){public void run(){refresh();if(!finished)handler.postDelayed(this,350);}};
 int dp(int value){return (int)(value*getResources().getDisplayMetrics().density+.5f);}
 TextView text(String value,int size,int color){TextView v=new TextView(this);v.setText(value);v.setTextSize(size);v.setTextColor(color);v.setGravity(Gravity.CENTER);return v;}
 void add(LinearLayout parent,View v,int height,int top){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,height<0?height:dp(height));p.topMargin=dp(top);parent.addView(v,p);}
 @Override public void onCreate(Bundle saved){super.onCreate(saved);live=this;setVolumeControlStream(AudioManager.STREAM_MUSIC);setShowWhenLocked(true);setTurnScreenOn(true);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
  LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setGravity(Gravity.CENTER_HORIZONTAL);root.setPadding(dp(24),dp(24),dp(24),dp(20));root.setBackgroundColor(Color.rgb(12,22,29));setContentView(root);
  TextView brand=text("CAYIN N3 ULTRA",12,Color.rgb(137,161,170));brand.setLetterSpacing(.16f);add(root,brand,32,0);
  LinearLayout center=new LinearLayout(this);center.setOrientation(LinearLayout.VERTICAL);center.setGravity(Gravity.CENTER);root.addView(center,new LinearLayout.LayoutParams(-1,0,1));
  ImageView icon=new ImageView(this);icon.setImageResource(R.drawable.ic_usb);icon.setColorFilter(Color.rgb(75,222,191));LinearLayout.LayoutParams ip=new LinearLayout.LayoutParams(dp(72),dp(72));ip.bottomMargin=dp(24);center.addView(icon,ip);
  TextView title=text("USB DAC",34,Color.WHITE);title.setTypeface(Typeface.DEFAULT,Typeface.BOLD);add(center,title,-2,0);
  stateText=text("Starting…",16,Color.rgb(75,222,191));add(center,stateText,-2,20);
  rate=text("",28,Color.WHITE);add(center,rate,48,10);
  detail=text("Select N3 Ultra USB DAC as your computer’s audio output.",16,Color.rgb(166,184,193));detail.setMaxLines(3);add(center,detail,-2,12);
  volume=text("",16,Color.rgb(204,216,223));add(root,volume,36,12);
  TextView hint=text("Use the dial to adjust volume",13,Color.rgb(137,161,170));add(root,hint,-2,0);
  exit=new Button(this);exit.setText("Exit USB DAC");exit.setAllCaps(false);exit.setTextSize(18);exit.setTextColor(Color.rgb(8,28,26));GradientDrawable shape=new GradientDrawable();shape.setColor(Color.rgb(75,222,191));shape.setCornerRadius(dp(14));exit.setBackground(shape);exit.setOnClickListener(v->leave());add(root,exit,56,24);
  UsbDac.consumeConnection(this);immersive();handler.post(tick);
 }
 void immersive(){getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_LAYOUT_STABLE);}
 @Override public void onResume(){super.onResume();immersive();if(!requested&&!closing)handler.postDelayed(this::begin,150);}
 void begin(){if(requested||closing||finished)return;
  try{boolean privileged=(Boolean)getApplicationInfo().getClass().getMethod("isPrivilegedApp").invoke(getApplicationInfo());if(!privileged)throw new IllegalStateException("USB DAC needs the updated ROM");UsbDac.allowLock(true);startLockTask();handler.postDelayed(()->confirmLock(20),100);}catch(Exception e){put(stateText,"USB DAC unavailable");put(detail,"Install the updated ROM to use dedicated USB DAC mode.");closing=true;requested=false;}
 }
 void confirmLock(int retries){if(closing||finished)return;locked=getSystemService(ActivityManager.class).getLockTaskModeState()==ActivityManager.LOCK_TASK_MODE_LOCKED;if(locked){requested=true;started=SystemClock.elapsedRealtime();UsbDac.setEnabled(this,true);}else if(retries>0)handler.postDelayed(()->confirmLock(retries-1),100);else {put(stateText,"USB DAC unavailable");put(detail,"Could not start dedicated USB DAC mode.");closing=true;}}
 void leave(){if(finished)return;closing=true;UsbDac.consumeConnection(this);UsbDac.setEnabled(this,false);exit.setEnabled(false);exit.setText("Exiting…");if(!requested)finishMode();}
 void finishMode(){if(finished)return;finished=true;handler.removeCallbacks(tick);try{stopLockTask();}catch(Exception ignored){}try{UsbDac.allowLock(false);}catch(Exception ignored){}locked=false;finishAndRemoveTask();}
 static void put(TextView view,String value){if(!value.contentEquals(view.getText()))view.setText(value);}
 void refresh(){if(finished)return;AudioManager a=getSystemService(AudioManager.class);put(volume,"Volume "+a.getStreamVolume(AudioManager.STREAM_MUSIC)+" / "+a.getStreamMaxVolume(AudioManager.STREAM_MUSIC));
  if(!requested)return;String s=UsbDac.state();
  if(closing){put(stateText,"Stopping USB DAC…");if(!UsbDac.enabled()&&(s.equals("off")||s.equals("error")||s.isEmpty()))finishMode();return;}
  if(!UsbDac.enabled()&&(s.equals("error")||SystemClock.elapsedRealtime()-started>5000)){if(s.equals("error"))Toast.makeText(this,"USB DAC stopped after an error",Toast.LENGTH_LONG).show();leave();return;}
  put(stateText,s.equals("playing")?"Playing":s.equals("unsupported")?"PCM audio required":s.equals("waiting")?"Ready":"Starting…");
  String input=ControlStore.prop("usb_dac_input").split("/")[0];String hz="";try{hz=String.format(java.util.Locale.US,"%.1f kHz input",Integer.parseInt(input)/1000.0);}catch(Exception ignored){}put(rate,s.equals("playing")?hz:"");
  put(detail,s.equals("playing")?"USB audio · Stereo PCM":s.equals("unsupported")?"Select PCM output on your computer.":"Select N3 Ultra USB DAC as your computer’s audio output.");
 }
 @Override public void onBackPressed(){/* Only the explicit Exit button ends the session. */}
 @Override public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(focus)immersive();}
 @Override public void onDestroy(){handler.removeCallbacks(tick);if(live==this)live=null;if(requested&&!isChangingConfigurations())UsbDac.setEnabled(this,false);if(locked){try{stopLockTask();}catch(Exception ignored){}try{UsbDac.allowLock(false);}catch(Exception ignored){}}super.onDestroy();}
}
