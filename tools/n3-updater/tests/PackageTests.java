package org.n3ultra.updater;
import android.app.Instrumentation;
import android.os.Bundle;
import java.io.*;
import java.util.zip.*;
import org.json.*;

/** Small malformed ZIPs exercise the production parser. No service or reboot. */
public class PackageTests extends Instrumentation {
 @Override public void onCreate(Bundle args){start();}
 static JSONObject payload(long bytes)throws Exception{return new JSONObject().put("bytes",bytes).put("sha256",new String(new char[64]).replace('\0','a'));}
 static JSONObject manifest(String kind,boolean internal)throws Exception{
  JSONObject payloads=new JSONObject().put("system.img",payload(1610612736L)).put("boot.img",payload(67108864L));
  if(kind.equals("restore"))payloads.put("userdata.sparse",payload(835092));
  return new JSONObject().put("schema",1).put("device","N3Ultra").put("kind",kind).put("version","1.40.0").put("internal_staging",internal).put("payloads",payloads);
 }
 void rejected(JSONObject m,boolean extra,String expected)throws Exception{
  File file=new File(getTargetContext().getCacheDir(),"invalid-firmware.zip");
  try {
   try(ZipOutputStream zip=new ZipOutputStream(new FileOutputStream(file))){
    zip.putNextEntry(new ZipEntry("installer/manifest.json"));zip.write(m.toString().getBytes("UTF-8"));zip.closeEntry();
    for(String n:new String[]{"system.img","boot.img","META-INF/com/google/android/update-binary","META-INF/com/android/metadata","META-INF/com/android/otacert"}){zip.putNextEntry(new ZipEntry(n));zip.closeEntry();}
    if(m.getJSONObject("payloads").has("userdata.sparse")){zip.putNextEntry(new ZipEntry("userdata.sparse"));zip.closeEntry();}
    if(extra){zip.putNextEntry(new ZipEntry("unexpected.bin"));zip.closeEntry();}
   }
   try{PackageCheck.inspect(file,s->{});throw new AssertionError("Invalid ZIP accepted");}
   catch(IOException e){if(!e.getMessage().contains(expected))throw new AssertionError(e);}
  }finally{file.delete();}
 }
 @Override public void onStart(){new Thread(()->{
  Bundle result=new Bundle();
  try {
   rejected(manifest("restore",false),false,"requires recovery");
   JSONObject m=manifest("restore",true);m.getJSONObject("payloads").remove("userdata.sparse");rejected(m,false,"Unexpected firmware payloads");
   m=manifest("restore",true);m.getJSONObject("payloads").put("userdata.sparse",payload(16777217));rejected(m,false,"Invalid partition payload");
   m=manifest("restore",true);m.getJSONObject("payloads").put("userdata.sparse",payload(0));rejected(m,false,"Invalid partition payload");
   rejected(manifest("restore",true),true,"Unexpected ZIP content");
   rejected(manifest("first-install",true),false,"First-install ZIPs");
   m=manifest("update",false);m.remove("internal_staging");rejected(m,false,"Wrong payload length");
   rejected(manifest("restore",true),false,"Wrong payload length");
   result.putString("stream","8 production-parser checks passed; no firmware write or reboot.");finish(-1,result);
  }catch(Throwable e){result.putString("stream",android.util.Log.getStackTraceString(e));finish(0,result);}
 },"Firmware parser tests").start();}
}
