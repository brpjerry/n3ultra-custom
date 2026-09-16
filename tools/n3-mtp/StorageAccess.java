package org.n3ultra.mtp;

import android.app.AppOpsManager;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.IBinder;
import android.os.Looper;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Root-only compatibility helper for the stock sdcardfs/vold storage stack. */
public final class StorageAccess {
    static final String PACKAGE = "com.android.mtp";

    static byte[] mediaCertificate() {
        String hex = "465983f7791f2abeb43ea2cbdc7f21a8260b72bc08a55c839fc1a43bc741a81e";
        byte[] bytes = new byte[32];
        for (int i = 0; i < bytes.length; i++) bytes[i] = (byte) Integer.parseInt(hex.substring(i*2, i*2+2), 16);
        return bytes;
    }

    public static void main(String[] args) throws Exception {
        if (android.os.Process.myUid() != 0 || args.length != 1)
            throw new SecurityException("Root and an MTP process ID are required");
        int pid = Integer.parseInt(args[0]);
        if (pid <= 1) throw new IllegalArgumentException("Invalid process ID");
        Looper.prepareMainLooper();
        Class<?> activityThread = Class.forName("android.app.ActivityThread");
        Object thread = activityThread.getMethod("systemMain").invoke(null);
        Context context = (Context) activityThread.getMethod("getSystemContext").invoke(thread);
        PackageManager pm = context.getPackageManager();
        ApplicationInfo app = pm.getApplicationInfo(PACKAGE, 0);
        if ((app.flags & ApplicationInfo.FLAG_SYSTEM) == 0 || app.uid < 10000
                || !pm.hasSigningCertificate(PACKAGE, mediaCertificate(), PackageManager.CERT_INPUT_SHA256)
                || pm.checkPermission("android.permission.ACCESS_MTP", PACKAGE) != PackageManager.PERMISSION_GRANTED
                || pm.checkPermission("android.permission.WRITE_MEDIA_STORAGE", PACKAGE) != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("MTP must be a trusted system storage service");
        boolean owned = false;
        for (String line : Files.readAllLines(Paths.get("/proc/" + pid + "/status"))) {
            if (line.startsWith("Uid:")) {
                String[] ids = line.trim().split("\\s+");
                owned = ids.length == 5;
                for (int i = 1; i < ids.length; i++) owned &= Integer.parseInt(ids[i]) == app.uid;
            }
        }
        if (!owned) throw new SecurityException("Process does not belong to the MTP UID");
        AppOpsManager ops = context.getSystemService(AppOpsManager.class);
        AppOpsManager.class.getMethod("setUidMode", String.class, int.class, int.class)
                .invoke(ops, "android:manage_external_storage", app.uid, AppOpsManager.MODE_ALLOWED);
        // Legacy non-isolated storage policy caps even this privileged UID at
        // runtime/write (microSD mask=0022). Ask vold for its supported full view.
        // Resolve the actual Binder interface; never hard-code transaction IDs.
        IBinder binder = (IBinder) Class.forName("android.os.ServiceManager")
                .getMethod("getService", String.class).invoke(null, "vold");
        if (binder == null) throw new IllegalStateException("vold is unavailable");
        Class<?> voldClass = Class.forName("android.os.IVold");
        Object vold = Class.forName("android.os.IVold$Stub")
                .getMethod("asInterface", IBinder.class).invoke(null, binder);
        int full = voldClass.getField("REMOUNT_MODE_FULL").getInt(null);
        voldClass.getMethod("remountUid", int.class, int.class).invoke(vold, app.uid, full);
        boolean mounted = Files.readAllLines(Paths.get("/proc/" + pid + "/mountinfo"))
                .stream().anyMatch(line -> line.contains(" /runtime/full /storage "));
        if (!mounted) throw new IllegalStateException("Full MTP storage view was not applied");
        System.out.println("N3_MTP_STORAGE_READY");
        System.exit(0);
    }
}
