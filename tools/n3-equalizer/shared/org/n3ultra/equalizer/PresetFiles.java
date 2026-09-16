package org.n3ultra.equalizer;

import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

/** Filesystem operations are called only by the backend's single IO executor. */
public final class PresetFiles {
    public static final int MAX_BYTES=65536, MAX_TOTAL=48000;
    public final File root;
    public PresetFiles(File directory) throws IOException {
        root=directory.getCanonicalFile();
        if(!root.isDirectory()||!root.canRead())throw new IOException("Preset directory is missing or inaccessible: "+root);
    }
    public static File primaryDirectory(File primary,String relative) throws IOException {
        if(relative.startsWith("/")||relative.contains("\\")||relative.contains(":"))throw new IOException("Select a folder in primary internal storage");
        File base=primary.getCanonicalFile(),target=new File(base,relative).getCanonicalFile();
        if(!target.equals(base)&&!target.toPath().startsWith(base.toPath()))throw new IOException("Folder escapes internal storage");
        return target;
    }
    public File file(String name) throws IOException {
        if(name.isEmpty()||name.startsWith(".")||name.contains("/")||name.contains("\\")||!name.toLowerCase(Locale.ROOT).endsWith(".txt"))throw new IOException("Invalid preset filename");
        File result=new File(root,name);
        if(!result.getCanonicalFile().getParentFile().equals(root)||Files.isSymbolicLink(result.toPath()))throw new IOException("Preset symlinks are not supported");
        return result;
    }
    public static String filename(String label) throws IOException {
        label=label.trim();
        if(label.isEmpty()||label.startsWith(".")||label.length()>80||label.matches(".*[\\x00-\\x1f/\\\\:*?\"<>|].*"))throw new IOException("Use 1–80 characters without path separators or reserved filename characters");
        return label+".txt";
    }
    public static String sanitized(String label) {
        String clean=label.replaceAll("[\\x00-\\x1f/\\\\:*?\"<>|]","_").replaceFirst("^\\.+","").trim();
        if(clean.isEmpty())clean="Preset";return clean.substring(0,Math.min(65,clean.length()));
    }
    public List<String> list() throws IOException {
        List<String> result=new ArrayList<>();
        try(DirectoryStream<Path> stream=Files.newDirectoryStream(root.toPath())) {
            for(Path path:stream){String name=path.getFileName().toString();if(!name.startsWith(".")&&name.toLowerCase(Locale.ROOT).endsWith(".txt")&&Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS))result.add(name);}
        }
        result.sort(String.CASE_INSENSITIVE_ORDER.thenComparing(Comparator.naturalOrder()));return result;
    }
    public String available(String label) throws IOException {
        String base=sanitized(label),name=filename(base);int n=2;
        while(collision(name,null))name=filename(base+" ("+(n++)+")");return name;
    }
    boolean collision(String name,String except) throws IOException {
        for(String existing:list())if(existing.equalsIgnoreCase(name)&&!existing.equals(except))return true;
        return Files.exists(file(name).toPath(),LinkOption.NOFOLLOW_LINKS)&&!name.equals(except);
    }
    public static String read(File file) throws IOException {
        try(InputStream in=new FileInputStream(file);ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] block=new byte[4096];int n;
            while((n=in.read(block))!=-1){if(out.size()+n>MAX_BYTES)throw new IOException(file.getName()+" exceeds 64 KiB");out.write(block,0,n);}
            return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(out.toByteArray())).toString();
        }
    }
    public static String digest(String text) throws Exception {
        byte[] hash=MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));StringBuilder out=new StringBuilder();for(byte b:hash)out.append(String.format(Locale.ROOT,"%02x",b&255));return out.toString();
    }
    public static final class Snapshot {
        public final Map<String,String> documents=new TreeMap<>();
        public String text,fingerprint;
        public boolean includes,external;
        int expanded;
    }
    public Snapshot snapshot(String name) throws Exception {
        file(name);Snapshot s=new Snapshot();s.text=expand(name,EqModel.BOTH,s,new HashSet<>());
        StringBuilder hashes=new StringBuilder();for(Map.Entry<String,String> e:s.documents.entrySet())hashes.append(e.getKey().length()).append(':').append(e.getKey()).append(':').append(digest(e.getValue())).append('\n');
        s.fingerprint=digest(hashes.toString());s.external=!s.documents.get(name).startsWith(EqModel.HEADER);return s;
    }
    String expand(String name,int inherited,Snapshot s,Set<String> stack) throws Exception {
        if(stack.size()>=32||!stack.add(name))throw new IOException("Include cycle or excessive depth: "+name);
        File f=new File(root,name),canonical=f.getCanonicalFile();
        if(!canonical.toPath().startsWith(root.toPath())||!f.toPath().normalize().startsWith(root.toPath()))throw new IOException("Include escapes preset directory: "+name);
        // Reject symlinks in any path component, even if they currently resolve inside.
        for(Path part=f.toPath();!part.equals(root.toPath());part=part.getParent())if(Files.isSymbolicLink(part))throw new IOException("Include symlinks are not supported: "+name);
        String source=s.documents.get(name);
        if(source==null){source=read(f);s.documents.put(name,source);int total=0;for(String value:s.documents.values())total+=value.length();if(s.documents.size()>256||total>MAX_TOTAL)throw new IOException("Preset and Includes exceed 48,000 characters or 256 files");}
        s.expanded+=source.length();if(s.expanded>MAX_TOTAL)throw new IOException("Expanded Includes exceed 48,000 characters");
        StringBuilder out=new StringBuilder("Channel: "+EqModel.SCOPES[inherited]+"\n");int scope=inherited;
        for(String raw:source.split("\n")) {
            String line=raw.trim();if(line.startsWith("\ufeff"))line=line.substring(1);
            if(line.startsWith("#")||line.isEmpty())continue;
            int colon=line.indexOf(':');String key=colon<0?"":line.substring(0,colon).trim().toUpperCase(Locale.ROOT),value=colon<0?"":line.substring(colon+1).trim();
            if(key.equals("INCLUDE")) {
                s.includes=true;
                if(value.isEmpty()||value.startsWith("/")||value.startsWith("\\")||value.contains(":")||value.indexOf(0)>=0)throw new IOException("Include must be relative: "+value);
                Path parent=Paths.get(name).getParent(),child=(parent==null?Paths.get(value.replace('\\','/')):parent.resolve(value.replace('\\','/'))).normalize();
                if(child.startsWith("..")||child.toString().isEmpty())throw new IOException("Include escapes preset directory: "+value);
                out.append(expand(child.toString(),scope,s,stack)).append("Channel: ").append(EqModel.SCOPES[scope]).append('\n');
            } else {if(key.equals("CHANNEL"))scope=EqModel.scope(value);out.append(line).append('\n');}
        }
        stack.remove(name);return out.toString();
    }
    public void unchanged(String name,String fingerprint) throws Exception {
        if(fingerprint.startsWith("raw:")) {
            if(!rawFingerprint(name).equals(fingerprint))throw new IOException("Preset changed outside Equalizer. Refresh before retrying.");return;
        }
        if(!snapshot(name).fingerprint.equals(fingerprint))throw new IOException("Preset or Include changed outside Equalizer. Reload the preset before saving.");
    }
    public String rawFingerprint(String name) throws Exception {return "raw:"+digest(read(file(name)));}
    public void write(String name,String text,String expected) throws Exception {
        File target=file(name);if(text.getBytes(StandardCharsets.UTF_8).length>MAX_BYTES)throw new IOException("Preset exceeds 64 KiB");
        if(expected==null){if(collision(name,null))throw new IOException("A preset with that name already exists");}else unchanged(name,expected);
        File temporary=File.createTempFile(".equalizer-",".tmp",root);
        try {
            try(FileOutputStream out=new FileOutputStream(temporary)){out.write(text.getBytes(StandardCharsets.UTF_8));out.flush();out.getFD().sync();}
            if(expected!=null){unchanged(name,expected);Files.move(temporary.toPath(),target.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);}
            else {if(collision(name,null))throw new IOException("A preset with that name already exists");Files.move(temporary.toPath(),target.toPath());}
        } finally {Files.deleteIfExists(temporary.toPath());}
    }
    public void rename(String oldName,String newName,String expected) throws Exception {
        unchanged(oldName,expected);if(oldName.equals(newName))return;
        if(collision(newName,null))throw new IOException("A preset with that name already exists");
        Files.move(file(oldName).toPath(),file(newName).toPath());
    }
    public void delete(String name,String expected) throws Exception {unchanged(name,expected);Files.delete(file(name).toPath());}
}
