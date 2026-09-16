package org.n3ultra.updater;
import android.app.*;
import android.os.*;
import android.content.*;
import android.widget.*;
import android.view.*;

public final class UpdateActivity extends Activity {
 TextView status;Button select,install;final Handler handler=new Handler();
 final Runnable refresh=new Runnable(){public void run(){
  android.content.SharedPreferences p=getSharedPreferences("update",0);
  status.setText(p.getString("status","Choose an update or stock-restore ZIP from internal storage or microSD. Keep at least 1 GB free internally."));
  install.setText("restore".equals(p.getString("kind",""))?"Restart and restore":"Restart and install");
  boolean busy=UpdateService.busy();select.setEnabled(!busy);install.setEnabled(!busy&&p.getBoolean("ready",false));handler.postDelayed(this,500);
 }};
 @Override public void onCreate(Bundle state){super.onCreate(state);UpdateService.recoverStatus(this);setTitle("System update");getWindow().getDecorView().setSoundEffectsEnabled(false);
  LinearLayout root=new LinearLayout(this);root.setOrientation(1);int pad=(int)(16*getResources().getDisplayMetrics().density);root.setPadding(pad,pad,pad,pad);
  TextView current=new TextView(this);current.setText("Installed: "+UpdateService.version());root.addView(current);
  status=new TextView(this);status.setPadding(0,pad,0,pad);root.addView(status);
  select=new Button(this);select.setText("Choose firmware ZIP");select.setSoundEffectsEnabled(false);root.addView(select);
  install=new Button(this);install.setText("Restart and install");install.setSoundEffectsEnabled(false);root.addView(install);
  select.setOnClickListener(v->{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("application/zip").addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,1);});
  install.setOnClickListener(v->startForegroundService(new Intent(this,UpdateService.class).setAction("install")));
  setContentView(root);
 }
 @Override public void onResume(){super.onResume();handler.post(refresh);}
 @Override public void onPause(){handler.removeCallbacks(refresh);super.onPause();}
 @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request==1&&result==RESULT_OK&&data!=null&&data.getData()!=null){
  try{getContentResolver().takePersistableUriPermission(data.getData(),Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(SecurityException e){android.widget.Toast.makeText(this,"Cannot retain access to that file. Choose a local ZIP.",android.widget.Toast.LENGTH_LONG).show();return;}
  startForegroundService(new Intent(this,UpdateService.class).setAction("stage").setData(data.getData()));
 }}
}
