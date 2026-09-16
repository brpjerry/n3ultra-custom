package org.n3ultra.audiosettings;

import android.os.*;
import org.json.*;
import java.util.*;

/** Private, versioned Binder extension; no public Android API changes. */
final class EqBackend {
    interface Writer { void write(Parcel p) throws Exception; }
    static IBinder service() throws Exception {
        IBinder binder = (IBinder)Class.forName("android.os.ServiceManager")
            .getMethod("checkService", String.class).invoke(null, "media.audio_flinger");
        if (binder == null) throw new Exception("Audio service is unavailable");
        return binder;
    }
    static String call(int operation, Writer writer) throws Exception {
        Parcel request = Parcel.obtain(), response = Parcel.obtain();
        try {
            request.writeInterfaceToken("org.n3ultra.IN3Dsp.v1");
            request.writeInt(operation);
            writer.write(request);
            if (request.dataSize() > 128 * 1024) throw new Exception("Preset selection exceeds 128 KiB; choose a smaller directory");
            if (!service().transact(0x004e3301, request, response, 0))
                throw new Exception("Global EQ requires the N3 audio framework update");
            if (response.readInt() != 1) throw new Exception("Unsupported audio service version");
            int error = response.readInt();
            String value = response.readString();
            if (error != 0) throw new Exception(value);
            return value;
        } finally { request.recycle(); response.recycle(); }
    }
    static JSONObject status() throws Exception { return new JSONObject(call(0, p -> {})); }
    static JSONObject apply(String apo, boolean bypass, boolean headroom) throws Exception {
        return new JSONObject(call(1, p -> {p.writeString(apo); p.writeInt(bypass ? 1 : 0); p.writeInt(headroom ? 1 : 0);}));
    }
    static String normalize(String entry, Map<String,String> files) throws Exception {
        return call(2, p -> {p.writeString(entry);p.writeInt(files.size());for(Map.Entry<String,String> f : files.entrySet()){p.writeString(f.getKey());p.writeString(f.getValue());}});
    }
    static JSONObject graph(String apo, int rate, boolean headroom) throws Exception {
        return new JSONObject(call(3, p -> {p.writeString(apo);p.writeInt(rate);p.writeInt(headroom ? 1 : 0);}));
    }
}
