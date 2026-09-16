package org.n3ultra.audiosettings;

import android.content.*;
import android.os.Environment;
import android.service.quicksettings.TileService;
import org.json.*;
import org.n3ultra.equalizer.*;
import java.io.*;
import java.util.*;

/** Global choices and an explicitly identified recovery snapshot; files own the library. */
final class EqStore {
    static final String FLAT=EqModel.HEADER+"Channel: all\nPreamp: 0 dB\n";
    static String error="",observed="",appliedFingerprint="";
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("eq",Context.MODE_PRIVATE);}
    static boolean bypass(Context c){return prefs(c).getBoolean("bypass",true);}
    static boolean headroom(Context c){return prefs(c).getBoolean("headroom",true);}
    static File primary(){return Environment.getExternalStorageDirectory();}
    static String directory(Context c){return prefs(c).getString("directory",new File(primary(),"EQ Presets").getAbsolutePath());}
    static PresetFiles files(Context c) throws Exception {
        File root=new File(directory(c));
        File checked=PresetFiles.primaryDirectory(primary(),primary().getCanonicalFile().toPath().relativize(root.getCanonicalFile().toPath()).toString());
        return new PresetFiles(checked);
    }
    static PresetFiles activeFiles(Context c)throws Exception {
        File reference=new File(active(c));if(reference.getParentFile()==null)throw new IOException("No active preset file");
        String relative=primary().getCanonicalFile().toPath().relativize(reference.getParentFile().getCanonicalFile().toPath()).toString();
        return new PresetFiles(PresetFiles.primaryDirectory(primary(),relative));
    }
    static String active(Context c){return prefs(c).getString("active_file","");}
    static String apo(Context c) throws Exception {
        String recovery=prefs(c).getString("recovery_apo",null);if(recovery!=null)return recovery;
        String catalog=prefs(c).getString("catalog",null);
        return catalog==null?FLAT:new JSONObject(catalog).getJSONObject(prefs(c).getString("selected","flat")).getString("apo");
    }
    static String validate(String text) throws Exception {return EqBackend.normalize("preset.txt",Collections.singletonMap("preset.txt",text));}
    static String editable(PresetFiles.Snapshot s) throws Exception {
        if(!s.text.matches("(?is).*\\b(?:Preamp|Filter(?:\\s+[0-9]+)?)\\s*:.*"))throw new IOException("Preset is empty or incomplete; add a Preamp or Filter command");
        validate(s.text);
        String text=EqModel.fromValidated(s.text,EqStore::validate).apo();validate(text);return text;
    }
    static void commit(SharedPreferences.Editor edit) throws IOException {if(!edit.commit())throw new IOException("Could not persist Equalizer settings");}
    static void notifyTile(Context c){TileService.requestListeningState(c,new ComponentName(c,EqTile.class));EqService.request(c);}
    static void initialize(Context c) throws Exception {
        if(prefs(c).getBoolean("folder_migrated_v1",false))return;
        File root=new File(primary(),"EQ Presets");if(!root.isDirectory()&&!root.mkdirs())throw new IOException("Cannot create Internal storage/EQ Presets");
        PresetFiles library=new PresetFiles(root);
        String old=prefs(c).getString("catalog",null);
        JSONObject catalog=old==null?new JSONObject().put("flat",new JSONObject().put("name","Flat").put("apo",FLAT)):new JSONObject(old);
        String selected=prefs(c).getString("selected","flat");if(!catalog.has(selected))throw new IOException("Legacy active preset is missing; migration has not completed");
        JSONObject journal=new JSONObject(prefs(c).getString("migration_files_v1","{}"));
        List<String> ids=new ArrayList<>();Iterator<String> it=catalog.keys();while(it.hasNext())ids.add(it.next());Collections.sort(ids);
        for(String id:ids){JSONObject entry=catalog.getJSONObject(id);String content=entry.getString("apo");validate(content);
            String name=journal.optString(id,"");
            if(name.isEmpty()) {name=library.available(entry.getString("name"));journal.put(id,name);commit(prefs(c).edit().putString("migration_files_v1",journal.toString()));}
            File target=library.file(name);
            if(target.exists()) {if(!PresetFiles.read(target).equals(content))throw new IOException("Migration file changed: "+name+". Restore or rename it before retrying.");}
            else library.write(name,content,null);
            if(!PresetFiles.read(target).equals(content))throw new IOException("Migration verification failed: "+name);
            validate(library.snapshot(name).text);
        }
        String name=journal.getString(selected),recovery=editable(library.snapshot(name));
        // Catalog and selected remain untouched as rollback backup and are never scanned again.
        commit(prefs(c).edit().putString("directory",root.getCanonicalPath()).putString("active_file",library.file(name).getAbsolutePath())
            .putString("recovery_apo",recovery).putString("recovery_source",library.file(name).getAbsolutePath()).putBoolean("folder_migrated_v1",true));
    }
    static void apply(Context c,String text,String reference,boolean bypass,boolean auto) throws Exception {
        String previous=apo(c);boolean oldBypass=bypass(c),oldAuto=headroom(c);
        EqBackend.apply(text,bypass,auto);
        try {commit(prefs(c).edit().putString("active_file",reference).putString("recovery_apo",text).putString("recovery_source",reference)
            .putBoolean("bypass",bypass).putBoolean("headroom",auto));}
        catch(Exception failure){try{EqBackend.apply(previous,oldBypass,oldAuto);}catch(Exception rollback){failure.addSuppressed(rollback);}throw failure;}
        notifyTile(c);
    }
    static void toggle(Context c) throws Exception {apply(c,apo(c),active(c),!bypass(c),headroom(c));}
    static JSONObject state(Context c) throws Exception {
        JSONObject result=new JSONObject().put("directory",directory(c)).put("active",active(c)).put("bypass",bypass(c)).put("headroom",headroom(c)).put("error",error);
        result.put("previousLibrary",!active(c).isEmpty()&&!new File(active(c)).getParentFile().equals(new File(directory(c))));
        try{result.put("audio",EqBackend.status());}catch(Exception e){result.put("audioError",e.getMessage());}
        return result;
    }
    static JSONObject draft(PresetFiles library,String name) throws Exception {
        PresetFiles.Snapshot s=library.snapshot(name);String model=editable(s);library.unchanged(name,s.fingerprint);
        return new JSONObject().put("file",name).put("directory",library.root.getAbsolutePath()).put("apo",model).put("fingerprint",s.fingerprint).put("includes",s.includes).put("external",s.external);
    }
    static JSONObject execute(Context c,JSONObject request) throws Exception {
        initialize(c);String op=request.getString("op");
        if(op.equals("state"))return state(c);
        if(op.equals("flags")){apply(c,apo(c),active(c),request.has("bypass")?request.getBoolean("bypass"):bypass(c),request.has("headroom")?request.getBoolean("headroom"):headroom(c));return state(c);}
        if(op.equals("graph")){String text=request.getString("apo");validate(text);return EqBackend.graph(text,48000,headroom(c));}
        if(op.equals("validate")){String text=request.getString("apo");validate(text);return new JSONObject().put("apo",EqModel.fromValidated(text,EqStore::validate).apo());}
        if(op.equals("directory")) {
            File root=PresetFiles.primaryDirectory(primary(),request.getString("relative"));new PresetFiles(root);
            commit(prefs(c).edit().putString("directory",root.getCanonicalPath()));observed="";appliedFingerprint="";error="";return state(c);
        }
        if(op.equals("readCurrent")) {
            if(active(c).isEmpty())throw new IOException("Select a preset first");
            File reference=new File(active(c));return draft(activeFiles(c),reference.getName());
        }
        // Edit Current may explicitly edit the retained active file from another library.
        boolean editingActive=(op.equals("read")||op.equals("save"))&&request.has("directory")
            &&new File(request.getString("directory"),request.optString("file")).getAbsolutePath().equals(active(c));
        PresetFiles library=editingActive?activeFiles(c):files(c);
        // Every UI file operation includes its library identity; stale screens cannot target a new library.
        if(request.has("directory")&&!request.getString("directory").equals(library.root.getAbsolutePath()))throw new IOException("Preset directory changed. Refresh the library.");
        if(op.equals("list")) {
            List<String> names=library.list();int offset=Math.max(0,request.optInt("offset"));JSONArray page=new JSONArray();
            for(int i=offset;i<Math.min(names.size(),offset+100);i++)page.put(names.get(i));
            String revision=PresetFiles.digest(String.join("\n",names));
            if(request.has("revision")&&!revision.equals(request.getString("revision")))throw new IOException("Library changed during refresh. Refresh again.");
            return state(c).put("files",page).put("revision",revision).put("next",offset+page.length()<names.size()?offset+page.length():-1);
        }
        String name=request.optString("file");
        if(op.equals("stat"))return new JSONObject().put("fingerprint",library.rawFingerprint(name)).put("directory",library.root.getAbsolutePath());
        if(op.equals("read"))return draft(library,name);
        if(op.equals("select")) {
            PresetFiles.Snapshot s=library.snapshot(name);String text=editable(s);library.unchanged(name,s.fingerprint);
            apply(c,text,library.file(name).getAbsolutePath(),bypass(c),headroom(c));appliedFingerprint=s.fingerprint;observed=s.fingerprint;error="";return state(c);
        }
        if(op.equals("create")||op.equals("import")) {
            String text=request.optString("apo",FLAT);validate(text);text=EqModel.fromValidated(text,EqStore::validate).apo();validate(text);
            String target=PresetFiles.filename(request.getString("name"));library.write(target,text,null);return new JSONObject().put("file",target);
        }
        if(op.equals("importFile")) {
            File root=PresetFiles.primaryDirectory(primary(),request.getString("relative"));PresetFiles source=new PresetFiles(root);
            String text=editable(source.snapshot(name));String target=PresetFiles.filename(request.getString("name"));library.write(target,text,null);return new JSONObject().put("file",target);
        }
        if(op.equals("duplicate")) {
            String text=editable(library.snapshot(name));String target=PresetFiles.filename(request.getString("name"));library.write(target,text,null);return new JSONObject().put("file",target);
        }
        String fingerprint=request.getString("fingerprint");library.unchanged(name,fingerprint);
        boolean isActive=library.file(name).getAbsolutePath().equals(active(c));
        if(op.equals("delete")){if(isActive)throw new IOException("Select another preset before deleting the active preset");library.delete(name,fingerprint);return new JSONObject();}
        if(op.equals("rename")) {
            String target=PresetFiles.filename(request.getString("name"));library.rename(name,target,fingerprint);
            if(isActive)try {commit(prefs(c).edit().putString("active_file",library.file(target).getAbsolutePath()).putString("recovery_source",library.file(target).getAbsolutePath()));}
            catch(Exception e){library.rename(target,name,library.snapshot(target).fingerprint);throw e;}
            return new JSONObject().put("file",target);
        }
        if(op.equals("save")) {
            if(fingerprint.startsWith("raw:"))throw new IOException("Reload the editor before saving");
            PresetFiles.Snapshot original=library.snapshot(name);
            if(original.external&&!request.optBoolean("normalizeConfirmed"))throw new IOException("Confirm normalized APO saving first");
            String text=request.getString("apo");validate(text);text=EqModel.fromValidated(text,EqStore::validate).apo();validate(text);
            if(original.includes) {
                String target=PresetFiles.filename(request.getString("name"));library.write(target,text,null);return draft(library,target).put("copied",true);
            }
            String previous=apo(c);
            if(isActive)EqBackend.apply(text,bypass(c),headroom(c));
            boolean written=false;
            try {library.write(name,text,fingerprint);written=true;
                if(isActive)commit(prefs(c).edit().putString("recovery_apo",text).putString("recovery_source",active(c)));
            }catch(Exception e){if(isActive)try{EqBackend.apply(previous,bypass(c),headroom(c));}catch(Exception rollback){e.addSuppressed(rollback);}throw new IOException((written?"File saved, but recovery settings failed; playback restored. ":"")+e.getMessage(),e);}
            if(isActive){appliedFingerprint=library.snapshot(name).fingerprint;observed=appliedFingerprint;error="";notifyTile(c);}
            return draft(library,name);
        }
        throw new IOException("Unknown Equalizer operation: "+op);
    }
    /** Require two identical content observations; all failures retain the recovery configuration. */
    static void observe(Context c) {
        try {
            initialize(c);
            File reference=new File(active(c));
            if(!reference.getParentFile().equals(new File(directory(c))))return;
            PresetFiles library=files(c);PresetFiles.Snapshot s=library.snapshot(reference.getName());
            if(!s.fingerprint.equals(observed)){observed=s.fingerprint;return;}
            if(s.fingerprint.equals(appliedFingerprint)){error="";return;}
            String text=editable(s);library.unchanged(reference.getName(),s.fingerprint);
            apply(c,text,active(c),bypass(c),headroom(c));appliedFingerprint=s.fingerprint;error="";
        }catch(Exception e){error="Keeping last valid configuration: "+e.getMessage();observed="";}
    }
}
