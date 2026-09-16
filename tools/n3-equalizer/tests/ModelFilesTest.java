package org.n3ultra.equalizer;
import java.io.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class ModelFilesTest {
    static String oracle;static int checks;
    interface Job{void run() throws Exception;}
    static void check(boolean ok,String message){checks++;if(!ok)throw new AssertionError(message);}
    static void fails(Job job,String reason) throws Exception {try{job.run();throw new AssertionError("Accepted "+reason);}catch(AssertionError e){throw e;}catch(Exception expected){checks++;}}
    static String nativeCall(String text,String... args) throws Exception {
        List<String> command=new ArrayList<>();command.add(oracle);command.addAll(Arrays.asList(args));Process p=new ProcessBuilder(command).redirectErrorStream(true).start();try(OutputStream out=p.getOutputStream()){out.write(text.getBytes(StandardCharsets.UTF_8));}String result=new String(readAll(p.getInputStream()),StandardCharsets.UTF_8);if(p.waitFor()!=0)throw new IOException(result);return result;
    }
    static byte[] readAll(InputStream in) throws Exception{ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1)out.write(b,0,n);return out.toByteArray();}
    static EqModel model(String raw) throws Exception {nativeCall(raw);EqModel m=EqModel.fromValidated(raw,s->nativeCall(s));check(nativeCall(raw).equals(nativeCall(m.apo())),"native filter sequence and totals");check(nativeCall(raw,"graph").equals(nativeCall(m.apo(),"graph")),"native graph/headroom totals");return m;}
    static void put(File root,String name,String text)throws Exception{Files.write(new File(root,name).toPath(),text.getBytes(StandardCharsets.UTF_8));}
    public static void main(String[] args)throws Exception {
        oracle=args[0];String band="Filter: ON PK Fc 1000 Hz Gain 3 dB Q 1\n";
        EqModel shared=model("Preamp: -4 dB\n"+band);check(shared.filters.size()==1&&shared.filters.get(0).scope==0,"shared filter remains single");check(shared.effective(1)==-4&&shared.effective(2)==-4,"shared preamp");
        EqModel mixed=model("Channel: all\nPreamp: -2 dB\n"+band+"Channel: L\nPreamp: -1 dB\nFilter: OFF LS 6 dB Fc 200 Hz Gain 2 dB\nChannel: all\nPreamp: -3 dB\nFilter: ON NO Fc 2000 Hz\nChannel: R\nPreamp: 2 dB\nFilter: ON PEQ Fc 4,000 Hz Gain -2 dB BW Oct 1\nChannel: L\n"+band);
        check(mixed.effective(1)==-6&&mixed.effective(2)==-3,"additive preamps");int[] scopes={0,1,0,2,1};for(int i=0;i<scopes.length;i++)check(mixed.filters.get(i).scope==scopes[i],"interleaved scope "+i);
        String beforeRight=nativeCall(mixed.apo()).split("Channel: R")[1];EqModel isolated=mixed.copy();isolated.filters.get(1).gain=4;isolated.preamps[1]=-9;check(nativeCall(isolated.apo()).split("Channel: R")[1].equals(beforeRight),"left edits isolate right");
        EqModel legacy=model("Channel: L\nPreamp: -1 dB\n"+band+"Channel: R\nPreamp: -1 dB\n"+band);check(legacy.preamps[0]==0&&legacy.filters.size()==2&&legacy.filters.get(0).scope==1&&legacy.filters.get(1).scope==2,"legacy shared intent never inferred");
        for(String type:new String[]{"LP","HP","BP","NO","LPQ","HPQ","AP"})model("Filter: ON "+type+" Fc 1000 Hz Q 1\n");
        for(String type:new String[]{"LS","HS","LSC","HSC","PK","PEQ"})model("Filter: OFF "+type+" Fc 1.000 Hz Gain 3 dB Q 1\n");
        model("Filter: ON LS Fc 100 Hz Gain 2 dB\n");model("Filter: ON HSC 12 dB Fc 1000 Hz Gain -2 dB\n");
        EqModel large=model("Channel: all\nPreamp: 100 dB\nChannel: L\nPreamp: -100 dB\nChannel: R\nPreamp: -100 dB\nChannel: all\nPreamp: 100 dB\nChannel: L\nPreamp: -100 dB\nChannel: R\nPreamp: -100 dB\n");
        check(large.preamps[0]==200&&large.preamps[1]==-200&&large.preamps[2]==-200,"large cancelling scope contributions preserved");
        EqModel limit=new EqModel();for(int i=0;i<30;i++){EqModel.Band b=new EqModel.Band();limit.filters.add(b);}EqModel.Band left=new EqModel.Band();left.scope=1;limit.filters.add(left);check(!limit.canAdd(0)&&!limit.canAdd(1)&&limit.canAdd(2),"per-channel limits include Both and disabled filters");nativeCall(limit.apo());limit.filters.add(new EqModel.Band());fails(()->nativeCall(limit.apo()),"32 shared+left filters");
        File root=Files.createTempDirectory("equalizer-library").toFile();PresetFiles library=new PresetFiles(root);
        library.write("Flat.txt","Preamp: 0 dB\n",null);for(int i=0;i<160;i++)library.write("Preset "+i+".TXT",band,null);put(root,".hidden.txt",band);put(root,"ignored.tmp",band);check(library.list().size()==161,"more than 128, mixed-case extensions, ignore temporary files");
        fails(()->library.write("FLAT.txt",band,null),"case-insensitive collision");fails(()->library.rename("Flat.txt","Preset 1.TXT",library.snapshot("Flat.txt").fingerprint),"rename collision");
        String flatHash=library.snapshot("Flat.txt").fingerprint;put(root,"Flat.txt","Preamp: -1 dB\n");fails(()->library.write("Flat.txt",band,flatHash),"external edit conflict");check(PresetFiles.read(library.file("Flat.txt")).equals("Preamp: -1 dB\n"),"conflict leaves file intact");
        library.write("Flat.txt",band,library.snapshot("Flat.txt").fingerprint);check(library.list().size()==161,"atomic save no temporary entries");library.rename("Flat.txt","Renamed.txt",library.rawFingerprint("Flat.txt"));library.delete("Renamed.txt",library.rawFingerprint("Renamed.txt"));check(library.list().size()==160,"rename and delete actual files");
        new File(root,"sub").mkdir();put(root,"sub/child.txt","Channel: R\nPreamp: -2 dB\n"+band);put(root,"Main.txt","Channel: L\nPreamp: -1 dB\nInclude: sub/child.txt\n"+band);
        PresetFiles.Snapshot s=library.snapshot("Main.txt");EqModel includes=model(s.text);check(s.includes&&s.documents.size()==2,"include dependencies");check(includes.filters.get(0).scope==2&&includes.filters.get(1).scope==1,"child channel selection does not escape");String fingerprint=s.fingerprint;put(root,"sub/child.txt","Preamp: -4 dB\n");fails(()->library.unchanged("Main.txt",fingerprint),"dependency conflict");
        put(root,"sub/child.txt","Include: ../Main.txt\n");fails(()->library.snapshot("Main.txt"),"include cycle");put(root,"sub/child.txt","Include: ../../escape.txt\n");fails(()->library.snapshot("Main.txt"),"include escape");put(root,"sub/child.txt","Include: /etc/passwd\n");fails(()->library.snapshot("Main.txt"),"absolute include");put(root,"sub/child.txt","Include: missing.txt\n");fails(()->library.snapshot("Main.txt"),"missing include");
        File other=Files.createTempDirectory("equalizer-other").toFile();Files.createSymbolicLink(new File(root,"link").toPath(),other.toPath());put(root,"Main.txt","Include: link/test.txt\n");fails(()->library.snapshot("Main.txt"),"symlink escape");fails(()->PresetFiles.primaryDirectory(root,"../outside"),"non-primary directory");
        Files.write(new File(root,"Bad.txt").toPath(),new byte[]{(byte)0xc3,0x28});fails(()->library.snapshot("Bad.txt"),"invalid UTF-8");put(root,"Huge.txt",String.join("",Collections.nCopies(65537,"x")));fails(()->library.snapshot("Huge.txt"),"bounded read");
        fails(()->new PresetFiles(new File(root,"missing")),"missing directory");
        System.out.println("PASS "+checks+" model/files/native checks");
    }
}
