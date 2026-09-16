package org.n3ultra.updater;

import android.content.Context;
import android.os.RecoverySystem;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;
import org.json.*;

/** Bounded package inspection. Recovery independently repeats destination checks. */
public final class PackageCheck {
 static final long MAX_ZIP=2100000000L;
 interface Progress {void status(String text);}
 static String hex(byte[] bytes){StringBuilder s=new StringBuilder();for(byte b:bytes)s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));return s.toString();}
 static String hash(InputStream in,long expected)throws Exception{
  if(expected<0||expected>1610612736L)throw new IOException("Unsupported payload size");
  MessageDigest h=MessageDigest.getInstance("SHA-256");byte[] buf=new byte[1024*1024];long total=0;int n;
  while((n=in.read(buf))!=-1){total+=n;if(total>expected)throw new IOException("Payload exceeds declared size");h.update(buf,0,n);}
  if(total!=expected)throw new IOException("Incomplete payload");return hex(h.digest());
 }
 static JSONObject inspect(File file,Progress progress)throws Exception {
  if(!file.isFile()||file.length()<1||file.length()>MAX_ZIP)throw new IOException("Unsupported ZIP size");
  try(ZipFile zip=new ZipFile(file)){
   Set<String> names=new HashSet<>();Enumeration<? extends ZipEntry> all=zip.entries();
   while(all.hasMoreElements()){
    ZipEntry e=all.nextElement();String n=e.getName();
    if(names.size()>=32||!names.add(n)||n.contains("..")||n.startsWith("/")||n.contains("\\")||e.isDirectory())throw new IOException("Invalid ZIP entries");
   }
   ZipEntry meta=zip.getEntry("installer/manifest.json");
   if(meta==null||meta.getSize()<1||meta.getSize()>16384)throw new IOException("Missing release manifest");
   byte[] bytes=new byte[(int)meta.getSize()];try(DataInputStream in=new DataInputStream(zip.getInputStream(meta))){in.readFully(bytes);if(in.read()!=-1)throw new IOException("Oversized manifest");}
   JSONObject m=new JSONObject(new String(bytes,java.nio.charset.StandardCharsets.UTF_8));
   if(m.getInt("schema")!=1||!m.getString("device").equals("N3Ultra"))throw new IOException("Choose an N3 Ultra firmware ZIP.");
   String kind=m.getString("kind");boolean restore=kind.equals("restore");
   if(!kind.equals("update")&&!restore)throw new IOException("Choose an update or stock-restore ZIP. First-install ZIPs are for the stock firmware updater or recovery.");
   if(restore&&!m.optBoolean("internal_staging",false))throw new IOException("This restore ZIP requires recovery. Choose a newer restore ZIP supporting installation from Android.");
   if(!m.getString("version").matches("[0-9]+\\.[0-9]+\\.[0-9]+"))throw new IOException("Invalid release version");
   JSONObject payloads=m.getJSONObject("payloads");
   if(payloads.length()!=(restore?3:2)||!payloads.has("system.img")||!payloads.has("boot.img")||(restore&&!payloads.has("userdata.sparse")))throw new IOException("Unexpected firmware payloads");
   Set<String> allowed=new HashSet<>(Arrays.asList("installer/manifest.json","system.img","boot.img","META-INF/com/google/android/update-binary","META-INF/com/android/metadata","META-INF/com/android/otacert"));
   if(restore)allowed.add("userdata.sparse");
   if(!names.equals(allowed))throw new IOException("Unexpected ZIP content");
   List<String> payloadNames=restore?Arrays.asList("system.img","boot.img","userdata.sparse"):Arrays.asList("system.img","boot.img");
   for(String name:payloadNames){
    JSONObject p=payloads.getJSONObject(name);long size=p.getLong("bytes");String wanted=p.getString("sha256");
    boolean validSize=name.equals("userdata.sparse")?size>0&&size<=16777216L:size==(name.equals("system.img")?1610612736L:67108864L);
    if(!validSize||!wanted.matches("[0-9a-f]{64}"))throw new IOException("Invalid partition payload");
   }
   for(String name:payloadNames){
    JSONObject p=payloads.getJSONObject(name);long size=p.getLong("bytes");String wanted=p.getString("sha256");
    ZipEntry e=zip.getEntry(name);if(e.getSize()!=size)throw new IOException("Wrong payload length");progress.status("Checking "+name+"…");
    try(InputStream in=zip.getInputStream(e)){if(!wanted.equals(hash(in,size)))throw new IOException("Corrupt "+name);}
   }
   JSONArray baselines=m.getJSONArray("baselines");if(baselines.length()<1||baselines.length()>16)throw new IOException("Invalid supported releases");
   for(int i=0;i<baselines.length();i++)for(String key:Arrays.asList("system","boot"))if(!baselines.getJSONObject(i).getString(key).matches("[0-9a-f]{64}"))throw new IOException("Invalid baseline hash");
   m.put("_manifest_sha256",hex(MessageDigest.getInstance("SHA-256").digest(bytes)));
   return m;
  }
 }
 static JSONObject verify(Context context,File file,Progress progress)throws Exception{
  if(!file.isFile()||file.length()<1||file.length()>MAX_ZIP)throw new IOException("Unsupported ZIP size");
  File certs=new File(context.getFilesDir(),"recovery-certs.zip");
  try(InputStream in=context.getResources().openRawResource(R.raw.recovery_certs);FileOutputStream out=new FileOutputStream(certs)){
   byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1)out.write(b,0,n);out.getFD().sync();
  }
  progress.status("Verifying recovery signature…");RecoverySystem.verifyPackage(file,null,certs);
  return inspect(file,progress);
 }
 static String fileHash(File f)throws Exception{
  MessageDigest h=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[1024*1024];int n;while((n=in.read(b))!=-1)h.update(b,0,n);}return hex(h.digest());
 }
}
