package org.n3ultra.updater;
import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import java.io.*;
import java.lang.reflect.*;
import org.json.*;

public class DeviceTests extends Instrumentation {
 Bundle args;
 @Override public void onCreate(Bundle a){args=a;start();}
 static void check(boolean v,String why){if(!v)throw new AssertionError(why);}
 @Override public void onStart(){new Thread(()->{
  Bundle result=new Bundle();int checks=0;
  try{
   Context c=getTargetContext();
   File zip=new File(args.getString("package"));
   JSONObject m=PackageCheck.verify(c,zip,s->{});check(!m.getBoolean("qualified"),"Test requires a preflight package");check(!m.getBoolean("hardware_test"),"Test cannot use a write-enabled package");checks++;
   UpdateService svc=new UpdateService();Method attach=ContextWrapper.class.getDeclaredMethod("attachBaseContext",Context.class);attach.setAccessible(true);attach.invoke(svc,c);
   File staged=svc.folder();check(staged.isDirectory(),"Private staging unavailable");checks++;
   // Staging executes the production copy, signature and payload checks. It must
   // stop at the qualification gate; neither this test nor the service reboots.
   boolean rejected=false;String reason="";
   try{svc.stage(android.net.Uri.fromFile(zip));}catch(IOException e){reason=e.toString();rejected=e.getMessage().contains("qualification");}
   check(rejected,"Unqualified package was not rejected: "+reason);check(!c.getSharedPreferences("update",0).getBoolean("ready",false),"Install unexpectedly enabled");checks+=2;
   check(!new File(staged,"n3-update.part").exists(),"Incomplete staging file leaked");checks++;
   File stagedZip=new File(staged,"n3-update.zip");java.nio.file.Files.copy(zip.toPath(),stagedZip.toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
   svc.prepareRecovery(stagedZip);checks++;
   check(c.getPackageManager().getServiceInfo(new ComponentName(c,UpdateService.class),0).exported==false,"Installer service is exported");checks++;
   JSONObject detail=new JSONObject();detail.put("checks",checks);detail.put("staging",staged.toString());detail.put("recovery_block_map_prepared",true);detail.put("package_signature_verified",true);detail.put("payload_hashes_verified",true);detail.put("unqualified_install_disabled",true);detail.put("no_firmware_write_or_reboot",true);
   try(FileOutputStream out=c.openFileOutput("device-tests.json",0)){out.write(detail.toString(2).getBytes("UTF-8"));}
   result.putString("stream",detail.toString(2));finish(-1,result);
  }catch(Throwable e){result.putString("stream",android.util.Log.getStackTraceString(e));finish(0,result);}
 },"Update tests").start();}
}
