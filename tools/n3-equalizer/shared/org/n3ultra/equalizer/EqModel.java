package org.n3ultra.equalizer;

import java.util.*;

/** Ordered APO editing scopes. Both is a processing scope, never inferred from L/R equality. */
public final class EqModel {
    public static final int BOTH=0, LEFT=1, RIGHT=2;
    public static final String[] SCOPES={"all","L","R"};
    public static final String HEADER="# Equalizer normalized APO v1\n";
    public interface Normalizer { String normalize(String text) throws Exception; }
    public static final class Band {
        public int scope;
        public String type="PK", widthKind="Q";
        public double hz=1000, gain=0, width=1;
        public boolean enabled=true;
        public boolean hasGain() {return type.equals("PK")||type.startsWith("LS")||type.startsWith("HS");}
        public String line() {return (enabled?"ON ":"OFF ")+type+(widthKind.equals("slope")?" "+number(width)+" dB":"")+" Fc "+number(hz)+" Hz"+(hasGain()?" Gain "+number(gain)+" dB":"")+(widthKind.equals("slope")?"":" "+widthKind+" "+number(width));}
    }
    public final double[] preamps=new double[3];
    public final List<Band> filters=new ArrayList<>();
    public double effective(int channel) {return preamps[BOTH]+preamps[channel];}
    public int count(int channel) {int n=0;for(Band b:filters)if(b.scope==BOTH||b.scope==channel)n++;return n;}
    public boolean canAdd(int scope) {return (scope==RIGHT||count(LEFT)<31)&&(scope==LEFT||count(RIGHT)<31);}
    public static String number(double n) {return String.format(Locale.ROOT,"%.17e",n);}
    public static int scope(String value) {
        int mask=0;for(String word:value.toUpperCase(Locale.ROOT).split("\\s+")) {
            if(word.equals("ALL"))mask|=3;else if(word.equals("L")||word.equals("1"))mask|=1;
            else if(word.equals("R")||word.equals("2"))mask|=2;else throw new IllegalArgumentException("Invalid channel: "+value);
        }
        if(mask==0)throw new IllegalArgumentException("Empty channel");return mask==3?BOTH:mask==1?LEFT:RIGHT;
    }
    /** Input is self-contained, validated APO. Each raw filter is canonicalized by the native parser. */
    public static EqModel fromValidated(String text, Normalizer nativeParser) throws Exception {
        EqModel model=new EqModel();int selected=BOTH;
        Map<String,String> cache=new HashMap<>();
        for(String raw:text.split("\n")) {
            String line=raw.trim();if(line.startsWith("\ufeff"))line=line.substring(1);
            if(line.isEmpty()||line.startsWith("#"))continue;
            int colon=line.indexOf(':');if(colon<0)throw new IllegalArgumentException("Missing command colon");
            String key=line.substring(0,colon).trim().toUpperCase(Locale.ROOT),value=line.substring(colon+1).trim();
            if(key.equals("CHANNEL"))selected=scope(value);
            else if(key.equals("PREAMP"))model.preamps[selected]+=Double.parseDouble(value.replaceFirst("(?i)\\s*db$","").trim().replace(',','.'));
            else if(key.matches("FILTER(?:\\s+[0-9]+)?")) {
                if(nativeParser!=null) {
                    String canonical=cache.get(value);
                    if(canonical==null) {
                        String normalized=nativeParser.normalize("Channel: L\nFilter: "+value+"\n");
                        for(String n:normalized.split("\n"))if(n.startsWith("Filter ")){canonical=n.substring(n.indexOf(':')+1).trim();break;}
                        if(canonical==null)throw new IllegalArgumentException("Native parser returned no filter");cache.put(value,canonical);
                    }
                    value=canonical;
                }
                Band b=parseBand(value);b.scope=selected;model.filters.add(b);
            } else throw new IllegalArgumentException("Unsupported editor command: "+key);
        }
        return model;
    }
    public static EqModel read(String text) {
        try{return fromValidated(text,null);}catch(Exception e){throw new IllegalArgumentException(e.getMessage(),e);}
    }
    static Band parseBand(String value) {
        String[] words=value.split("\\s+");Band b=new Band();b.enabled=words[0].equals("ON");b.type=words[1];int i=2;
        if(!words[i].equals("Fc")){b.widthKind="slope";b.width=Double.parseDouble(words[i]);i+=2;}
        b.hz=Double.parseDouble(words[i+1]);i+=3;
        if(i<words.length&&words[i].equals("Gain")){b.gain=Double.parseDouble(words[i+1]);i+=3;}
        if(i<words.length){b.widthKind=words[i].equals("BW")?"BW Oct":"Q";b.width=Double.parseDouble(words[words.length-1]);}
        return b;
    }
    public EqModel copy() {return read(apo());}
    public String apo() {
        StringBuilder out=new StringBuilder(HEADER);
        appendPreamps(out);
        int scope=-1,n=0;
        for(Band b:filters){if(b.scope!=scope){scope=b.scope;out.append("Channel: ").append(SCOPES[scope]).append('\n');}out.append("Filter ").append(++n).append(": ").append(b.line()).append('\n');}
        return out.toString();
    }
    void appendPreamps(StringBuilder out) {
        // A scope's accumulated contribution may exceed 120 dB even though both
        // effective channels stayed within the native parser's bound. Emit bounded
        // portions, retaining all three contributions rather than flattening them.
        double[] remaining=preamps.clone(),current=new double[3];
        for(double value:remaining)if(!Double.isFinite(value))throw new IllegalArgumentException("Enter a finite preamp");
        if(Math.abs(effective(LEFT))>120||Math.abs(effective(RIGHT))>120)throw new IllegalArgumentException("Effective channel preamps must be within ±120 dB");
        boolean first=true;
        for(int pass=0;pass<4096;pass++) {
            boolean progress=false;
            for(int c:new int[]{LEFT,RIGHT,BOTH}) {
                double low=c==BOTH?Math.max(-120-current[LEFT],-120-current[RIGHT]):-120-current[c];
                double high=c==BOTH?Math.min(120-current[LEFT],120-current[RIGHT]):120-current[c];
                double part=Math.max(low,Math.min(high,remaining[c]));
                if(part==0&&!first)continue;
                if(part!=0||remaining[c]==0)out.append("Channel: ").append(SCOPES[c]).append("\nPreamp: ").append(number(part)).append(" dB\n");
                remaining[c]-=part;
                if(c==BOTH){current[LEFT]+=part;current[RIGHT]+=part;}else current[c]+=part;
                progress|=part!=0;
            }
            if(remaining[BOTH]==0&&remaining[LEFT]==0&&remaining[RIGHT]==0)return;
            if(!progress)throw new IllegalArgumentException("Cannot represent effective preamps within native limits");
            first=false;
        }
        throw new IllegalArgumentException("Preamp commands exceed the editor size limit");
    }
}
